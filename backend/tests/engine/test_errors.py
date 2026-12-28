"""The three groups of failures: what a caller does next must not depend on the engine's text."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import grpc
import pytest

from app.engine._gen import engine_pb2 as pb
from app.engine.client import EngineClient
from app.engine.errors import (
    DEFAULT_RETRY_AFTER_S,
    FAILED,
    EngineBroken,
    EngineBusy,
    EngineError,
    EngineRefused,
    engine_error,
    from_job_error,
)
from tests.engine.fake_engine import FakeEngine, action_of, job_error, refuse

Code = grpc.StatusCode


def failing(*args: Any, **kwargs: Any) -> Callable[..., None]:
    return lambda _request, context: refuse(context, *args, **kwargs)


def loudness_error(client: EngineClient) -> EngineError:
    with pytest.raises(EngineError) as caught:
        client.loudness(pb.LoudnessRequest(), on_tick=lambda: None, timeout_s=20)
    return caught.value


def test_busy_and_refused_differ(engine: FakeEngine, client: EngineClient) -> None:
    engine.on("Loudness", failing(Code.RESOURCE_EXHAUSTED, "QUEUE_FULL", retry_after_s=1.5))
    busy = loudness_error(client)
    assert type(busy) is EngineBusy
    assert busy.retry_after_s == 1.5

    engine.on("Loudness", failing(Code.FAILED_PRECONDITION, "EXCEEDS_VRAM_BUDGET"))
    never = loudness_error(client)
    assert type(never) is EngineRefused
    assert never.retry_after_s is None


@pytest.mark.parametrize(
    ("reason", "action", "group"),
    [
        ("DEVICE_BYTES", "WAIT", EngineBusy),
        ("GPU_FAULT", "COUNTED_RETRY", EngineBroken),
        ("ROOM_WAIT_OVER", "FINAL", EngineRefused),
        # The action decides, also against what the reason did in an older contract.
        ("INTERNAL", "COUNTED_RETRY", EngineBroken),
        ("QUEUE_FULL", "FINAL", EngineRefused),
        # A reason of a newer engine ends or is tried again. A wait has no count of tries, so none is
        # begun for what nobody here knows.
        ("FROM_THE_FUTURE", "FINAL", EngineRefused),
        ("FROM_THE_FUTURE", "COUNTED_RETRY", EngineBroken),
        ("FROM_THE_FUTURE", "WAIT", EngineBroken),
        # An action of a newer engine, or none.
        ("QUEUE_FULL", "ASK_SOMEONE", EngineBroken),
        ("MEDIA_UNREADABLE", "ASK_SOMEONE", EngineBroken),
        ("QUEUE_FULL", "UNSPECIFIED", EngineBroken),
    ],
)
@pytest.mark.parametrize("code", [Code.RESOURCE_EXHAUSTED, Code.INVALID_ARGUMENT])
def test_the_action_decides_and_not_the_status(
    engine: FakeEngine, client: EngineClient, code: Code, reason: str, action: str, group: type
) -> None:
    engine.on("Loudness", failing(code, reason, action=action))
    error = loudness_error(client)
    assert type(error) is group
    assert (error.status, error.reason) == (code.name, reason)


@pytest.mark.parametrize(
    ("code", "group"),
    [
        # gRPC's own answer to a message over the size limit: waiting does not make it smaller.
        (Code.RESOURCE_EXHAUSTED, EngineBroken),
        (Code.UNAVAILABLE, EngineBroken),
        (Code.INTERNAL, EngineBroken),
        (Code.UNIMPLEMENTED, EngineRefused),
    ],
)
def test_a_status_without_details_is_the_transports(
    engine: FakeEngine, client: EngineClient, code: Code, group: type
) -> None:
    engine.on("Loudness", failing(code))
    error = loudness_error(client)
    assert (type(error), error.status, error.reason) == (group, code.name, "")


def test_busy_without_a_delay_gets_one(engine: FakeEngine, client: EngineClient) -> None:
    engine.on("Loudness", failing(Code.RESOURCE_EXHAUSTED, "AUDIO_BUDGET"))
    assert loudness_error(client).retry_after_s == DEFAULT_RETRY_AFTER_S


def test_a_reason_of_another_domain_is_not_the_engines(
    engine: FakeEngine, client: EngineClient
) -> None:
    engine.on("Loudness", failing(Code.UNAVAILABLE, "NOT_READY", domain="proxy.example"))
    assert type(loudness_error(client)) is EngineBroken


def test_the_engines_text_is_not_shown(engine: FakeEngine, client: EngineClient) -> None:
    text = "/scratch/clients/openaudio/media/recordings/1/original.wav: moov atom not found"
    engine.on("Loudness", failing(Code.INVALID_ARGUMENT, "MEDIA_UNREADABLE", message=text))
    error = loudness_error(client)
    assert "scratch" not in str(error)
    assert error.detail == text


def test_a_call_this_app_may_not_make_names_the_method(
    engine: FakeEngine, client: EngineClient
) -> None:
    engine.on(
        "ListModelSets",
        lambda _request, context: context.abort(
            Code.PERMISSION_DENIED, "this client may not call this method"
        ),
    )
    with pytest.raises(EngineRefused, match=r"AdminService\.ListModelSets") as caught:
        client.models()
    assert caught.value.method == "AdminService.ListModelSets"
    assert caught.value.status == "PERMISSION_DENIED"


def test_a_job_error_maps_like_a_status() -> None:
    busy = from_job_error(
        job_error("RESOURCE_EXHAUSTED", "AUDIO_BUDGET", after_ms=2500), "JobsService.Submit"
    )
    assert type(busy) is EngineBusy
    assert busy.retry_after_s == 2.5
    late = from_job_error(job_error("DEADLINE_EXCEEDED", "DEADLINE_OVER"), "JobsService.Submit")
    assert (type(late), late.reason) == (EngineBroken, "DEADLINE_OVER")
    fault = from_job_error(job_error("INTERNAL", "INTERNAL"), "JobsService.Submit")
    assert (type(fault), fault.status) == (EngineRefused, "INTERNAL")


@pytest.mark.parametrize(
    ("reason", "action", "group", "name"),
    [
        ("UNKNOWN", "FINAL", EngineRefused, "(UNKNOWN_99)"),
        ("UNKNOWN", "WAIT", EngineBroken, "(UNKNOWN_99)"),
        ("AUDIO_BUDGET", "UNKNOWN", EngineBroken, "(action UNKNOWN_9)"),
        ("UNKNOWN", "UNKNOWN", EngineBroken, "(UNKNOWN_99, action UNKNOWN_9)"),
    ],
)
def test_a_number_of_a_newer_engine_is_a_failure_with_its_name(
    reason: str, action: str, group: type, name: str
) -> None:
    """proto3 keeps a number this copy of the contract has no name for."""
    error = from_job_error(job_error("UNAVAILABLE", reason, action=action), "JobsService.Submit")
    assert type(error) is group and name in str(error)


def test_a_code_of_a_newer_engine_is_a_failure_with_its_number() -> None:
    event = pb.JobError(code=77, reason=99, action=pb.ERROR_ACTION_COUNTED_RETRY)
    error = from_job_error(event, "JobsService.Submit")
    assert (type(error), error.status) == (EngineBroken, "UNKNOWN_77")


def test_a_name_of_a_newer_engine_is_shown(engine: FakeEngine, client: EngineClient) -> None:
    engine.on("Loudness", failing(Code.UNAVAILABLE, "FROM_THE_FUTURE", action="ASK_SOMEONE"))
    assert "(FROM_THE_FUTURE, action ASK_SOMEONE)" in str(loudness_error(client))


def test_a_reason_that_is_no_code_is_not_shown() -> None:
    """A code of the engine is shown; whatever else stands in its place is not."""
    text = "open /secret/path failed"
    assert "secret" not in str(engine_error("INTERNAL", reason=text, action=text))


@pytest.mark.parametrize(
    ("code", "reason", "says"),
    [
        ("RESOURCE_EXHAUSTED", "ROOM_WAIT_OVER", "no room"),
        ("INVALID_ARGUMENT", "SOURCE_MISSING", "file is not there"),
        ("INVALID_ARGUMENT", "DECODE_LIMIT", "a shorter part"),
        ("UNAVAILABLE", "SOURCE_REFUSED", "storage refused"),
        ("FAILED_PRECONDITION", "EXCEEDS_VRAM_BUDGET", "never fit"),
        ("RESOURCE_EXHAUSTED", "DEVICE_MEMORY_REFUSED", "less memory"),
        ("INVALID_ARGUMENT", "MEDIA_PROTECTED", "encrypted"),
        ("RESOURCE_EXHAUSTED", "SCRATCH_FULL", "disk"),
    ],
)
def test_a_reason_has_a_sentence_of_its_own(code: str, reason: str, says: str) -> None:
    assert says in str(from_job_error(job_error(code, reason), "JobsService.Submit"))


def test_a_read_only_model_store_is_said_in_plain_words() -> None:
    """The engine's answer to an uninstall."""
    error = engine_error(
        "FAILED_PRECONDITION",
        reason="MODEL_STORE_NOT_WRITABLE",
        action="FINAL",
        detail="/models/engine/x: EROFS",
    )
    assert type(error) is EngineRefused
    assert str(error) == (
        "the engine's model folder is read-only, so models cannot be installed, removed or converted "
        "from here"
    )


REASONS = sorted(
    name.removeprefix("ERROR_REASON_") for name in pb.ErrorReason.DESCRIPTOR.values_by_name
)


@pytest.mark.parametrize("reason", [r for r in REASONS if r != "UNSPECIFIED"])
def test_every_reason_of_the_contract_has_an_outcome_for_the_user(reason: str) -> None:
    """A reason that a new contract brings needs a sentence here, or this fails."""
    # A code no status has: a reason without words of its own falls to the general sentence.
    event = job_error("INTERNAL", reason)
    error = from_job_error(event, "")
    group = {"WAIT": EngineBusy, "COUNTED_RETRY": EngineBroken, "FINAL": EngineRefused}
    assert type(error) is group[action_of(reason)]
    assert str(error) != FAILED and reason not in str(error)
    # `run_freeing_memory` takes these words for this app's own card.
    assert "out of memory" not in str(error).lower()


def test_every_action_of_the_contract_is_one_this_app_knows() -> None:
    known = {"UNSPECIFIED", "WAIT", "COUNTED_RETRY", "FINAL"}
    assert {
        name.removeprefix("ERROR_ACTION_") for name in pb.ErrorAction.DESCRIPTOR.values_by_name
    } == known
