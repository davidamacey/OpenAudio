"""How a caller leaves a job of the audio engine without stopping it."""

from __future__ import annotations


class KeepsRunning(Exception):
    """Raised inside `EngineClient.run_job` by a caller that is not the one to end the job: the engine goes
    on, and the same `job_id` finds it again. Anything else raised there cancels the job."""
