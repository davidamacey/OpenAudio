"""What a failed engine call means for its caller: three groups, named by what to do next.

* `EngineBusy`: nothing is wrong; ask again after `retry_after_s`.
* `EngineRefused`: asking again gives the same answer; `str(exc)` says why and may be shown to the user.
* `EngineBroken`: the engine failed or is not there; one more try is worth it, and `counted` says whether it
  is one of the job's tries.

This is the one place that decides it. The engine says with every error what to do (`ErrorAction`) and why
(`ErrorReason`): a failed call in `google.rpc.ErrorInfo` (https://grpc.io/docs/guides/error/), a job that
failed after it was accepted in a `JobError`. The action gives the group and the reason the sentence. A status
without them is the transport's, and is all there is to go by. The engine's text decides nothing and is not
shown, for it can quote a path: it is only in `detail`, for the log.
"""

from __future__ import annotations

import re
from typing import Final, Self, cast

import grpc
from google.protobuf.descriptor import EnumDescriptor
from google.rpc import error_details_pb2
from grpc_status import rpc_status

from app.engine._gen import engine_pb2 as pb
from app.engine.owner import with_advice

ERROR_DOMAIN: Final = "ot-engine.v1"
# Wait before asking a busy engine again when it named no delay.
DEFAULT_RETRY_AFTER_S: Final = 5.0
FAILED: Final = "the engine failed"
_REASON_PREFIX: Final = "ERROR_REASON_"
_ACTION_PREFIX: Final = "ERROR_ACTION_"
# What gRPC says when nothing answers at the engine's address.
_NOT_THERE: Final = frozenset({"UNAVAILABLE", "DEADLINE_EXCEEDED"})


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
    @property
    def counted(self) -> bool:
        """Whether this was a try of the job. It was none when nothing answered at the engine's address; what
        the engine itself reports, and any other failure, which is a bug of one side, was one."""
        return self.accepted or bool(self.reason) or self.status not in _NOT_THERE


