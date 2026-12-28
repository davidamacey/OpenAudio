"""The client against an engine in this process: version, features, secret, results and models."""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from pathlib import Path

import grpc
import pytest

from app.core.config import get_settings
from app.engine import client as client_module
from app.engine._gen import engine_pb2 as pb
from app.engine.client import (
    CAPACITY_TTL_S,
    EngineClient,
    get_client,
    get_sound_client,
    sound_clients,
)
from app.engine.errors import EngineBroken, EngineBusy, EngineRefused
from tests.engine.fake_engine import SECRET, FakeEngine, refuse, serving


def run(client: EngineClient, **kwargs: object) -> pb.JobResult:
    request = pb.SubmitRequest(job_id="job", analysis=pb.AnalysisOptions(events="auto"))
    return client.run_job(request, on_tick=lambda: None, timeout_s=20, **kwargs)


def test_secret_is_sent_and_not_logged(
    engine: FakeEngine, client: EngineClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    engine.on("Loudness", lambda _r, context: refuse(context, grpc.StatusCode.INTERNAL))
    with pytest.raises(EngineBroken) as caught:
        client.loudness(pb.LoudnessRequest(), on_tick=lambda: None, timeout_s=20)
    assert {m["authorization"] for m in engine.metadata} == {f"Bearer {SECRET}"}
    assert "MediaService.Loudness" in caplog.text
    assert SECRET not in caplog.text + repr(caught.value) + repr(caught.value.__cause__)


@pytest.mark.parametrize("content", ["", "\n", f"{SECRET}\nsecond line", f"{SECRET}\u00e9"])
def test_an_unusable_secret_is_refused_without_quoting_it(
    engine: FakeEngine, client: EngineClient, secret_file: Path, content: str
) -> None:
    secret_file.write_text(content)
    with pytest.raises(EngineRefused, match="secret file") as caught:
        client.capacity()
    assert SECRET not in str(caught.value)
    assert engine.metadata == []


def test_a_new_secret_file_is_used_by_the_next_call(
    client: EngineClient, secret_file: Path
) -> None:
    secret_file.write_text("the-old-secret")
    with pytest.raises(EngineRefused) as caught:
        client.capacity()
    assert caught.value.status == "UNAUTHENTICATED"
    secret_file.write_text(SECRET)
    assert client.offers("media.separate")


def test_offers_asks_again_only_after_its_time(engine: FakeEngine, secret_file: Path) -> None:
    now = [100.0]
    with serving(engine) as target:
        client = EngineClient(target, secret_file, clock=lambda: now[0])
        assert client.offers("media.separate")
        assert not client.offers("media.redact")
        engine.features.remove("media.separate")
        now[0] += CAPACITY_TTL_S - 0.5
        assert client.offers("media.separate")
        assert engine.capacity_calls == 1
        now[0] += 1
        assert not client.offers("media.separate")
        client.close()


def test_an_engine_that_is_not_there_is_not_a_no(secret_file: Path, engine: FakeEngine) -> None:
    with serving(engine) as target:
        pass
    client = EngineClient(target, secret_file)
    with pytest.raises(EngineBroken) as caught:
        client.offers("media.separate")
    assert caught.value.status == "UNAVAILABLE"
    client.close()


def test_another_contract_major_is_refused(engine: FakeEngine, client: EngineClient) -> None:
    engine.major = 2
    with pytest.raises(EngineRefused, match=r"contract 2\.23"):
        client.offers("media.separate")


def test_a_missing_feature_is_refused_before_anything_is_sent(
    engine: FakeEngine, client: EngineClient
) -> None:
    engine.features.remove("jobs.analysis.events")
    with pytest.raises(EngineRefused, match=r"jobs\.analysis\.events.*JobsService\.Submit"):
        run(client)
    assert not any(isinstance(r, pb.SubmitRequest) for r in engine.requests)


def test_a_job_gives_its_events_then_its_result(engine: FakeEngine, client: EngineClient) -> None:
    whole = pb.JobResult(analysis=pb.Analysis(events=[pb.SoundEvent(label="dog")] * 50))
    engine.chunk_bytes = 20
    engine.on(
        "Submit",
        lambda _request, _context: iter(
            [pb.JobEvent(progress=pb.Progress(fraction=0.5)), pb.JobEvent(result=whole)]
        ),
    )
    kinds: list[str | None] = []
    assert run(client, on_event=lambda e: kinds.append(e.WhichOneof("kind"))) == whole
    assert kinds == ["accepted", "progress"]
    assert engine.requests[-1].required_features == ["jobs.analysis.events"]
    assert engine.cancelled_jobs == []


def test_a_missing_part_is_never_a_result(engine: FakeEngine, client: EngineClient) -> None:
    engine.on(
        "Submit",
        lambda _request, _context: iter(
            [pb.JobEvent(result_chunk=pb.ResultChunk(seq=1, data=b"", last=True))]
        ),
    )
    with pytest.raises(EngineBroken, match="incomplete"):
        run(client)


def test_a_stream_without_an_end_is_broken_and_the_job_is_kept(
    engine: FakeEngine, client: EngineClient
) -> None:
    engine.on("Submit", lambda _r, _c: iter([]))
    with pytest.raises(EngineBroken) as caught:
        run(client)
    assert caught.value.accepted, "it was at work"
    assert engine.cancelled_jobs == []
    whole = pb.JobResult(audio_duration_s=3)
    engine.finish("job", pb.JobEvent(result=whole))
    kinds: list[str | None] = []
    assert run(client, on_event=lambda e: kinds.append(e.WhichOneof("kind"))) == whole
    assert kinds == [], "a job that has ended answers with its end alone"


def test_a_call_the_engine_did_not_take_says_so(engine: FakeEngine, client: EngineClient) -> None:
    engine.on("Submit", lambda _r, context: refuse(context, grpc.StatusCode.UNAVAILABLE))
    with pytest.raises(EngineBroken) as caught:
        run(client)
    assert not caught.value.accepted

    def breaks(_request: object, context: grpc.ServicerContext) -> Iterator[pb.JobEvent]:
        yield pb.JobEvent(progress=pb.Progress(fraction=0.5))
        refuse(context, grpc.StatusCode.UNAVAILABLE)

    engine.on("Submit", breaks)
    with pytest.raises(EngineBroken) as caught:
        run(client)
    assert caught.value.accepted


def test_a_broken_separation_says_whether_it_had_begun(
    engine: FakeEngine, client: EngineClient
) -> None:
    def breaks(_request: object, context: grpc.ServicerContext) -> Iterator[pb.SeparateResponse]:
        yield pb.SeparateResponse()
        refuse(context, grpc.StatusCode.UNAVAILABLE)

    engine.on("Separate", breaks)
    with (
        pytest.raises(EngineBroken) as caught,
        client.separate(pb.SeparateRequest(), on_tick=lambda: None, timeout_s=20) as messages,
    ):
        assert len(list(messages)) == 1
    assert caught.value.accepted


def test_a_result_is_held_until_it_is_collected(engine: FakeEngine, client: EngineClient) -> None:
    whole = pb.JobResult(audio_duration_s=3)
    engine.on("Submit", lambda *_: iter([pb.JobEvent(result=whole)]))
    engine.hold_most = 1

    def ask(job_id: str) -> pb.JobResult:
        request = pb.SubmitRequest(job_id=job_id, hold_until_collected=True)
        return client.run_job(request, on_tick=lambda: None, timeout_s=20)

    assert ask("one") == whole == ask("one"), "reading it does not end the hold"
    with pytest.raises(EngineBusy) as caught:
        ask("two")
    assert caught.value.reason == "RESULTS_UNCOLLECTED"
    client.collect("one")
    client.collect("one")
    client.collect("never there")
    assert engine.held_jobs() == [] and ask("two") == whole


def test_an_engine_without_holds_is_not_asked_to_end_one(
    engine: FakeEngine, client: EngineClient
) -> None:
    engine.features.remove("jobs.collect")
    client.collect("one")
    assert not any(isinstance(r, pb.CollectRequest) for r in engine.requests)


def test_a_job_the_engine_cancelled_is_not_retried(
    engine: FakeEngine, client: EngineClient
) -> None:
    engine.on("Submit", lambda _r, _c: iter([pb.JobEvent(cancelled=pb.Cancelled())]))
    with pytest.raises(EngineRefused) as caught:
        run(client)
    assert caught.value.status == "CANCELLED"


def test_every_call_has_a_deadline(engine: FakeEngine, client: EngineClient) -> None:
    left: dict[str, float | None] = {}

    def answer(name: str, reply: object):
        def script(_request, context):
            left[name] = context.time_remaining()
            return reply

        return script

    engine.on("Loudness", answer("loudness", pb.LoudnessResponse()))
    engine.on("EmbedAudioQuery", answer("query", pb.EmbedAudioQueryResponse()))
    engine.on("Denoise", answer("denoise", iter([pb.DenoiseResponse(last=True)])))
    engine.on("ListModelSets", answer("models", pb.ListModelSetsResponse()))
    client.loudness(pb.LoudnessRequest(), on_tick=lambda: None, timeout_s=100)
    client.embed_audio_query(pb.EmbedAudioQueryRequest(texts=["rain"]), timeout_s=100)
    client.models()
    with client.denoise(pb.DenoiseRequest(), on_tick=lambda: None, timeout_s=100) as messages:
        assert [m.last for m in messages] == [True]
    assert set(left) == {"loudness", "query", "denoise", "models"}
    # Without a deadline gRPC reports None or a time years away.
    assert all(value is not None and value < 1000 for value in left.values()), left


def test_models_show_licence_state_and_reason(engine: FakeEngine, client: EngineClient) -> None:
    engine.model_sets = [
        pb.ModelSetStatus(
            name="sam-audio-small",
            state=pb.MODEL_SET_STATE_NOT_INSTALLED,
            reason="run models pull",
            slot="",
            licence_use="custom-terms",
            licence_required=True,
            bytes_total=7,
            off_reason="licence",
        ),
        pb.ModelSetStatus(
            name="ced-base", state=pb.MODEL_SET_STATE_INSTALLED, slot="events", served=True
        ),
    ]
    sam, ced = client.models()
    assert (sam.installed, sam.licence_use, sam.licence_accepted) == (False, "custom-terms", False)
    assert (sam.off_reason, sam.off_message, sam.download_bytes) == (
        "licence",
        "run models pull",
        7,
    )
    assert (ced.slot, ced.served, ced.installed, ced.off_reason) == ("events", True, True, "")


def test_one_client_per_engine_and_process(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    with pytest.raises(EngineRefused, match="ENGINE_URL"):
        get_client()
    monkeypatch.setattr(settings, "engine_url", "http://ot-engine:8711")
    assert get_client() is get_client()
    assert sound_clients() == [get_client()]
    monkeypatch.setattr(settings, "engine_sound_url", "http://ot-engine-sound")
    with pytest.raises(EngineRefused, match="ENGINE_SOUND_SECRET_FILE"):
        get_sound_client()  # never with the first one's
    monkeypatch.setattr(settings, "engine_sound_secret_file", Path("/run/secrets/another"))
    assert sound_clients() == [get_sound_client(), get_client()]
    assert get_sound_client() is not get_client()
    parent = get_client()
    monkeypatch.setattr(client_module.os, "getpid", lambda: -1)
    assert get_client() is not parent


def test_a_call_without_a_stream_can_be_left_too(engine: FakeEngine, client: EngineClient) -> None:
    """gRPC tells the engine at once; without that it reads the file to its end for nobody."""
    ended = threading.Event()

    def works(_request: object, context: grpc.ServicerContext) -> pb.LoudnessResponse:
        context.add_callback(ended.set)
        ended.wait(30)
        return pb.LoudnessResponse()

    engine.on("Loudness", works)

    def tick() -> None:
        if any(isinstance(r, pb.LoudnessRequest) for r in engine.requests):
            raise KeyboardInterrupt

    # Kept, as a caller that logs it does: gRPC also ends a call that nothing refers to any more.
    with pytest.raises(KeyboardInterrupt) as caught:
        client.loudness(pb.LoudnessRequest(), on_tick=tick, timeout_s=20)
    assert ended.wait(5) and caught.tb is not None
