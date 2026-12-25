// @vitest-environment jsdom
import { flushSync } from 'svelte';
import { afterEach, expect, it, vi } from 'vitest';
import type { Job, RecordingQuality } from '#lib/api/models.js';
import * as api from '#lib/api/recordings.js';
import { jobStore } from '#lib/stores/jobs.svelte.js';
import { mountUi } from '#lib/test/mountUi.js';
import { Workbench } from '#lib/workbench/state.svelte.js';
import SoundQuality from './SoundQuality.svelte';

const RATED: RecordingQuality = {
  current: {
    speech_s: 0,
    scored_at: '2026-12-24T00:00:00Z',
    windows: [],
    aesthetics: {
      pq: 10.25,
      pc: 1.5,
      ce: 6.04,
      cu: 5.5,
      model: 'audiobox-aesthetics',
      revision: 'r1',
      licence: 'CC-BY-4.0',
      licence_use: 'any',
    },
  },
};
const WHY = 'no sound quality: its model is not installed on the engine';

afterEach(() => {
  vi.restoreAllMocks();
});

async function shown(...answers: RecordingQuality[]) {
  const get = vi.spyOn(api, 'getQuality').mockResolvedValue(answers.at(-1)!);
  for (const answer of answers.slice(0, -1)) get.mockResolvedValueOnce(answer);
  const workbench = new Workbench('r1');
  const el = mountUi(SoundQuality, { workbench });
  const settle = async () => {
    flushSync();
    await new Promise((resolve) => setTimeout(resolve));
    flushSync();
  };
  await settle();
  const text = () => el.textContent!.replace(/\s+/g, ' ');
  return { el, text, settle };
}

it('shows the four scores as they are, with their meaning and the model', async () => {
  const { el, text } = await shown(RATED);
  const rows = [...el.querySelectorAll('dl > div')].map((row) => [
    row.querySelector('dt span')!.textContent,
    row.querySelector('dd')!.textContent,
  ]);
  expect(rows).toEqual([
    ['Enjoyment', '6.0'],
    ['Usefulness', '5.5'],
    ['Complexity', '1.5'],
    ['Production quality', '10.3'],
  ]);
  expect([...el.querySelectorAll('dt span + span')].every((m) => m.textContent!.length > 20)).toBe(
    true
  );
  expect(text()).toContain('Model: audiobox-aesthetics. Licence: CC-BY-4.0, any use.');
  // No verdict in colour.
  expect(el.innerHTML).not.toMatch(/success|warn|danger/);
});

it('says why there are none', async () => {
  const { text } = await shown({ sound_quality_reason: WHY });
  expect(text()).toContain(`Not rated: ${WHY}.`);
  expect(text()).not.toContain('Enjoyment');
});

it('keeps the scores there are beside the reason of the newest try', async () => {
  const { text } = await shown({ ...RATED, sound_quality_reason: WHY });
  expect(text()).toContain('Production quality');
  expect(text()).toContain(`The newest rating is not complete: ${WHY}.`);
});

it('asks for the ratings alone, and shows them when the job ends', async () => {
  const job = (status: string) =>
    ({
      id: 'j1',
      kind: 'analyze',
      status,
      recording_id: 'r1',
      params: { steps: ['sound_quality'] },
      created_at: '2026-12-24T00:00:00Z',
    }) as unknown as Job;
  const analyze = vi.spyOn(api, 'analyze').mockResolvedValue(job('running'));
  const { el, text, settle } = await shown({}, {}, RATED);
  expect(text()).toContain('Not rated yet');
  el.querySelector('button')!.click();
  await settle();
  expect(analyze).toHaveBeenCalledExactlyOnceWith('r1', ['sound_quality']);
  expect(el.querySelector('button')!.getAttribute('aria-disabled')).toBe('true');
  jobStore.track(job('succeeded'));
  await settle();
  expect(text()).toContain('audiobox-aesthetics');
});
