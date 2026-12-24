// @vitest-environment jsdom
import { flushSync } from 'svelte';
import { afterEach, expect, it, vi } from 'vitest';
import * as speakers from '#lib/api/speakers.js';
import { jobStore } from '#lib/stores/jobs.svelte.js';
import { toast } from '#lib/stores/toast.svelte.js';
import { mountUi } from '#lib/test/mountUi.js';
import OldVoiceprints from './OldVoiceprints.svelte';

afterEach(() => {
  vi.restoreAllMocks();
});

async function shown(count: number) {
  vi.spyOn(speakers, 'outdatedVoiceprints').mockResolvedValue(count);
  const analyze = vi.spyOn(speakers, 'analyzeVoiceprintsAgain');
  const page = mountUi(OldVoiceprints);
  await vi.waitFor(() => expect(speakers.outdatedVoiceprints).toHaveBeenCalled());
  await Promise.resolve();
  flushSync();
  return { page, analyze };
}

it('says how many recordings and analyzes them only when asked', async () => {
  const job = { id: 'j1', kind: 'batch', status: 'queued' } as never;
  const track = vi.spyOn(jobStore, 'track').mockImplementation(() => {});
  const { page, analyze } = await shown(12);
  expect(page.textContent).toContain('12 recordings to analyze again');
  expect(analyze).not.toHaveBeenCalled();
  analyze.mockResolvedValue(job);
  page.querySelector('button')!.click();
  await vi.waitFor(() => expect(track).toHaveBeenCalledWith(job));
  flushSync();
  expect(page.querySelector('button')).toBeNull();
});

it('is not there when every voiceprint is current', async () => {
  const { page } = await shown(0);
  expect(page.textContent?.trim()).toBe('');
});

it('stays, with the reason, when the job cannot start', async () => {
  const error = vi.spyOn(toast, 'error').mockImplementation(() => {});
  const { page, analyze } = await shown(1);
  analyze.mockRejectedValue(new Error('no engine'));
  page.querySelector('button')!.click();
  await vi.waitFor(() => expect(error).toHaveBeenCalled());
  expect(page.textContent).toContain('1 recording to analyze again');
});