# Of the transport, which says no more.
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
_BUSY: Final = "the engine is busy"
CANCELLED: Final = "the job was cancelled in the engine; start it again"
# A sentence for every reason of the contract. Never the words "out of memory", which
# `context.run_freeing_memory` takes for this app's own models.
_BY_REASON: Final[dict[str, str]] = {
    "QUEUE_FULL": _BUSY,
    "AUDIO_BUDGET": _BUSY,
    "DEVICE_BYTES": _BUSY,
    # Results this app did not collect fill its part of the engine; it drops them after some hours.
    "RESULTS_UNCOLLECTED": _BUSY,
    "NOT_READY": "the engine is starting",
    "DRAINING": "the engine is stopping",
    "INSTALL_IN_PROGRESS": "the engine is installing a model",
    "SCRATCH_FULL": "the engine's disk for working files is full",
    # Broke at its work, which had begun and is lost.
    "GPU_FAULT": "the engine's card had a fault and is being reset",
    "DEVICE_FAULT": "the engine's card failed at this work",
    "DEVICE_MEMORY_REFUSED": "the engine's card had less memory than the engine counted on",
    "UNAVAILABLE": "the recording's storage or a model did not answer the engine",
    "DEADLINE_OVER": "the engine did not finish in time",
    "INTERNAL": "the engine had a fault of its own; its log says which",
    "CANCELLED": CANCELLED,
    # The engine, as it is.
    "UNKNOWN_FEATURE": "the engine does not have a feature this needs",
    "ENGINE_SETUP": "the engine cannot do this as it is set up",
    "MODEL_REVISION": "the engine has another revision of this model",
    "MODEL_NOT_SERVED": "the engine does not serve this model",
    "MODEL_NOT_OFFERED": "the engine is not set up to offer this model",
    "LICENCE_NOT_ACCEPTED": "the licence of this model has not been accepted on the engine",
    "MODEL_NOT_INSTALLED": "this model is not installed on the engine",
    "MODEL_IN_USE": "the engine is using this model",
    "MODEL_REQUIRED": "this model is part of every install of the engine",
    "MODEL_STORE_NOT_WRITABLE": STORE_READ_ONLY,
    "PRECISION_UNSUPPORTED": "the engine cannot run this model at the precision asked for",
    "EXCEEDS_VRAM_BUDGET": "this can never fit into the memory the engine may use on its card",
    "ROOM_WAIT_OVER": "there was no room on the engine's card in all the time a job may wait for it; try again later",
    "NO_SPAN_MODEL": "the engine has no model that finds where a sound is; mark the places, or leave it out",
    "NOT_ALLOWED": "the engine does not allow this app to make this call",
    # The recording.
    "MEDIA_UNREADABLE": "the engine cannot read this recording",
    "MEDIA_PROTECTED": "this recording is encrypted or protected",
    "FORMAT_UNSUPPORTED": "the engine does not read this format",
    "DECODE_FAILED": "the engine failed to read this recording",
    "DECODE_LIMIT": "reading this recording took more time or memory than the engine gives one file; "
    "a shorter part or another format may work",
    "NO_AUDIO_TRACK": "this recording has no such audio track",
    "NO_VIDEO_TRACK": "this recording has no video",
    "TOO_MANY_CHANNELS": "this recording has more channels than the engine takes",
    "LENGTH_UNKNOWN": "this file does not say how long it is; choose a range with an end",
    "DURATION_LIMIT": "this recording is longer than the engine accepts",
    "AUDIO_TOO_SHORT": "this is too short to work on; choose a longer range",
    "SOURCE_MISSING": "the recording's file is not there for the engine",
    "SOURCE_REFUSED": "the storage refused the engine this recording",
    # The request.
    "INVALID_REQUEST": "the engine does not accept this request",
    "REQUEST_TOO_LARGE": "this is more than the engine takes at once; ask for less",
    "RESULT_TOO_LARGE": "the result would be larger than the engine returns; ask for less",
    "PROMPT_TOO_LONG": "the description is too long for the model; use fewer words, in English",
    "SPAN_OUTSIDE": "the chosen range is outside the recording, or none of the marked places is in it",
    "SPAN_SEARCH_LIMIT": "this is too long to look for a sound in at once; choose a shorter part, "
    "or mark the places yourself",
    "UNDECLARED_CLOCK": "the times of this transcript may not be those of the recording; transcribe it again",
    "TEXT_DOES_NOT_FIT": "the text does not fit what is said there",
    "JOB_UNKNOWN": "the engine does not know this job",
}
# The form of `ErrorInfo.reason` (google/rpc/error_details.proto); only a code is ever shown.
_CODE: Final = re.compile(r"[A-Z][A-Z0-9_]{0,62}")
_UNKNOWN_CALLER: Final = "UNAUTHENTICATED"
_BY_STATUS: Final[dict[str, str]] = {
    "INVALID_ARGUMENT": "the engine does not accept this request",
    "FAILED_PRECONDITION": "the engine cannot do this as it is set up",
    "PERMISSION_DENIED": "the engine does not allow this app to make this call",
    _UNKNOWN_CALLER: "the engine does not accept this app's secret",
    "UNIMPLEMENTED": "the engine does not know this call",
    "NOT_FOUND": "the engine does not know this job",
    "UNAVAILABLE": "the engine cannot be reached or had to stop",
    "DEADLINE_EXCEEDED": "the engine did not finish in time",
}


