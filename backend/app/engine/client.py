"""Calls to the audio engine over one channel per process.

* The channel opens on first use, never at import, and a forked child opens its own: gRPC does not support
  using a parent's channel after a fork.
* gRPC sets no deadline by itself (https://grpc.io/docs/guides/deadlines/), so every call here has one.
* Every failure is an `EngineError` that names the method. A call the engine refuses for this app is one
  too, never an empty answer.
* A submitted job goes on in the engine when its stream ends. `run_job` therefore cancels the job when
  this side gives it up, and leaves it alone when the connection broke or this side says `KeepsRunning`:
  the same `job_id` finds it again.
"""

from __future__ import annotations

import contextlib
import logging
import os
import threading
import time
from collections.abc import Callable, Generator, Iterator
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Final

import grpc

from app.core.config import get_settings
from app.engine._gen import engine_pb2 as pb
from app.engine._gen import engine_pb2_grpc as rpc
from app.engine.cancel import TICK_S, Stream, follow
from app.engine.capability import COLLECT
from app.engine.config import NOT_CONFIGURED, auth_metadata, grpc_target
from app.engine.contract import StampedRequest, check_version, stamp
from app.engine.errors import EngineError, EngineRefused, engine_error, from_job_error, from_rpc
from app.engine.leave import KeepsRunning
from app.engine.results import ResultParts

log = logging.getLogger(__name__)

# The engine's `server.max_message_bytes`. Python's default is 4 MiB, and one score table may be larger.
MAX_MESSAGE_BYTES: Final = 16 * 1024 * 1024
CAPACITY_TTL_S: Final = 10.0
# Deadline of the calls that only read or change a little state.
SHORT_CALL_S: Final = 5.0

_CHANNEL_OPTIONS: Final = (
    ("grpc.max_receive_message_length", MAX_MESSAGE_BYTES),
    ("grpc.max_send_message_length", MAX_MESSAGE_BYTES),
    # Finds an engine that is gone without a word in 40 s and not at a job's deadline, hours later
    # (https://grpc.io/docs/guides/keepalive/).
    ("grpc.keepalive_time_ms", 30_000),
    ("grpc.keepalive_timeout_ms", 10_000),
)


def _state_word(state: pb.ModelSetState) -> str:
    """The state without its prefix; a newer engine may send one this copy of the contract lacks."""
    known = pb.ModelSetState.DESCRIPTOR.values_by_number.get(state)
    return known.name.removeprefix("MODEL_SET_STATE_").lower() if known else "unspecified"


# The steps of an install at work, in words; the other phases are ends.
_INSTALLING: Final = {
    pb.MODEL_INSTALL_PHASE_PULLING: "downloading",
    pb.MODEL_INSTALL_PHASE_CONVERTING: "converting",
    pb.MODEL_INSTALL_PHASE_EXPORTING: "converting",
    pb.MODEL_INSTALL_PHASE_VERIFYING: "verifying",
}


@dataclass(frozen=True)
class EngineModel:
    """One model set of the engine, as the model page shows it."""

    name: str
    slot: str  # the analysis slot it serves; empty for speech and other sets
    served: bool
    installed: bool
    state: str  # `installed`, `not_installed`, `stale` (another version is on disk) or `failed`
    installing: str  # what an install at work does now, in words; empty without one
    store_read_only: (
        bool  # its last install or change of precision failed on a read-only model folder
    )
    optional: bool  # the engine's stack does not start with it
    resident: bool
    offered: bool
    in_stack: bool
    licence_use: str  # `any`, `custom-terms` or `non-commercial`
    licence_required: bool
    licence_accepted: bool
    licence_checked: str
    download_bytes: int
    device_bytes: int  # 0: on the CPU, or not known
    off_reason: str  # a code when it is not served, as in `AnalysisSlotReport.reason`
    off_message: str  # the same in words

    @classmethod
    def of(cls, status: pb.ModelSetStatus) -> EngineModel:
        return cls(
            name=status.name,
            slot=status.slot,
            served=status.served,
            installed=status.state == pb.MODEL_SET_STATE_INSTALLED,
            state=_state_word(status.state),
            installing=_INSTALLING.get(status.job.phase, ""),
            store_read_only=status.job.phase == pb.MODEL_INSTALL_PHASE_FAILED
            and status.job.failure == pb.MODEL_INSTALL_FAILURE_NOT_WRITABLE,
            optional=status.optional,
            resident=status.resident,
            offered=status.offered,
            in_stack=status.in_stack,
            licence_use=status.licence_use,
            licence_required=status.licence_required,
            licence_accepted=status.licence_accepted,
            licence_checked=status.licence_checked,
            download_bytes=status.bytes_total,
            device_bytes=status.device_bytes,
            off_reason=status.off_reason,
            off_message=status.off_message or status.reason,
        )


