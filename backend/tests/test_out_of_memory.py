"""On a shared card a job that runs out of memory frees the idle models and tries once more."""

from typing import Any

import pytest

from app.workers.context import JobFailed, run_freeing_memory


class Calls:
    def __init__(self, *errors: BaseException) -> None:
        self.errors = list(errors)
        self.runs = 0
        self.freed = 0

    def handler(self, _ctx: Any) -> None:
        self.runs += 1
        if self.errors:
            raise self.errors.pop(0)

    def free(self) -> None:
        self.freed += 1


@pytest.mark.parametrize(
    "error",
    [MemoryError("batch too large"), JobFailed("transcription failed: CUDA out of memory.")],
)
def test_retries_once_after_freeing(error: Exception) -> None:
    calls = Calls(error)
    run_freeing_memory(calls.handler, None, calls.free)
    assert (calls.runs, calls.freed) == (2, 1)


def test_a_second_shortage_is_reported() -> None:
    calls = Calls(MemoryError("first"), MemoryError("second"))
    with pytest.raises(MemoryError, match="second"):
        run_freeing_memory(calls.handler, None, calls.free)
    assert calls.runs == 2


def test_other_failures_are_not_retried() -> None:
    calls = Calls(JobFailed("no speech"))
    with pytest.raises(JobFailed):
        run_freeing_memory(calls.handler, None, calls.free)
    assert (calls.runs, calls.freed) == (1, 0)
