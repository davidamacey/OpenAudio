// @vitest-environment jsdom
import { expect, it } from 'vitest';
import type { Job, JobStep } from '#lib/api/models.js';
import { mountUi } from '#lib/test/mountUi.js';
import JobProgress from './JobProgress.svelte';

const step = (kind: JobStep['kind'], more: Partial<JobStep>): JobStep => ({
  id: kind,
  kind,
  status: 'succeeded',
  progress: 1,
  recording_id: null,
  error: null,
  waiting: null,
  ...more,
});

const job = (steps: JobStep[], more: Partial<Job> = {}): Job => ({
  id: 'job',
  kind: 'analyze',
  status: 'running',
  progress: 0.5,
  recording_id: null,
  collection_id: null,
  parent_id: null,
  params: {},
  result: {},
  summary: null,
  error: null,
  waiting: null,
  requested_via: 'ui',
  created_at: '2026-01-01T00:00:00Z',
  started_at: null,
  finished_at: null,
  steps,
  outputs: [],
  ...more,
});

it('says what a step waits for, and why one was skipped', () => {
  const waiting = 'Waiting for the audio engine: the engine cannot be reached';
  const why = 'No events result: its model is not installed on the engine.';
  const ui = mountUi(JobProgress, {
    job: job([
      step('understand', { status: 'queued', waiting }),
      step('events', { status: 'skipped', error: why }),
    ]),
  });
  const [first, second] = ui.querySelectorAll('li');
  expect(first?.textContent).toContain(waiting);
  expect(second?.textContent).toContain('Skipped');
  expect(second?.textContent).toContain(why);
  expect(second?.querySelector('.text-danger-text')).toBeNull();
});

it('says what a job of its own waits for', () => {
  const ui = mountUi(JobProgress, { job: job([], { status: 'queued', waiting: 'Waiting: busy' }) });
  expect(ui.textContent).toContain('Waiting: busy');
});
