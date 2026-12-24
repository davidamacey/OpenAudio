"""An engine in this process: the servicers generated from the contract behind a real gRPC server on a
loopback port, so the client under test is the real one, over a real channel.

A test gives each call its answer as a function `(request, context) -> message(s)`. Like the real one, the
fake refuses a caller without the secret and one whose request needs a feature it does not offer.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from concurrent import futures
from contextlib import contextmanager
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
    "media.denoise",
    "media.loudness",
    "media.separate",
    "text.embed_audio_query",
)


def refuse(
    context: grpc.ServicerContext,
    code: grpc.StatusCode,
    reason: str = "",
    *,
    retry_after_s: float | None = None,
    message: str = "engine text",
    domain: str = "ot-engine.v1",
) -> None:
    """End the call as the engine does: a status with ErrorInfo and, for a busy one, RetryInfo."""
    details = []
    if reason:
        info = any_pb2.Any()
        info.Pack(error_details_pb2.ErrorInfo(reason=f"ERROR_REASON_{reason}", domain=domain))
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


class FakeEngine(
    rpc.AdminServiceServicer,
    rpc.JobsServiceServicer,
    rpc.MediaServiceServicer,
    rpc.TextServiceServicer,
):
    def __init__(self) -> None:
        self.features = list(FEATURES)
        self.major = 1
        self.capacity_calls = 0
        self.requests: list[Any] = []
        self.metadata: list[dict[str, str | bytes]] = []
        self.cancelled_jobs: list[str] = []
        # Set when a streamed call has ended for the engine, whoever ended it.
        self.stream_ended = threading.Event()
        self.model_sets: list[pb.ModelSetStatus] = []
        self.answers: dict[str, Callable[[Any, grpc.ServicerContext], Any]] = {}

    def on(self, method: str, answer: Callable[[Any, grpc.ServicerContext], Any]) -> None:
        self.answers[method] = answer

    def _enter(self, request: Any, context: grpc.ServicerContext) -> None:
        metadata = dict(context.invocation_metadata())
        self.metadata.append(metadata)
        self.requests.append(request)
        if metadata.get("authorization") != f"Bearer {SECRET}":
            context.abort(grpc.StatusCode.UNAUTHENTICATED, "missing or wrong internal secret")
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
        version = pb.ContractVersion(major=self.major, minor=12)
        return pb.CapacityResponse(contract_version=version, features=self.features)

    def ListModelSets(self, request, context):
        if "ListModelSets" in self.answers:
            return self._answer("ListModelSets", request, context)
        self._enter(request, context)
        return pb.ListModelSetsResponse(sets=self.model_sets)

    def Submit(self, request, context):
        for event in self._stream("Submit", request, context):
            yield pb.SubmitResponse(event=event)

    def Cancel(self, request, context):
        self._enter(request, context)
        self.cancelled_jobs.append(request.job_id)
        return pb.CancelResponse(found=True)

    def Separate(self, request, context):
        yield from self._stream("Separate", request, context)

    def Denoise(self, request, context):
        yield from self._stream("Denoise", request, context)

    def Loudness(self, request, context):
        return self._answer("Loudness", request, context)

    def EmbedAudioQuery(self, request, context):
        return self._answer("EmbedAudioQuery", request, context)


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