def engine_error(
    status: str,
    *,
    reason: str = "",
    action: str | None = None,
    method: str = "",
    detail: str = "",
    retry_after_s: float | None = None,
) -> EngineError:
    """The exception for a gRPC status name and the names of an `ErrorReason` and an `ErrorAction` without
    their prefixes. `action` None: the error is the transport's, not the engine's."""
    group = _group(status, reason, action)
    # An unknown secret has the reason of every call that is not allowed.
    said = None if status == _UNKNOWN_CALLER else _BY_REASON.get(reason)
    message = with_advice(said or _BY_STATUS.get(status, FAILED), reason if said else status)
    if newer := _newer(reason, action):
        message += f" ({', '.join(newer)})"
    if group is EngineBusy and retry_after_s is None:
        retry_after_s = DEFAULT_RETRY_AFTER_S
    return group(
        message,
        method=method,
        status=status,
        reason=reason,
        detail=detail,
        retry_after_s=retry_after_s if group is EngineBusy else None,
    )


def _group(status: str, reason: str, action: str | None) -> type[EngineError]:
    if action is None:
        # RESOURCE_EXHAUSTED is here a message over gRPC's size limit, which no wait makes smaller.
        return EngineRefused if status in _REFUSED_STATUSES else EngineBroken
    if action == "FINAL":
        return EngineRefused
    # A wait counts no tries, so it is only for a reason this app knows. All else, also an action of a newer
    # engine, is another try that counts.
    return EngineBusy if action == "WAIT" and reason in _BY_REASON else EngineBroken


def _newer(reason: str, action: str | None) -> list[str]:
    """The names this copy of the contract does not have, for the message."""
    found = []
    if f"{_REASON_PREFIX}{reason}" not in pb.ErrorReason.DESCRIPTOR.values_by_name:
        found.append((reason, reason))
    if action and f"{_ACTION_PREFIX}{action}" not in pb.ErrorAction.DESCRIPTOR.values_by_name:
        found.append((action, f"action {action}"))
    return [said for name, said in found if _CODE.fullmatch(name)]


def from_rpc(exc: grpc.RpcError, method: str) -> EngineError:
    """The exception for a call that ended with a status."""
    # Every RpcError a call raises is that call too (gRPC Python API, "RpcError"); the stubs do not say so.
    reason, action, retry_after_s = _rich_details(cast(grpc.Call, exc))
    return engine_error(
        exc.code().name,
        reason=reason,
        action=action,
        method=method,
        detail=exc.details() or "",
        retry_after_s=retry_after_s,
    )


def from_job_error(error: pb.JobError, method: str) -> EngineError:
    """The exception for a job that failed after the engine had accepted it."""
    return engine_error(
        _name(pb.ErrorCode.DESCRIPTOR, error.code).removeprefix("ERROR_CODE_"),
        reason=_reason(_name(pb.ErrorReason.DESCRIPTOR, error.reason)),
        action=_name(pb.ErrorAction.DESCRIPTOR, error.action).removeprefix(_ACTION_PREFIX),
        method=method,
        detail=error.message,
        retry_after_s=error.retry_after_ms / 1000 or None,
    )


def _name(enum: EnumDescriptor, number: int) -> str:
    """proto3 keeps a number of a newer engine that this copy of the contract has no name for."""
    known = enum.values_by_number.get(number)
    return known.name if known is not None else f"UNKNOWN_{number}"


def _reason(name: str) -> str:
    return "" if name.endswith("_UNSPECIFIED") else name.removeprefix(_REASON_PREFIX)


def _rich_details(call: grpc.Call) -> tuple[str, str | None, float | None]:
    """The reason, the action (None: no word of the engine) and the delay."""
    try:
        status = rpc_status.from_call(call)
    except ValueError:  # the details do not match the status: use the status alone
        return "", None, None
    reason, action, retry_after_s = "", None, None
    info, retry = error_details_pb2.ErrorInfo(), error_details_pb2.RetryInfo()
    for item in status.details if status is not None else ():
        if item.Unpack(info) and info.domain == ERROR_DOMAIN:
            reason = _reason(info.reason)
            action = info.metadata.get("action", "").removeprefix(_ACTION_PREFIX)
        elif item.Unpack(retry):
            retry_after_s = retry.retry_delay.ToTimedelta().total_seconds()
    return reason, action, retry_after_s
