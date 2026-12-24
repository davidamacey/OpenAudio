// @vitest-environment jsdom
import { flushSync } from 'svelte';
import { afterEach, expect, it, vi } from 'vitest';
import type { Speaker } from '#lib/api/models.js';
import * as api from '#lib/api/speakers.js';
import { toast } from '#lib/stores/toast.svelte.js';
import { speaker } from '#lib/test/fixtures.js';
import { mountUi } from '#lib/test/mountUi.js';
import SpeakersTab from './SpeakersTab.svelte';

afterEach(() => {
  vi.restoreAllMocks();
});

function shown(speakers: Speaker[]) {
  vi.spyOn(api, 'listIdentities').mockResolvedValue({ items: [], next_cursor: null } as never);
  const refreshSpeakers = vi.fn().mockResolvedValue(undefined);
  const workbench = { speakers, refreshSpeakers, editor: { items: [] } };
  const page = mountUi(SpeakersTab, { workbench, onanalyze: () => {}, onclips: () => {} });
  const rows = [...page.querySelectorAll('[data-testid="speaker"]')];
  return { rows, refreshSpeakers };
}

const kept = speaker('s1', { display_name: 'Alice', segment_count: 0, speech_s: 0 });
const button = (row: Element, name: string) =>
  row.querySelector<HTMLButtonElement>(`button[aria-label="${name}"]`);

it('says of a named speaker who was not found again what is kept, and removes when asked', async () => {
  const remove = vi.spyOn(api, 'deleteSpeaker').mockResolvedValue();
  const { rows, refreshSpeakers } = shown([kept, speaker('s2')]);
  const [first, second] = rows as [Element, Element];
  expect(first.textContent).toContain('did not find this speaker');
  expect(second.textContent).toContain('1 turn');
  expect(second.querySelector('[data-testid="not-heard"]')).toBeNull();
  expect(button(second, 'Remove Speaker 1')).toBeNull();
  button(first, 'Remove Alice')!.click();
  await vi.waitFor(() => expect(refreshSpeakers).toHaveBeenCalled());
  expect(remove).toHaveBeenCalledExactlyOnceWith('s1');
});

it('keeps the speaker, with the reason, when the server refuses', async () => {
  const error = vi.spyOn(toast, 'error').mockImplementation(() => {});
  vi.spyOn(api, 'deleteSpeaker').mockRejectedValue(new Error('still has marks'));
  const { rows, refreshSpeakers } = shown([kept]);
  button(rows[0]!, 'Remove Alice')!.click();
  await vi.waitFor(() => expect(error).toHaveBeenCalled());
  flushSync();
  expect(refreshSpeakers).not.toHaveBeenCalled();
});
