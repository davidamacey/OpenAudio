// @vitest-environment jsdom
import { flushSync } from 'svelte';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { http } from '#lib/api/client.js';
import type { Settings } from '#lib/api/models.js';
import { mountUi } from '#lib/test/mountUi.js';
import Page from './+page.svelte';

let saved: Settings;
const settle = async () => {
  await new Promise((done) => setTimeout(done));
  flushSync();
};

beforeEach(() => {
  vi.spyOn(http, 'get').mockImplementation((async (url: string) => {
    if (url === '/settings') return { data: saved };
    throw new Error('not part of this test');
  }) as never);
  vi.spyOn(http, 'put').mockImplementation((async (_url: string, body: Settings) => {
    saved = body;
    return { data: body };
  }) as never);
});
afterEach(() => vi.restoreAllMocks());

const option = (el: HTMLElement, text: string) =>
  [...el.querySelectorAll('label')]
    .find((l) => l.textContent!.includes(text))!
    .querySelector<HTMLInputElement>('input[type="radio"]')!;

it('saves a sound event threshold only when one was chosen, and none after going back', async () => {
  saved = { auto_analyze: true, steps: ['events'], options: { vad_threshold: 0.5 } };
  const el = mountUi(Page as never);
  await settle();
  const save = async () => {
    el.querySelector<HTMLButtonElement>('button[type="submit"]')!.click();
    await settle();
    return saved.options!.event_threshold;
  };
  expect(option(el, 'Measured for each sound').checked).toBe(true);
  expect(await save()).toBeNull();
  option(el, 'One for all sounds').click();
  flushSync();
  expect(await save()).toBe(0.3);
  expect(option(el, 'One for all sounds').checked).toBe(true);
  option(el, 'Measured for each sound').click();
  flushSync();
  expect(await save()).toBeNull();
});
