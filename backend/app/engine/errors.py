"""What a failed engine call means for its caller: three groups, named by what to do next.

* `EngineBusy`: nothing is wrong; ask again after `retry_after_s`.
* `EngineRefused`: asking again gives the same answer; `str(exc)` says why and may be shown to the user.
* `EngineBroken`: the engine failed or is not there; one more try is worth it. `accepted` tells the two
  apart: whether the engine had taken the work when it broke.

The group comes from the status and the machine-readable reason, never from the engine's text, which can
quote a path: that text is only in `detail`, for the log. A failed call carries `google.rpc.ErrorInfo` and
`google.rpc.RetryInfo` (https://grpc.io/docs/guides/error/); a job that failed after it was accepted
carries the same values in a `JobError`, which also says whether the same request may succeed later
(`retryable`): the engine answers the same id with the same error again when it may not.
"""

from __future__ import annotations

from typing import Final, Self, cast

import grpc
from google.rpc import error_details_pb2
from grpc_status import rpc_status

from app.engine._gen import engine_pb2 as pb

ERROR_DOMAIN: Final = "ot-engine.v1"
# Wait before asking a busy engine again when it named no delay.
DEFAULT_RETRY_AFTER_S: Final = 5.0


class EngineError(RuntimeError):
    """`str(exc)` never holds the engine's own text; it ends with the method when one is known."""

    def __init__(
        self,
        message: str,
        *,
        method: str = "",
        status: str = "",
        reason: str = "",
        detail: str = "",
        retry_after_s: float | None = None,
    ) -> None:
        super().__init__(f"{message} ({method})" if method else message)
        self.message = message
        self.method = method
        self.status = status
        self.reason = reason
        self.detail = detail
        self.retry_after_s = retry_after_s
        # Set by the client: the engine had answered with an event before this happened.
        self.accepted = False

    def of(self, engine: str) -> Self:
        """The same, saying which engine it is about, for an install with two."""
        self.args = (f"{engine}: {self}",)
        return self


class EngineBusy(EngineError):
    retry_after_s: float


class EngineRefused(EngineError):
    pass


class EngineBroken(EngineError):
    pass


_BUSY_REASONS: Final = frozenset(
    {"QUEUE_FULL", "AUDIO_BUDGET", "DEVICE_BYTES", "NOT_READY", "DRAINING"}
)
_REFUSED_STATUSES: Final = frozenset(
    {
        "INVALID_ARGUMENT",
        "FAILED_PRECONDITION",
        "PERMISSION_DENIED",
        "UNAUTHENTICATED",
        "UNIMPLEMENTED",
        "NOT_FOUND",
        "OUT_OF_RANGE",
    }
)
# Also what an install or a change of precision says that failed on it, which has a code of its own.
STORE_READ_ONLY: Final = "the engine's model folder is read-only, so models cannot be installed, removed or converted from here"
_BY_REASON: Final[dict[str, str]] = {
    "UNKNOWN_FEATURE": "the engine does not have a feature this needs",
    "MODEL_REVISION": "the engine has another revision of this model",
    "MEDIA_UNREADABLE": "the engine cannot read this recording",
    "NO_AUDIO_TRACK": "this recording has no such audio track",
    "DURATION_LIMIT": "this recording is longer than the engine accepts",
    "MODEL_NOT_SERVED": "the engine does not serve this model",
    "MODEL_NOT_OFFERED": "the engine is not set up to offer this model",
    "LICENCE_NOT_ACCEPTED": "the licence of this model has not been accepted on the engine",
    "MODEL_NOT_INSTALLED": "this model is not installed on the engine",
    "MODEL_STORE_NOT_WRITABLE": STORE_READ_ONLY,
    "EXCEEDS_VRAM_BUDGET": "this can never fit into the memory the engine may use on its card",
    "RESULT_TOO_LARGE": "the result would be larger than the engine returns; ask for less",
}
_BY_STATUS: Final[dict[str, str]] = {
    "INVALID_ARGUMENT": "the engine does not accept this request",
    "FAILED_PRECONDITION": "the engine cannot do this as it is set up",
    "PERMISSION_DENIED": "the engine does not allow this app to make this call",
    "UNAUTHENTICATED": "the engine does not accept this app's secret",
    "UNIMPLEMENTED": "the engine does not know this call",
    "NOT_FOUND": "the engine does not know this job",
    "UNAVAILABLE": "the engine cannot be reached or had to stop",
    "DEADLINE_EXCEEDED": "the engine did not finish in time",
}


def engine_error(
    status: str,
    *,
    reason: str = "",
    method: str = "",
    detail: str = "",
    retry_after_s: float | None = None,
    retryable: bool = True,
) -> EngineError:
    """The exception for a gRPC status name and an `ErrorReason` name without its prefix.
    `retryable` False: the engine itself says that asking again gives the same answer.

    RESOURCE_EXHAUSTED without a reason is not the engine's admission: gRPC itself gives it for a message
    over the size limit, and waiting does not help that.
    """
    if retryable and reason in _BUSY_REASONS:
        delay = DEFAULT_RETRY_AFTER_S if retry_after_s is None else retry_after_s
        return EngineBusy(
            "the engine is busy",
            method=method,
            status=status,
            reason=reason,
            detail=detail,
            retry_after_s=delay,
        )
    refused = not retryable or reason in _BY_REASON or status in _REFUSED_STATUSES
    cls = EngineRefused if refused else EngineBroken
    message = _BY_REASON.get(reason) or _BY_STATUS.get(status, "the engine failed")
    return cls(message, method=method, status=status, reason=reason, detail=detail)


def from_rpc(exc: grpc.RpcError, method: str) -> EngineError:
    """The exception for a call that ended with a status."""
    # Every RpcError a call raises is that call too (gRPC Python API, "RpcError"); the stubs do not say so.
    reason, retry_after_s = _rich_details(cast(grpc.Call, exc))
    return engine_error(
        exc.code().name,
        reason=reason,
        method=method,
        detail=exc.details() or "",
        retry_after_s=retry_after_s,
    )


def from_job_error(error: pb.JobError, method: str) -> EngineError:
    """The exception for a job that failed after the engine had accepted it."""
    return engine_error(
        pb.ErrorCode.Name(error.code).removeprefix("ERROR_CODE_"),
        reason=_reason(pb.ErrorReason.Name(error.reason)),
        method=method,
        detail=error.message,
        retry_after_s=error.retry_after_ms / 1000 or None,
        retryable=error.retryable,
    )


def _reason(name: str) -> str:
    return "" if name.endswith("_UNSPECIFIED") else name.removeprefix("ERROR_REASON_")


def _rich_details(call: grpc.Call) -> tuple[str, float | None]:
    try:
        status = rpc_status.from_call(call)
    except ValueError:  # the details do not match the status: use the status alone
        return "", None
    reason, retry_after_s = "", None
    info, retry = error_details_pb2.ErrorInfo(), error_details_pb2.RetryInfo()
    for item in status.details if status is not None else ():
        if item.Unpack(info) and info.domain == ERROR_DOMAIN:
            reason = _reason(info.reason)
        elif item.Unpack(retry):
            retry_after_s = retry.retry_delay.ToTimedelta().total_seconds()
    return reason, retry_after_s