class EngineClient:
    def __init__(
        self,
        target: str,
        secret_file: Path,
        *,
        name: str = "",
        clock: Callable[[], float] = time.monotonic,
        tick_s: float = TICK_S,
    ) -> None:
        """`name` is for the messages of an install with two engines."""
        self._name = name
        self._target = target
        self._secret_file = secret_file
        self._clock = clock
        self._tick_s = tick_s
        self._lock = threading.Lock()
        self._channel: grpc.Channel | None = None
        self._capacity: tuple[float, pb.CapacityResponse] | None = None

    # --- what the engine can do ----------------------------------------------------------------
    def capacity(self) -> pb.CapacityResponse:
        """Version, features, card and capabilities; at most `CAPACITY_TTL_S` old."""
        known = self._capacity
        if known is not None and self._clock() - known[0] < CAPACITY_TTL_S:
            return known[1]
        method = "AdminService.Capacity"
        stub = rpc.AdminServiceStub(self._open())
        request = pb.CapacityRequest()
        reply: pb.CapacityResponse = self._unary(method, stub.Capacity, request, SHORT_CALL_S)
        check_version(reply, method)
        self._capacity = (self._clock(), reply)
        return reply

    def offers(self, feature: str) -> bool:
        """Whether the engine has `feature`. Raises when it cannot be asked: unknown is not "no"."""
        return feature in self.capacity().features

    def models(self) -> list[EngineModel]:
        """Every model set the engine knows, installed or not, by name."""
        method = "AdminService.ListModelSets"
        if not self.offers("admin.models"):
            raise EngineRefused(
                "the engine does not offer admin.models", method=method, reason="UNKNOWN_FEATURE"
            )
        stub = rpc.AdminServiceStub(self._open())
        reply = self._unary(method, stub.ListModelSets, pb.ListModelSetsRequest(), SHORT_CALL_S)
        return [EngineModel.of(status) for status in reply.sets]

    # --- jobs ----------------------------------------------------------------------------------
    def run_job(
        self,
        request: pb.SubmitRequest,
        *,
        on_tick: Callable[[], None],
        timeout_s: float,
        on_event: Callable[[pb.JobEvent], None] | None = None,
    ) -> pb.JobResult:
        """Run a job to its end, or join the one already there under this `job_id`.

        `on_tick` runs at least once a second; what it or `on_event` raises cancels the job in the engine,
        except `KeepsRunning`, and is raised here. `on_event` gets the events before the end: accepted, progress and finished
        analysis slots. After `EngineBusy` or `EngineBroken` the same `job_id` may be sent again
        (`exc.accepted`: the engine had the job); a caller that gives up instead calls `cancel`.
        """
        method = "JobsService.Submit"
        stub = rpc.JobsServiceStub(self._open())
        call = self._start(method, stub.Submit, request, timeout_s)
        parts = ResultParts(method)
        # The first event is `accepted`, or the end of a job that had finished: either way it is there.
        accepted = False
        try:
            with closing(follow(call, on_tick, self._tick_s)) as messages:
                for message in messages:
                    accepted = True
                    result = _ended(message.event, parts, method)
                    if result is not None:
                        return result
                    if on_event is not None and not message.event.HasField("result_chunk"):
                        on_event(message.event)
            raise engine_error(
                "UNAVAILABLE", method=method, detail="the stream ended without a result"
            )
        except grpc.RpcError as exc:
            error = self._failed(exc, method)
            error.accepted = accepted
            raise error from exc
        except EngineError as exc:
            exc.accepted = accepted
            raise
        except KeepsRunning:
            raise
        except BaseException:
            self._abandon(request.job_id)
            raise

    def cancel(self, job_id: str) -> bool:
        """Stop a job; False when the engine does not know it. The engine answers this id with
        `cancelled` from then on, so a new try needs a new id."""
        stub = rpc.JobsServiceStub(self._open())
        request = pb.CancelRequest(job_id=job_id)
        reply = self._unary("JobsService.Cancel", stub.Cancel, request, SHORT_CALL_S)
        return bool(reply.found)

    def collect(self, job_id: str) -> None:
        """The result of this job is stored here, so the engine need not hold it any more
        (`SubmitRequest.hold_until_collected`). Safe to repeat, and for a job it does not know."""
        if not self.offers(COLLECT):
            return  # it held nothing
        stub = rpc.JobsServiceStub(self._open())
        request = pb.CollectRequest(job_ids=[job_id])
        self._unary("JobsService.Collect", stub.Collect, request, SHORT_CALL_S)

    # --- one call each -------------------------------------------------------------------------
    @contextlib.contextmanager
    def separate(
        self, request: pb.SeparateRequest, *, on_tick: Callable[[], None], timeout_s: float
    ) -> Iterator[Iterator[pb.SeparateResponse]]:
        """`with client.separate(...) as messages`: progress and file bytes as they come. Leaving the
        block stops the engine's work."""
        method = "MediaService.Separate"
        stub = rpc.MediaServiceStub(self._open())
        call = self._start(method, stub.Separate, request, timeout_s)
        with closing(self._messages(method, follow(call, on_tick, self._tick_s))) as messages:
            yield messages

    @contextlib.contextmanager
    def denoise(
        self, request: pb.DenoiseRequest, *, on_tick: Callable[[], None], timeout_s: float
    ) -> Iterator[Iterator[pb.DenoiseResponse]]:
        """As `separate`, for the cleaned recording."""
        method = "MediaService.Denoise"
        stub = rpc.MediaServiceStub(self._open())
        call = self._start(method, stub.Denoise, request, timeout_s)
        with closing(self._messages(method, follow(call, on_tick, self._tick_s))) as messages:
            yield messages

    def loudness(
        self, request: pb.LoudnessRequest, *, on_tick: Callable[[], None], timeout_s: float
    ) -> pb.LoudnessResponse:
        """The engine reads the whole file for it. `on_tick` as in `run_job`: what it raises ends the call."""
        method = "MediaService.Loudness"
        stamp(request, self._features(), method)
        stub = rpc.MediaServiceStub(self._open())
        metadata = auth_metadata(self._secret_file)
        call = stub.Loudness.future(request, timeout=timeout_s, metadata=metadata)
        try:
            while True:
                on_tick()
                with contextlib.suppress(grpc.FutureTimeoutError):
                    reply: pb.LoudnessResponse = call.result(timeout=self._tick_s)
                    return reply
        except grpc.RpcError as exc:
            raise self._failed(exc, method) from exc
        finally:
            call.cancel()  # nothing, when it has ended

    def embed_audio_query(
        self, request: pb.EmbedAudioQueryRequest, *, timeout_s: float
    ) -> pb.EmbedAudioQueryResponse:
        method = "TextService.EmbedAudioQuery"
        stamp(request, self._features(), method)
        stub = rpc.TextServiceStub(self._open())
        reply: pb.EmbedAudioQueryResponse = self._unary(
            method, stub.EmbedAudioQuery, request, timeout_s
        )
        return reply

    def close(self) -> None:
        """Close the channel, which ends its running calls; the next call opens a new one."""
        with self._lock:
            channel, self._channel = self._channel, None
        if channel is not None:
            channel.close()

    # --- plumbing ------------------------------------------------------------------------------
    def _open(self) -> grpc.Channel:
        with self._lock:
            if self._channel is None:
                self._channel = grpc.insecure_channel(self._target, options=_CHANNEL_OPTIONS)
            return self._channel

    def _features(self) -> frozenset[str]:
        return frozenset(self.capacity().features)

    def _unary[Q, R](
        self, method: str, call: grpc.UnaryUnaryMultiCallable[Q, R], request: Q, timeout_s: float
    ) -> R:
        metadata = auth_metadata(self._secret_file)
        try:
            return call(request, timeout=timeout_s, metadata=metadata)
        except grpc.RpcError as exc:
            raise self._failed(exc, method) from exc

    def _start[Q: StampedRequest, R](
        self, method: str, call: grpc.UnaryStreamMultiCallable[Q, R], request: Q, timeout_s: float
    ) -> Stream[R]:
        stamp(request, self._features(), method)
        return call(request, timeout=timeout_s, metadata=auth_metadata(self._secret_file))

    def _messages[R](self, method: str, messages: Generator[R]) -> Generator[R]:
        accepted = False
        try:
            with closing(messages):
                for message in messages:
                    accepted = True
                    yield message
        except grpc.RpcError as exc:
            error = self._failed(exc, method)
            error.accepted = accepted
            raise error from exc

    def _failed(self, exc: grpc.RpcError, method: str) -> EngineError:
        # The next engine at this address may be another build: ask it again.
        self._capacity = None
        error = from_rpc(exc, method)
        if self._name:
            error.of(self._name)
        log.warning("engine: %s %s: %s", error, error.status, error.detail)
        return error

    def _abandon(self, job_id: str) -> None:
        try:
            self.cancel(job_id)
        except EngineError:
            log.warning("engine job %s was not cancelled; it runs to its own end", job_id)


