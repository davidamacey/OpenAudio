import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '#lib/api/client.js';
import type { Job, JobStatus, JobStep } from '#lib/api/models.js';
import { JobStore, MAX_DELAY_MS, MIN_DELAY_MS } from './jobs.svelte';

const job = (status: JobStatus, progress = 0): Job => ({
  id: 'j1',
  kind: 'enhance',
  status,
  progress,
  recording_id: 'r1',
  collection_id: null,
  summary: null,
  error: null,
  params: {},
  created_at: '2026-12-20T00:00:00Z',
  started_at: null,
  finished_at: null,
  outputs: [],
  steps: [],
  result: {},
  requested_via: 'ui',
});

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe('JobStore', () => {
  it('tells step listeners once when a step of a running job ends', async () => {
    const step = (id: string, status: JobStatus): JobStep => ({
      id,
      kind: id === 's1' ? 'diarization' : 'transcription',
      status,
      progress: status === 'succeeded' ? 1 : 0,
      recording_id: 'r1',
      error: null,
    });
    const withSteps = (status: JobStatus, s1: JobStatus, s2: JobStatus): Job => ({
      ...job(status, 0.5),
      kind: 'analyze',
      steps: [step('s1', s1), step('s2', s2)],
    });
    const read = vi
      .fn()
      .mockResolvedValueOnce(withSteps('running', 'succeeded', 'running'))
      .mockResolvedValueOnce(withSteps('running', 'succeeded', 'running'))
      .mockResolvedValue(withSteps('succeeded', 'succeeded', 'succeeded'));
    const store = new JobStore(read);
    const stepEnded = vi.fn();
    store.onStepFinished(stepEnded);
    store.track(withSteps('running', 'running', 'queued'));

    await vi.advanceTimersByTimeAsync(MIN_DELAY_MS);
    expect(stepEnded).toHaveBeenCalledOnce();
    expect(stepEnded.mock.calls[0][1].id).toBe('s1');
    await vi.advanceTimersByTimeAsync(MAX_DELAY_MS * 3);
    expect(stepEnded.mock.calls.map((c) => c[1].id)).toEqual(['s1', 's2']);
  });

  it('polls until the job ends, tells listeners once, then stops', async () => {
    const read = vi
      .fn()
      .mockResolvedValueOnce(job('running', 0.5))
      .mockResolvedValue(job('succeeded', 1));
    const store = new JobStore(read);
    const ended = vi.fn();
    store.onFinished(ended);
    store.track(job('queued'));

    await vi.advanceTimersByTimeAsync(MIN_DELAY_MS);
    expect(store.get('j1')?.progress).toBe(0.5);
    await vi.advanceTimersByTimeAsync(MIN_DELAY_MS);
    expect(ended).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(read).toHaveBeenCalledTimes(2);
  });

  it('waits longer while nothing moves, up to the cap', async () => {
    const read = vi.fn().mockResolvedValue(job('running', 0.1));
    const store = new JobStore(read);
    store.track(job('running', 0.1));
    await vi.advanceTimersByTimeAsync(60_000);
    const calls = read.mock.calls.length;
    // A fixed 1 s poll would have read 60 times.
    expect(calls).toBeGreaterThanOrEqual(60_000 / MAX_DELAY_MS);
    expect(calls).toBeLessThan(20);
    store.stop();
  });

  it('forgets a job the server no longer has', async () => {
    const store = new JobStore(vi.fn().mockRejectedValue(new ApiError('gone', 404)));
    store.track(job('running'));
    await vi.advanceTimersByTimeAsync(MIN_DELAY_MS);
    expect(store.get('j1')).toBeUndefined();
  });
});
