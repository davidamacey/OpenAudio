// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { flushSync, mount, unmount } from 'svelte';
import { ApiError, http } from '#lib/api/client.js';
import type { EventPreview, EventScores } from '#lib/api/models.js';
import { mountUi } from '#lib/test/mountUi.js';
import { toast } from '#lib/stores/toast.svelte.js';
import { Player } from '#lib/workbench/player.svelte.js';
import EventSensitivity from './EventSensitivity.svelte';

const SCORES: EventScores = {
  scores_id: 'a'.repeat(64),
  unavailable: null,
  threshold: 0.4,
  lowest_threshold: 0,
  top_k: null,
  approximate: false,
  incomplete: null,
};
const event = (label: string, start_s: number, end_s: number) => ({
  label,
  start_s,
  end_s,
  confidence: 0.5,
});
const DOGS = [event('Dog', 0, 3), event('Car', 2, 4)];

interface Asked {
  threshold: number;
  signal: AbortSignal;
  answer: (events?: EventPreview['events']) => Promise<void>;
  fail: (err: Error) => Promise<void>;
}

/** The HTTP client with a server that answers a preview when the test says so. */
let asked: Asked[];
let info: EventScores | Error;
const settle = async () => {
  await vi.advanceTimersByTimeAsync(0);
  flushSync();
};