def _ended(event: pb.JobEvent, parts: ResultParts, method: str) -> pb.JobResult | None:
    """The result when `event` completes it; raises when the job ended without one."""
    if event.HasField("error"):
        raise from_job_error(event.error, method)
    if event.HasField("cancelled"):
        raise EngineRefused(
            "the job was cancelled in the engine; start it again",
            method=method,
            status="CANCELLED",
        )
    if event.HasField("result"):
        return event.result
    return parts.add(event.result_chunk) if event.HasField("result_chunk") else None


def get_client() -> EngineClient:
    """The client of the engine for speech and analysis. `EngineRefused` when none is set up."""
    settings = get_settings()
    return _client(os.getpid(), grpc_target(settings.engine_url), settings.engine_secret_file, "")


def get_sound_client() -> EngineClient:
    """The client of the engine at ENGINE_SOUND_URL, with that engine's own secret."""
    settings = get_settings()
    secret_file = settings.engine_sound_secret_file
    if secret_file is None:  # the settings refuse the address without it
        raise EngineRefused(
            "the sound engine has no secret (ENGINE_SOUND_SECRET_FILE)", reason=NOT_CONFIGURED
        )
    return _client(os.getpid(), grpc_target(settings.engine_sound_url), secret_file, "sound engine")


def sound_clients() -> list[EngineClient]:
    """The engines that may separate and clean, in the order they are asked (`routing.sound_route`)."""
    settings = get_settings()
    found = [get_sound_client()] if settings.engine_sound_url else []
    if settings.engine_url and settings.has_engine:
        found.append(get_client())
    return found


@lru_cache
def _client(_pid: int, target: str, secret_file: Path, name: str) -> EngineClient:
    return EngineClient(target, secret_file, name=name)
