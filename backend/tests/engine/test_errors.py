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
    EngineBroken,
    EngineBusy,
    EngineError,
    EngineRefused,
    engine_error,
    from_job_error,
)
from tests.engine.fake_engine import FakeEngine, refuse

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
    ("code", "reason", "group"),
    [
        (Code.RESOURCE_EXHAUSTED, "DEVICE_BYTES", EngineBusy),
        (Code.UNAVAILABLE, "NOT_READY", EngineBusy),
        (Code.UNAVAILABLE, "DRAINING", EngineBusy),
        (Code.UNAVAILABLE, "GPU_FAULT", EngineBroken),
        (Code.RESOURCE_EXHAUSTED, "RESULTS_UNCOLLECTED", EngineBusy),
        # The work had begun and is lost: a try, not a wait.
        (Code.RESOURCE_EXHAUSTED, "DEVICE_MEMORY_REFUSED", EngineBroken),
        (Code.RESOURCE_EXHAUSTED, "ROOM_WAIT_OVER", EngineRefused),
        (Code.INVALID_ARGUMENT, "SOURCE_MISSING", EngineRefused),
        (Code.INVALID_ARGUMENT, "DECODE_LIMIT", EngineRefused),
        # This app sends no URL that a new request could have anew.
        (Code.UNAVAILABLE, "SOURCE_REFUSED", EngineRefused),
        # A reason of a newer engine: its status decides, and a wait is never assumed.
        (Code.RESOURCE_EXHAUSTED, "FROM_THE_FUTURE", EngineBroken),
        (Code.FAILED_PRECONDITION, "FROM_THE_FUTURE", EngineRefused),
        # gRPC's own answer to a message over the size limit: waiting does not make it smaller.
        (Code.RESOURCE_EXHAUSTED, "", EngineBroken),
        (Code.INTERNAL, "", EngineBroken),
        (Code.INVALID_ARGUMENT, "", EngineRefused),
        (Code.FAILED_PRECONDITION, "LICENCE_NOT_ACCEPTED", EngineRefused),
        (Code.FAILED_PRECONDITION, "MODEL_NOT_SERVED", EngineRefused),
    ],
)
def test_group_of_a_status(
    engine: FakeEngine, client: EngineClient, code: Code, reason: str, group: type
) -> None:
    engine.on("Loudness", failing(code, reason))
    error = loudness_error(client)
    assert type(error) is group
    assert (error.status, error.reason) == (code.name, reason)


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
        pb.JobError(
            code=pb.ERROR_CODE_RESOURCE_EXHAUSTED,
            reason=pb.ERROR_REASON_AUDIO_BUDGET,
            retry_after_ms=2500,
            retryable=True,
        ),
        "JobsService.Submit",
    )
    assert type(busy) is EngineBusy
    assert busy.retry_after_s == 2.5
    late = from_job_error(
        pb.JobError(code=pb.ERROR_CODE_DEADLINE_EXCEEDED, retryable=True), "JobsService.Submit"
    )
    assert (type(late), late.reason) == (EngineBroken, "")


@pytest.mark.parametrize("code", ["INTERNAL", "UNAVAILABLE", "INVALID_ARGUMENT"])
def test_a_job_error_that_is_not_retryable_is_an_answer(code: str) -> None:
    """The engine replays it to the same id for as long as it keeps the job."""
    error = from_job_error(
        pb.JobError(code=pb.ErrorCode.Value(f"ERROR_CODE_{code}")), "JobsService.Submit"
    )
    assert type(error) is EngineRefused and error.status == code


def test_an_unknown_reason_or_code_of_a_newer_engine_is_a_failure_with_its_number() -> None:
    """proto3 keeps a number this copy of the contract has no name for."""
    error = from_job_error(
        pb.JobError(code=pb.ERROR_CODE_INVALID_ARGUMENT, reason=99), "JobsService.Submit"
    )
    assert (type(error), error.reason) == (EngineRefused, "UNKNOWN_99")
    assert "does not accept this request" in str(error) and "UNKNOWN_99" in str(error)
    both = from_job_error(pb.JobError(code=77, reason=99, retryable=True), "JobsService.Submit")
    assert (type(both), both.status) == (EngineBroken, "UNKNOWN_77")
    named = engine_error("UNAVAILABLE", reason="FROM_THE_FUTURE")
    assert str(named).endswith("(FROM_THE_FUTURE)")


def test_a_reason_that_is_no_code_is_not_shown() -> None:
    """A code of the engine is shown; whatever else stands in its place is not."""
    error = engine_error("INTERNAL", reason="open /secret/path failed")
    assert "secret" not in str(error)


@pytest.mark.parametrize(
    ("code", "reason", "retryable", "says"),
    [
        ("RESOURCE_EXHAUSTED", "ROOM_WAIT_OVER", False, "no room"),
        ("INVALID_ARGUMENT", "SOURCE_MISSING", False, "file is not there"),
        ("INVALID_ARGUMENT", "DECODE_LIMIT", False, "a shorter part"),
        ("UNAVAILABLE", "SOURCE_REFUSED", True, "storage refused"),
        ("FAILED_PRECONDITION", "EXCEEDS_VRAM_BUDGET", False, "never fit"),
        ("RESOURCE_EXHAUSTED", "DEVICE_MEMORY_REFUSED", True, "less memory"),
    ],
)
def test_a_reason_has_a_sentence_of_its_own(
    code: str, reason: str, retryable: bool, says: str
) -> None:
    event = pb.JobError(
        code=pb.ErrorCode.Value(f"ERROR_CODE_{code}"),
        reason=pb.ErrorReason.Value(f"ERROR_REASON_{reason}"),
        retryable=retryable,
        retry_after_ms=1000,
    )
    error = from_job_error(event, "JobsService.Submit")
    assert says in str(error)
    # `run_freeing_memory` takes these words for this app's own card.
    assert "out of memory" not in str(error).lower()


def test_a_read_only_model_store_is_said_in_plain_words() -> None:
    """The engine's answer to an uninstall."""
    error = engine_error(
        "FAILED_PRECONDITION", reason="MODEL_STORE_NOT_WRITABLE", detail="/models/engine/x: EROFS"
    )
    assert type(error) is EngineRefused
    assert str(error) == (
        "the engine's model folder is read-only, so models cannot be installed, removed or converted "
        "from here"
    )


def test_every_reason_of_the_contract_has_a_group() -> None:
    """A reason a new contract brings needs a decision, not the status' default by accident."""
    from app.engine import errors

    by_status_alone = {
        "UNSPECIFIED",
        "GPU_FAULT",
        # Only calls that manage models or redact, which this app does not make.
        "INSTALL_IN_PROGRESS",
        "MODEL_IN_USE",
        "MODEL_REQUIRED",
        "PRECISION_UNSUPPORTED",
        "UNDECLARED_CLOCK",
    }
    decided = by_status_alone | errors._BUSY_REASONS | set(errors._BY_REASON) | set(errors._LOST)
    names = pb.ErrorReason.DESCRIPTOR.values_by_name
    assert {name.removeprefix("ERROR_REASON_") for name in names} == decided
