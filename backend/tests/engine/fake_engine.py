"""An engine in this process: the servicers generated from the contract behind a real gRPC server on a
loopback port, so the client under test is the real one, over a real channel.

A test gives each call its answer as a function `(request, context) -> message(s)`. Like the real one, the
fake refuses a caller without the secret and one whose request needs a feature it does not offer.

Jobs are kept by id, as the contract says of `JobsService` (and the engine does, `ot-engine-core`'s
registry): the script of `Submit` gives the events of a new job. One that ends the call before its first
event is a refusal and leaves no job. Else the job is there: `accepted` goes before the script's events, and
when the stream ends without a terminal event the job is still at work (`finish` ends it). The same id again
finds that job, whatever the new request says: still at work, it is `accepted` as `reattached`; ended, its
last event comes alone, except an error that another try may pass, after which the job runs anew. A result its request asked
to hold (`hold_until_collected`) is held until `Collect` or `Cancel`; while `hold_most` of them are, a new job
is refused.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from concurrent import futures
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import chain
from typing import Any

import grpc
from google.protobuf import any_pb2, duration_pb2
from google.rpc import code_pb2, error_details_pb2, status_pb2
from grpc_status import rpc_status

from app.engine._gen import engine_pb2 as pb
from app.engine._gen import engine_pb2_grpc as rpc

SECRET = "made-up-secret-for-tests-0123456789"
FEATURES = (
    "admin.models",
    "jobs.analysis.events",
    "jobs.collect",
    "media.denoise",
    "media.loudness",
    "media.separate",
    "text.embed_audio_query",
)


# What the engine says of a reason: `action` in its `grpc/status.rs`, which has one line for each. All the
# others are FINAL.
WAIT = [
    "QUEUE_FULL",
    "AUDIO_BUDGET",
    "DEVICE_BYTES",
    "NOT_READY",
    "DRAINING",
    "INSTALL_IN_PROGRESS",
    "RESULTS_UNCOLLECTED",
    "SCRATCH_FULL",
]
COUNTED_RETRY = [
    "GPU_FAULT",
    "DEVICE_MEMORY_REFUSED",
    "DEVICE_FAULT",
    "UNAVAILABLE",
    "DEADLINE_OVER",
]


def action_of(reason: str) -> str:
    if reason in WAIT:
        return "WAIT"
    return "COUNTED_RETRY" if reason in COUNTED_RETRY else "FINAL"


def job_error(code: str, reason: str, *, action: str = "", after_ms: int = 0) -> pb.JobError:
    """As the engine ends a job. `UNKNOWN` for the reason or the action: a number of a newer contract."""
    does = action or action_of(reason)
    return pb.JobError(
        code=pb.ErrorCode.Value(f"ERROR_CODE_{code}"),
        reason=dict(pb.ErrorReason.items()).get(f"ERROR_REASON_{reason}", 99),
        action=dict(pb.ErrorAction.items()).get(f"ERROR_ACTION_{does}", 9),
        retryable=does != "FINAL",
        retry_after_ms=after_ms,
    )


def refuse(
    context: grpc.ServicerContext,
    code: grpc.StatusCode,
    reason: str = "",
    *,
    action: str = "",
    retry_after_s: float | None = None,
    message: str = "engine text",
    domain: str = "ot-engine.v1",
) -> None:
    """End the call as the engine does: a status with ErrorInfo and, for a busy one, RetryInfo. Without a
    reason, as the transport does: a status alone."""
    details = []
    if reason:
        info = any_pb2.Any()
        said = {"action": f"ERROR_ACTION_{action or action_of(reason)}"}
        info.Pack(
            error_details_pb2.ErrorInfo(
                reason=f"ERROR_REASON_{reason}", domain=domain, metadata=said
            )
        )
        details.append(info)
    if retry_after_s is not None:
        delay = duration_pb2.Duration()
        delay.FromMilliseconds(int(retry_after_s * 1000))
        retry = any_pb2.Any()
        retry.Pack(error_details_pb2.RetryInfo(retry_delay=delay))
        details.append(retry)
    status = status_pb2.Status(
        code=code_pb2.Code.Value(code.name), message=message, details=details
    )
    context.abort_with_status(rpc_status.to_status(status))


TERMINAL = ("result", "error", "cancelled")


@dataclass
class FakeJob:
    """A job the engine knows; `end` is its terminal event once it has one."""

    request: pb.SubmitRequest
    end: pb.JobEvent | None = None
    collected: bool = False

    @property
    def held(self) -> bool:
        """Only a result is held: a job that failed has nothing to collect."""
        has_result = self.end is not None and self.end.HasField("result")
        return has_result and self.request.hold_until_collected and not self.collected

    @property
    def runs_again(self) -> bool:
        if self.end is None or not self.end.HasField("error"):
            return False
        # Final for the request as it was sent; the new one may have another URL.
        refused_url = self.end.error.reason == pb.ERROR_REASON_SOURCE_REFUSED
        return self.end.error.retryable or refused_url


def chunks(end: pb.JobEvent, size: int) -> list[pb.JobEvent]:
    """A result larger than `size` as its parts (`ResultChunk`); any other event as it is."""
    data = end.result.SerializeToString()
    if not end.HasField("result") or len(data) <= size:
        return [end]
    parts = [data[i : i + size] for i in range(0, len(data), size)]
    return [
        pb.JobEvent(result_chunk=pb.ResultChunk(seq=i, data=part, last=i == len(parts) - 1))
        for i, part in enumerate(parts)
    ]


class FakeEngine(
    rpc.AdminServiceServicer,
    rpc.JobsServiceServicer,
    rpc.MediaServiceServicer,
    rpc.TextServiceServicer,
):
    def __init__(self) -> None:
        self.secret = SECRET
        self.features = list(FEATURES)
        self.capabilities: list[pb.CapabilityStatus] = []
        self.major = 1
        self.capacity_calls = 0
        self.described: dict[str, Any] = {}  # more fields of `CapacityResponse`
        self.requests: list[Any] = []
        self.metadata: list[dict[str, str | bytes]] = []
        self.cancelled_jobs: list[str] = []
        self.jobs: dict[str, FakeJob] = {}
        self.hold_most = 512  # `server.result_cache_max`
        self.chunk_bytes = 4 * 1024 * 1024  # `server.result_chunk_bytes`
        # Set when a streamed call has ended for the engine, whoever ended it.
        self.stream_ended = threading.Event()
        self.model_sets: list[pb.ModelSetStatus] = []
        self.answers: dict[str, Callable[[Any, grpc.ServicerContext], Any]] = {}

    def on(self, method: str, answer: Callable[[Any, grpc.ServicerContext], Any]) -> None:
        self.answers[method] = answer

    def finish(self, job_id: str, end: pb.JobEvent) -> None:
        """End a job that is at work without a stream."""
        self.jobs[job_id].end = end

    def _enter(self, request: Any, context: grpc.ServicerContext) -> None:
        metadata = dict(context.invocation_metadata())
        self.metadata.append(metadata)
        self.requests.append(request)
        if metadata.get("authorization") != f"Bearer {self.secret}":
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "missing or wrong internal secret")
        if getattr(request, "job_id", None) in self.jobs:
            return  # what it needs was checked when the job came
        unknown = set(getattr(request, "required_features", ())) - set(self.features)
        if unknown:
            refuse(context, grpc.StatusCode.FAILED_PRECONDITION, "UNKNOWN_FEATURE")

    def _answer(self, method: str, request: Any, context: grpc.ServicerContext) -> Any:
        self._enter(request, context)
        return self.answers[method](request, context)

    def _stream(self, method: str, request: Any, context: grpc.ServicerContext) -> Iterator[Any]:
        context.add_callback(self.stream_ended.set)
        yield from self._answer(method, request, context)

    def Capacity(self, request, context):
        self.capacity_calls += 1
        self._enter(request, context)
        version = pb.ContractVersion(major=self.major, minor=23)
        return pb.CapacityResponse(
            contract_version=version,
            features=self.features,
            engine_version="0.8.0",
            capabilities=self.capabilities,
            **self.described,
        )

    def ListModelSets(self, request, context):
        if "ListModelSets" in self.answers:
            return self._answer("ListModelSets", request, context)
        self._enter(request, context)
        return pb.ListModelSetsResponse(sets=self.model_sets)

    def Submit(self, request, context):
        context.add_callback(self.stream_ended.set)
        self._enter(request, context)
        for event in self._events(request, context):
            yield pb.SubmitResponse(event=event)

    def _events(
        self, request: pb.SubmitRequest, context: grpc.ServicerContext
    ) -> Iterator[pb.JobEvent]:
        job = self.jobs.get(request.job_id)
        if job is not None and not job.runs_again:
            if job.end is None:
                yield pb.JobEvent(accepted=pb.Accepted(reattached=True))
            else:
                yield from chunks(job.end, self.chunk_bytes)
            return
        if job is None and len(self.held_jobs()) >= self.hold_most:
            refuse(
                context,
                grpc.StatusCode.RESOURCE_EXHAUSTED,
                "RESULTS_UNCOLLECTED",
                retry_after_s=1,
            )
        script = iter(self.answers["Submit"](request, context))
        first = next(script, None)  # may refuse
        job = self.jobs[request.job_id] = FakeJob(request)
        yield pb.JobEvent(accepted=pb.Accepted())
        for event in chain([first] if first is not None else [], script):
            if job.end is not None:  # cancelled meanwhile
                yield job.end
                return
            if event.WhichOneof("kind") in TERMINAL:
                job.end = event
            yield from chunks(event, self.chunk_bytes)

    def Cancel(self, request, context):
        self._enter(request, context)
        self.cancelled_jobs.append(request.job_id)
        job = self.jobs.get(request.job_id)
        if job is not None:
            job.collected = True
            job.end = job.end or pb.JobEvent(cancelled=pb.Cancelled())
        return pb.CancelResponse(found=job is not None)

    def held_jobs(self) -> list[str]:
        return [job_id for job_id, job in self.jobs.items() if job.held]

    def Collect(self, request, context):
        self._enter(request, context)
        released = set(self.held_jobs()) & set(request.job_ids)
        for job_id in released:
            self.jobs[job_id].collected = True
        return pb.CollectResponse(released=len(released))

    def Separate(self, request, context):
        yield from self._stream("Separate", request, context)

    def Denoise(self, request, context):
        yield from self._stream("Denoise", request, context)

    def Loudness(self, request, context):
        return self._answer("Loudness", request, context)

    def EmbedAudioQuery(self, request, context):
        return self._answer("EmbedAudioQuery", request, context)


def off(name: str, reason: str, *sets: str, defaults: int = 0) -> pb.CapabilityStatus:
    """A capability that is off, with the sets that could serve it; the first `defaults` are its default."""
    choices = [pb.CapabilityChoice(set=s, is_default=i < defaults) for i, s in enumerate(sets)]
    return pb.CapabilityStatus(name=name, state="off", reason=reason, choices=choices)


@contextmanager
def serving(engine: FakeEngine) -> Iterator[str]:
    """Run `engine` on a free loopback port; yields its `host:port`."""
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=8))
    rpc.add_AdminServiceServicer_to_server(engine, server)
    rpc.add_JobsServiceServicer_to_server(engine, server)
    rpc.add_MediaServiceServicer_to_server(engine, server)
    rpc.add_TextServiceServicer_to_server(engine, server)
    port = server.add_insecure_port("127.0.0.1:0")
    server.start()
    try:
        yield f"127.0.0.1:{port}"
    finally:
        server.stop(grace=None).wait(10)
