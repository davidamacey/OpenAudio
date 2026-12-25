"""Files from the engine: whole and checked, or none; and why it refuses, in words."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import grpc
import pytest

from app.engine._gen import engine_pb2 as pb
from app.engine.client import EngineClient
from app.engine.contract import needed_features
from app.engine.errors import EngineBroken, EngineRefused
from app.engine.media_calls import (
    Produced,
    denoise_request,
    receive,
    refusal_in_words,
    separate_request,
)
from app.schemas.recordings import CleanRequest, SeparateRequest
from tests.engine.fake_engine import FakeEngine, refuse
from tests.engine.media_samples import RESIDUAL, SAM, TARGET, cleaned, flac, separated

BOTH = frozenset({TARGET, RESIDUAL})
Code = grpc.StatusCode


def got(messages: Any, folder: Path, expected: frozenset[int] = BOTH) -> dict[int, Produced]:
    return receive(iter(messages), folder, lambda _fraction: None, expected)


def test_two_parts_interleaved(tmp_path: Path) -> None:
    sound, rest = flac(0.1), flac(0.4)
    a, b = separated(TARGET, sound), separated(RESIDUAL, rest)
    done = got([m for pair in zip(a, b, strict=True) for m in pair], tmp_path)
    assert done[TARGET].path.read_bytes() == sound and done[RESIDUAL].path.read_bytes() == rest
    made = done[TARGET]
    assert (made.model, made.seed, made.preset, made.watermark) == (SAM, 2**63 + 5, "fast", "a1b2")
    assert len(list(tmp_path.iterdir())) == 2


def test_only_messages_with_a_fraction_tell_progress(tmp_path: Path) -> None:
    seen: list[float] = []
    messages = [
        pb.SeparateResponse(fraction=0.0),
        pb.SeparateResponse(fraction=0.7),
        *separated(TARGET, flac()),
    ]
    receive(iter(messages), tmp_path, seen.append)
    assert seen == [0.0, pytest.approx(0.7)]


def _wrong_sum() -> list[pb.SeparateResponse]:
    messages = separated(TARGET, flac())
    messages[-1].sha256 = "0" * 64
    return messages


def _wrong_size() -> list[pb.SeparateResponse]:
    messages = separated(TARGET, flac())
    messages[-1].bytes += 1
    return messages


def _not_flac() -> list[pb.SeparateResponse]:
    messages = separated(TARGET, flac())
    messages[-1].extension = "mp3"
    return messages


@pytest.mark.parametrize(
    ("messages", "why"),
    [
        (_wrong_sum() + separated(RESIDUAL, flac()), "checksum"),
        (separated(RESIDUAL, flac()) + _wrong_sum(), "checksum"),
        (_wrong_size(), "checksum"),
        (_not_flac(), "not FLAC"),
        (separated(TARGET, flac()), "before every file"),  # the residual is missing
        (separated(RESIDUAL, flac()), "before every file"),
        (separated(TARGET, flac()) + separated(RESIDUAL, flac())[:-1], "before every file"),
        ([pb.SeparateResponse(fraction=1.0)], "before every file"),
        ([], "before every file"),
        (separated(pb.AUDIO_PART_UNSPECIFIED, flac()), "not asked for"),
        (separated(TARGET, flac()) * 2, "not asked for"),
    ],
)
def test_what_is_not_whole_is_no_answer_and_leaves_no_file(
    tmp_path: Path, messages: list[pb.SeparateResponse], why: str
) -> None:
    with pytest.raises(EngineBroken, match=why):
        got(messages, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_residual_nobody_asked_for_is_refused(tmp_path: Path) -> None:
    with pytest.raises(EngineBroken, match="not asked for"):
        got(separated(RESIDUAL, flac()), tmp_path, frozenset({TARGET}))


def test_a_caller_that_leaves_halfway_leaves_no_file(tmp_path: Path) -> None:
    class Cancelled(Exception):
        pass

    def messages() -> Any:
        yield from separated(TARGET, flac())
        yield separated(RESIDUAL, flac())[0]
        assert len(list(tmp_path.iterdir())) == 2
        raise Cancelled

    with pytest.raises(Cancelled):
        got(messages(), tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_a_cleaned_file_has_no_parts(tmp_path: Path) -> None:
    data = flac()
    done = got(cleaned(data), tmp_path, frozenset({TARGET}))
    assert done[TARGET].path.read_bytes() == data
    assert done[TARGET].model.device == "cpu" and done[TARGET].seed is None


# --- requests ---------------------------------------------------------------------------------------


def ask(duration_s: float | None = 60.0, **params: Any) -> pb.SeparateRequest:
    return separate_request(
        SeparateRequest(prompt="a dog", **params),
        recording_id=uuid4(),
        key="recordings/x/original.mp4",
        duration_s=duration_s,
        deadline_s=99,
    )


def test_a_separation_as_the_contract_has_it() -> None:
    plain = ask()
    assert plain.source.scratch_path.endswith("/media/recordings/x/original.mp4")
    assert not plain.HasField("span") and not plain.HasField("seed"), "all of it, any seed"
    assert (plain.preset, plain.residual) == ("balanced", True)
    assert plain.find_spans == pb.FIND_SPANS_AUTO
    assert plain.audio_format == pb.AUDIO_EXPORT_FORMAT_FLAC and plain.deadline_s == 99
    assert needed_features(plain) == {"media.separate"}
    full = ask(start_s=5, seed=0, keep_residual=False, sound_spans=[{"start_s": 6, "end_s": 7}])
    assert (full.span.start_s, full.span.end_s) == (5, 60)
    assert full.HasField("seed") and not full.residual
    assert [(s.start_s, s.end_s) for s in full.sound_spans] == [(6, 7)]
    assert ask(end_s=9).span == pb.TimeSpan(start_s=0, end_s=9)


def test_strength_is_the_engines_work() -> None:
    request = denoise_request(
        CleanRequest(strength=0.0),
        recording_id=uuid4(),
        key="recordings/x/canonical.flac",
        deadline_s=9,
    )
    assert request.HasField("strength") and request.strength == 0
    assert needed_features(request) == {"media.denoise"}


# --- refusals ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "reason", "text", "said"),
    [
        (
            Code.INVALID_ARGUMENT,
            "DURATION_LIMIT",
            "the audio is longer than the 1250 seconds this call takes",
            "at most 20 minutes; choose a shorter part",
        ),
        (
            Code.INVALID_ARGUMENT,
            "",
            "the audio is longer than the 90 seconds this engine separates",
            "at most 90 seconds",
        ),
        (Code.INVALID_ARGUMENT, "DURATION_LIMIT", "new words", "choose a shorter part"),
        (
            Code.INVALID_ARGUMENT,
            "",
            "the prompt has 900 tokens; at most 512 are taken",
            "use fewer words, in English",
        ),
        (Code.INVALID_ARGUMENT, "", "prompt must hold 1..=200 characters", "in English"),
        (
            Code.INVALID_ARGUMENT,
            "",
            "the span starts after the recording ends",
            "outside the recording",
        ),
        (
            Code.INVALID_ARGUMENT,
            "",
            "no sound span lies in the part of the recording that is separated",
            "none of the marked places",
        ),
        (
            Code.INVALID_ARGUMENT,
            "",
            "the audio is shorter than 40 milliseconds, the least that can be separated",
            "too short",
        ),
        (
            Code.INVALID_ARGUMENT,
            "",
            "the audio is longer than the 14400 seconds in which a sound's spans are looked for; "
            "name them in sound_spans or set find_spans to off",
            "looks for a sound in at most 4 hours at once; choose a shorter part",
        ),
        (
            Code.INVALID_ARGUMENT,
            "",
            "the search for the sound's spans: 70 tokens",
            "could not be looked for by this description",
        ),
        (Code.INVALID_ARGUMENT, "", "new words", "does not accept this request"),
        (Code.FAILED_PRECONDITION, "LICENCE_NOT_ACCEPTED", "x", "licence of this model"),
        (Code.FAILED_PRECONDITION, "MODEL_NOT_INSTALLED", "x", "not installed on the engine"),
        (Code.FAILED_PRECONDITION, "MODEL_NOT_SERVED", "x", "does not serve this model"),
        (Code.FAILED_PRECONDITION, "UNKNOWN_FEATURE", "x", "does not offer this now"),
        (Code.FAILED_PRECONDITION, "EXCEEDS_VRAM_BUDGET", "x", "never fit into the memory"),
        (Code.FAILED_PRECONDITION, "", "no span model", "cannot do this as it is set up"),
    ],
)
def test_a_refusal_is_a_sentence(
    engine: FakeEngine, client: EngineClient, code: Code, reason: str, text: str, said: str
) -> None:
    def answer(_request: Any, context: grpc.ServicerContext) -> Any:
        refuse(context, code, reason, message=text)
        yield

    engine.on("Separate", answer)
    with (
        pytest.raises(EngineRefused) as caught,
        client.separate(ask(), on_tick=lambda: None, timeout_s=20) as messages,
    ):
        next(messages)
    sentence = refusal_in_words(caught.value)
    assert said in sentence
    for raw in ("_", "Service", "tokens", "span"):
        assert raw not in sentence


def test_a_search_for_the_places_that_no_model_does() -> None:
    exc = EngineRefused("the engine cannot do this as it is set up", status="FAILED_PRECONDITION")
    assert "mark the places" in refusal_in_words(exc, finding_spans=True)
