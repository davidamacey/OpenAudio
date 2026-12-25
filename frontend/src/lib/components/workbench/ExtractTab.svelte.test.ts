// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { flushSync } from 'svelte';
import { ApiError, http } from '#lib/api/client.js';
import type { Recording, SoundTools } from '#lib/api/models.js';
import { soundToolsStore } from '#lib/stores/soundTools.svelte.js';
import { toast } from '#lib/stores/toast.svelte.js';
import { mountUi } from '#lib/test/mountUi.js';
import { Workbench } from '#lib/workbench/state.svelte.js';
import CleanTab from './CleanTab.svelte';
import ExtractTab from './ExtractTab.svelte';

const READY: SoundTools = {
  enhance: { ready: true },
  separation: { ready: true, find_spans: ['auto', 'off'], find_spans_max_s: 14400 },
};
const WHY = 'the audio engine is not deployed on this install';
const NONE: SoundTools = {
  enhance: { ready: false, reason: `no noise removal: ${WHY}` },
  separation: {
    ready: false,
    reason: `no sound separation: ${WHY}`,
    find_spans: ['auto', 'off'],
    find_spans_reason: `no search for the places of a sound: ${WHY}`,
    find_spans_max_s: 14400,
  },
};

let tools: SoundTools | Error;
let post: ReturnType<typeof vi.spyOn>;
const settle = async () => {
  await vi.waitFor(() => expect(http.get).toHaveBeenCalled());
  await new Promise((resolve) => setTimeout(resolve));
  flushSync();
};

beforeEach(() => {
  vi.spyOn(http, 'get').mockImplementation((async () => {
    if (tools instanceof Error) throw tools;
    return { data: tools };
  }) as never);
  post = vi.spyOn(http, 'post').mockRejectedValue(new ApiError('refused', 409, 'not_ready'));
  vi.spyOn(toast, 'error').mockReturnValue();
});

afterEach(() => {
  vi.restoreAllMocks();
  soundToolsStore.value = null;
});

async function tab(answer: SoundTools | Error, component: typeof ExtractTab = ExtractTab) {
  tools = answer;
  const workbench = new Workbench('r1');
  workbench.recording = { id: 'r1', status: 'ready', duration_s: 60 } as Recording;
  workbench.player.duration = 60;
  const el = mountUi(component, { workbench });
  await settle();
  const button = (name: string) =>
    [...el.querySelectorAll('button')].find(
      (b) => b.textContent?.replace(/\s+/g, ' ').trim() === name
    )!;
  return { el, workbench, button };
}

describe('without the engine', () => {
  it.each([
    [ExtractTab, 'Extract', NONE.separation.reason!],
    [CleanTab, 'Clean', NONE.enhance.reason!],
  ])('the action is off and the reason of the server is there (%#)', async (part, name, reason) => {
    const { el, workbench, button } = await tab(NONE, part);
    workbench.separation.prompt = 'a dog';
    flushSync();
    expect(button(name).getAttribute('aria-disabled')).toBe('true');
    const why = el.querySelector(`#${button(name).getAttribute('aria-describedby')}`)!;
    expect(why.textContent).toContain(reason);
    button(name).click();
    expect(post).not.toHaveBeenCalled();
    // An operator may have fixed it.
    tools = READY;
    button('Check again').click();
    await settle();
    expect(button(name).getAttribute('aria-disabled')).toBe('false');
    expect(el.textContent).not.toContain(reason);
  });

  it('stays usable when nobody can say, and the server decides', async () => {
    const { workbench, button } = await tab(new Error('down'));
    workbench.separation.prompt = 'a dog';
    flushSync();
    button('Extract').click();
    await settle();
    expect(post).toHaveBeenCalledOnce();
  });
});

describe('the form', () => {
  it('names the picked range apart: to work on, or where the sound is', async () => {
    const { workbench, button } = await tab(READY);
    workbench.separation.prompt = 'a dog';
    workbench.player.region = { start: 5, end: 30 };
    flushSync();
    button('Work on 0:05.000 to 0:30.000').click();
    expect(workbench.player.region).toBeNull();
    workbench.player.region = { start: 10, end: 12 };
    flushSync();
    button('Mark 0:10.000 to 0:12.000').click();
    flushSync();
    expect(workbench.player.region).toBeNull();
    button('Extract').click();
    await settle();
    expect(post).toHaveBeenCalledWith(
      '/recordings/r1/separate',
      expect.objectContaining({
        start_s: 5,
        end_s: 30,
        sound_spans: [{ start_s: 10, end_s: 12 }],
        find_spans: 'auto',
      })
    );
  });

  it('says what is wrong instead of sending it', async () => {
    const { el, workbench, button } = await tab(READY);
    Object.assign(workbench.separation, { prompt: 'a dog', seed: 'x' });
    flushSync();
    button('Extract').click();
    flushSync();
    expect(el.querySelector('[role="alert"]')!.textContent).toContain('The seed is');
    expect(post).not.toHaveBeenCalled();
  });

  it('offers to find the sound, or says why it cannot', async () => {
    const label = 'Find the sound for me';
    const why = 'no search for the places of a sound: its model is not installed on the engine';
    const lacks = { ...READY.separation, find_spans_reason: why };
    const without = await tab({ ...READY, separation: lacks });
    const where = (el: HTMLElement) => el.querySelector('section[aria-labelledby$="-where"]')!;
    expect(where(without.el).textContent).toContain(why);
    expect(without.button('Always')).toBeUndefined();
    const served: SoundTools = {
      ...READY,
      separation: { ...READY.separation, find_spans: ['auto', 'on', 'off'] },
    };
    const { el, workbench, button } = await tab(served);
    expect(where(el).textContent).toContain(label);
    expect(el.textContent).not.toContain(why);
    workbench.separation.prompt = 'a dog';
    button('Always').click();
    flushSync();
    button('Extract').click();
    await settle();
    expect(post.mock.calls[0][1]).toMatchObject({ find_spans: 'on' });
  });
});