beforeEach(() => {
  vi.useFakeTimers();
  // jsdom has no modal dialogs.
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  asked = [];
  info = SCORES;
  vi.spyOn(http, 'get').mockImplementation((async (url: string, config: never) => {
    if (url === '/recordings/r1/event-scores') {
      if (info instanceof Error) throw info;
      return { data: info };
    }
    expect(url).toBe('/recordings/r1/event-scores/events');
    const { params, signal } = config as { params: { threshold: number }; signal: AbortSignal };
    return new Promise((resolve, reject) => {
      asked.push({
        ...params,
        signal,
        answer: (events = DOGS) => {
          resolve({ data: { scores_id: SCORES.scores_id, threshold: params.threshold, events } });
          return settle();
        },
        fail: (err) => {
          reject(err);
          return settle();
        },
      });
    });
  }) as never);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

async function control(over: Partial<EventScores> | Error = {}) {
  info = over instanceof Error ? over : { ...SCORES, ...over };
  const player = new Player();
  player.duration = 10;
  player.view = { start: 0, end: 10 };
  const onresults = vi.fn();
  const props = $state({ recordingId: 'r1', player, revision: 0, onresults });
  const el = mountUi(EventSensitivity, props);
  await settle();
  const slider = () => el.querySelector<HTMLInputElement>('input[type="range"]')!;
  return {
    el,
    onresults,
    player,
    slider,
    drag: (value: number) => {
      slider().value = String(value);
      slider().dispatchEvent(new Event('input', { bubbles: true }));
      flushSync();
    },
    rest: async (ms = 200) => {
      await vi.advanceTimersByTimeAsync(ms);
      flushSync();
    },
    refresh: async () => {
      props.revision += 1;
      flushSync();
      await settle();
    },
    /** "Keep this", and again in the question it asks. */
    keep: async () => {
      [...el.querySelectorAll('button')]
        .find((b) => b.textContent?.trim() === 'Keep this')!
        .click();
      flushSync();
      el.querySelector<HTMLButtonElement>('dialog .btn-danger')!.click();
      await settle();
    },
    button: (name: string) =>
      [...el.querySelectorAll('button')].find((b) => b.textContent?.trim() === name),
    marks: () =>
      [...el.querySelectorAll('[data-testid="event-preview"] button')].map((b) =>
        b.textContent?.trim()
      ),
  };
}

describe('EventSensitivity', () => {
  it('starts at the threshold of the events there are, and asks for nothing', async () => {
    const ui = await control();
    expect(ui.slider().value).toBe('60');
    expect(ui.slider().getAttribute('aria-valuetext')).toBe('threshold 0.40');
    await ui.rest(1000);
    expect(asked).toHaveLength(0);
    expect(ui.button('Keep this')).toBeUndefined();
  });

  it('names no number for events that have the threshold of their sound', async () => {
    const ui = await control({ threshold: null });
    const said = () => ui.el.textContent!.replace(/\s+/g, ' ');
    expect(ui.slider().getAttribute('aria-valuetext')).toBe('each sound at its own threshold');
    expect(said()).toContain('each sound at its own threshold');
    expect(said()).not.toMatch(/threshold 0\./);
    ui.drag(65);
    expect(ui.slider().getAttribute('aria-valuetext')).toBe('threshold 0.35');
    await ui.rest();
    await asked[0].answer();
    expect(said()).toContain('one threshold for all sounds, in place of the one each had');
    ui.button('Cancel')!.click();
    flushSync();
    expect(ui.slider().getAttribute('aria-valuetext')).toBe('each sound at its own threshold');
  });

  it('asks once for a drag, when it rests, and shows what it finds', async () => {
    const ui = await control();
    for (const value of [62, 66, 70]) {
      ui.drag(value);
      await ui.rest(199);
    }
    expect(asked).toHaveLength(0);
    await ui.rest(1);
    expect(asked.map((a) => a.threshold)).toEqual([0.3]);
    expect(ui.el.textContent).toContain('Looking');
    expect(ui.button('Keep this')!.disabled).toBe(true);
    await asked[0].answer();
    expect(ui.marks()).toEqual(['Dog', 'Car']);
    expect(ui.el.textContent).toMatch(/2\s+events, approximate/);
    expect(ui.el.textContent).toContain('by the rule the audio engine states');
    expect(ui.button('Keep this')!.disabled).toBe(false);
  });

  it('gives events that overlap a row each', async () => {
    const ui = await control();
    ui.drag(70);
    await ui.rest();
    await asked[0].answer();
    const tops = [...ui.el.querySelectorAll<HTMLElement>('[data-testid="event-preview"] button')];
    expect(tops.map((b) => b.style.top)).toEqual(['0.0625rem', '1.5625rem']);
    tops[1].click();
    expect(ui.player.time).toBe(2);
  });

  it('drops the request that a new value overtakes', async () => {
    const ui = await control();
    ui.drag(70);
    await ui.rest();
    ui.drag(80);
    expect(asked[0].signal.aborted).toBe(true);
    await ui.rest();
    expect(asked[1].signal.aborted).toBe(false);
    await asked[1].answer([event('Cat', 1, 2)]);
    await asked[0].answer();
    expect(ui.marks()).toEqual(['Cat']);
  });

  it('goes back to the events there are, by the slider and by Cancel', async () => {
    const ui = await control();
    ui.drag(70);
    await ui.rest();
    ui.drag(60);
    expect(asked[0].signal.aborted).toBe(true);
    await ui.rest();
    expect(asked).toHaveLength(1);
    ui.drag(70);
    await ui.rest();
    await asked[1].answer();
    ui.button('Cancel')!.click();
    flushSync();
    expect(ui.marks()).toEqual([]);
    expect(ui.slider().value).toBe('60');
  });

  it('says why a value cannot be shown', async () => {
    const ui = await control();
    ui.drag(95);
    await ui.rest();
    await asked[0].fail(new ApiError('more than 5000 sound events', 400, 'too_many_events'));
    expect(ui.el.querySelector('[role="alert"]')!.textContent).toBe('more than 5000 sound events');
    expect(ui.button('Keep this')!.disabled).toBe(true);
    ui.drag(70);
    expect(ui.el.querySelector('[role="alert"]')).toBeNull();
  });

  it('keeps the events that are shown, by the scores they came from', async () => {
    const post = vi.spyOn(http, 'post').mockResolvedValue({ data: { count: 2 } });
    const ui = await control();
    ui.drag(70);
    await ui.rest();
    await asked[0].answer();
    await ui.keep();
    expect(post.mock.calls).toEqual([
      ['/recordings/r1/event-scores/keep', { threshold: 0.3, scores_id: SCORES.scores_id }],
    ]);
    expect(ui.onresults).toHaveBeenCalledOnce();
    expect(ui.marks()).toEqual([]);
    info = { ...SCORES, threshold: 0.3 };
    await ui.refresh();
    expect(ui.slider().value).toBe('70');
  });

  it('says what is lost before it keeps anything', async () => {
    const post = vi.spyOn(http, 'post').mockResolvedValue({ data: { count: 2 } });
    const ui = await control();
    ui.drag(70);
    await ui.rest();
    await asked[0].answer();
    ui.button('Keep this')!.click();
    flushSync();
    const said = ui.el.querySelector('dialog')!.textContent;
    expect(said).toContain('They are approximate');
    expect(said).toContain('only a new analysis brings those back');
    expect(said).toContain('Events you deleted come back');
    const cancel = [...ui.el.querySelectorAll('dialog button')].find(
      (b) => b.textContent === 'Cancel'
    ) as HTMLButtonElement;
    cancel.click();
    await settle();
    expect(ui.el.querySelector('dialog')).toBeNull();
    expect(post).not.toHaveBeenCalled();
    expect(ui.marks()).toEqual(['Dog', 'Car']);
  });

  it.each([{}, { scores_id: null, unavailable: 'The analysis has no scores.' }])(
    'says beside the slider that the events there are were kept: %o',
    async (over) => {
      const said = 'Only a new analysis brings back the ones the audio engine found.';
      const text = (el: HTMLElement) => el.textContent!.replace(/\s+/g, ' ');
      expect(text((await control({ ...over, approximate: true })).el)).toContain(said);
      expect(text((await control(over)).el)).not.toContain(said);
    }
  );

  it('is one tab stop after the slider however many events there are, and arrows move in it', async () => {
    const ui = await control();
    ui.drag(70);
    await ui.rest();
    const many = Array.from({ length: 300 }, (_, i) => event(`Dog ${i}`, i / 40, i / 40 + 0.02));
    await asked[0].answer([...many, event('Late', 20, 21)]);
    const all = [...ui.el.querySelectorAll<HTMLElement>('input, button')];
    const stops = all.filter((el) => el.tabIndex === 0);
    expect(stops[0]).toBe(ui.slider());
    const inside = [...ui.el.querySelectorAll<HTMLElement>('[role="toolbar"] button')];
    expect(inside).toHaveLength(300);
    const tab = () => inside.filter((el) => el.tabIndex === 0).map((el) => el.textContent!.trim());
    expect(tab()).toEqual(['Dog 0']);
    inside[0].focus();
    const press = (key: string) => {
      const e = new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true });
      document.activeElement!.dispatchEvent(e);
      flushSync();
      return [document.activeElement!.textContent!.trim(), e.defaultPrevented];
    };
    expect(press('ArrowRight')).toEqual(['Dog 1', true]);
    expect(tab()).toEqual(['Dog 1']);
    expect(press('End')).toEqual(['Dog 299', true]);
    expect(press('ArrowRight')).toEqual(['Dog 299', true]);
    expect(press('ArrowLeft')).toEqual(['Dog 298', true]);
    expect(press('Home')).toEqual(['Dog 0', true]);
    expect(press('l')).toEqual(['Dog 0', false]);
    // The view moved away from the event the keyboard was at.
    ui.player.view = { start: 5, end: 10 };
    flushSync();
    const now = [...ui.el.querySelectorAll<HTMLElement>('[role="toolbar"] button')];
    expect(now.filter((el) => el.tabIndex === 0)).toEqual([now[0]]);
  });

  it('starts again when a new analysis replaced the scores', async () => {
    const said = vi.spyOn(toast, 'error').mockReturnValue();
    vi.spyOn(http, 'post').mockRejectedValue(new ApiError('replaced', 409, 'scores_replaced'));
    const ui = await control();
    ui.drag(70);
    await ui.rest();
    await asked[0].answer();
    await ui.keep();
    expect(said).toHaveBeenCalledWith('replaced');
    expect(ui.onresults).toHaveBeenCalledOnce();
    expect(ui.marks()).toEqual([]);
  });

  it('keeps a preview while other results of the recording arrive, not over new scores', async () => {
    const ui = await control();
    ui.drag(70);
    await ui.rest();
    await asked[0].answer();
    await ui.refresh();
    expect(ui.marks()).toEqual(['Dog', 'Car']);
    info = { ...SCORES, scores_id: 'b'.repeat(64) };
    await ui.refresh();
    expect(ui.marks()).toEqual([]);
  });

  it.each([
    'The analysis has no scores.',
    'The sensitivity cannot be changed: the sound events of this model cannot be recomputed from its scores; for another threshold, analyse the recording again.',
  ])('is disabled with the reason the server gives: %s', async (unavailable) => {
    const ui = await control({ scores_id: null, unavailable });
    expect(ui.slider().disabled).toBe(true);
    const why = ui.slider().getAttribute('aria-describedby')!;
    expect(ui.el.querySelector(`#${why}`)!.textContent).toBe(unavailable);
  });

  it('is disabled with the error when the scores cannot be read', async () => {
    const ui = await control(new ApiError('the database is busy', 503));
    expect(ui.slider().disabled).toBe(true);
    expect(ui.el.textContent).toContain('the database is busy');
  });

  it('is not there when the engine never looked for events', async () => {
    const ui = await control({ scores_id: null });
    expect(ui.el.textContent!.trim()).toBe('');
  });

  it('ends where the highest scores stop being enough, and says so', async () => {
    const ui = await control({ top_k: 20, lowest_threshold: 0.2501 });
    // The next hundredth above 0.2501 is 0.26.
    expect(ui.slider().max).toBe('74');
    expect(ui.el.textContent).toContain('only the 20 highest scores');
    const all = await control();
    expect(all.slider().max).toBe('99');
    expect(all.el.textContent).not.toContain('highest scores');
  });

  it('says that a part of the recording is missing', async () => {
    const ui = await control({ incomplete: 'it did not finish in time' });
    expect(ui.el.textContent).toContain('was not analysed: it did not finish in time.');
  });

  it('asks for nothing after it is gone', async () => {
    const target = document.createElement('div');
    const props = { recordingId: 'r1', player: new Player(), revision: 0, onresults: vi.fn() };
    const instance = mount(EventSensitivity, { target, props });
    flushSync();
    await settle();
    const slider = target.querySelector('input')!;
    slider.value = '70';
    slider.dispatchEvent(new Event('input', { bubbles: true }));
    void unmount(instance);
    await vi.advanceTimersByTimeAsync(1000);
    expect(asked).toHaveLength(0);
  });
});
