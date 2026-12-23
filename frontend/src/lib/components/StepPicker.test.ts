// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { flushSync } from 'svelte';
import * as api from '#lib/api/ask.js';
import type { AnalysisStep, AskEngineInfo } from '#lib/api/models.js';
import { listenStore } from '#lib/stores/listen.svelte.js';
import { mountUi } from '#lib/test/mountUi.js';
import StepPicker from './StepPicker.svelte';

const tick = () => new Promise((r) => setTimeout(r));
const REASON = 'Voxtral needs 10.5 GB of GPU memory; the GPU worker has a 10.0 GB budget';

async function picker(listen: Partial<AskEngineInfo>, value: AnalysisStep[] = []) {
  vi.spyOn(api, 'listEngines').mockResolvedValue([{ engine: 'listen', ready: true, ...listen }]);
  const el = mountUi(StepPicker, { value });
  await tick();
  flushSync();
  const box = (step: AnalysisStep) => el.querySelector<HTMLInputElement>(`[value="${step}"]`)!;
  return { el, box };
}

afterEach(() => {
  vi.restoreAllMocks();
  listenStore.off = '';
});

describe('StepPicker', () => {
  it('does not offer captions while the listen engine is off, and says why', async () => {
    const { el, box } = await picker({ ready: false, reason: REASON });
    expect(box('caption').disabled).toBe(true);
    expect(box('vad').disabled).toBe(false);
    expect(el.textContent).toContain(REASON);
  });

  it('lets a saved caption step be unticked', async () => {
    const { box } = await picker({ ready: false, reason: REASON }, ['caption']);
    expect(box('caption').disabled).toBe(false);
  });

  it('offers captions when the listen engine is ready', async () => {
    const { box } = await picker({ ready: true });
    expect(box('caption').disabled).toBe(false);
  });
});
