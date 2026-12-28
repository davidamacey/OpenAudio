// @vitest-environment jsdom
import { flushSync } from 'svelte';
import { describe, expect, it } from 'vitest';
import { mountUi } from '#lib/test/mountUi.js';
import EventThreshold from './EventThreshold.svelte';

function control(value: number | null) {
  const props = $state({ value });
  const el = mountUi(EventThreshold as never, props);
  const [measured, one] = [...el.querySelectorAll<HTMLInputElement>('input[type="radio"]')];
  const slider = () => el.querySelector<HTMLInputElement>('input[type="range"]');
  return {
    el,
    props,
    measured,
    one,
    slider,
    pick: (radio: HTMLInputElement) => {
      radio.click();
      flushSync();
    },
    drag: (to: number) => {
      slider()!.value = String(to);
      slider()!.dispatchEvent(new Event('input', { bubbles: true }));
      flushSync();
    },
  };
}

describe('EventThreshold', () => {
  it('shows that each sound has its own when nobody chose one', () => {
    const ui = control(null);
    expect([ui.measured.checked, ui.one.checked]).toEqual([true, false]);
    expect(ui.measured.closest('label')!.textContent).toContain('Measured for each sound');
    expect(ui.slider()).toBeNull();
    expect(ui.props.value).toBeNull();
  });

  it.each([0, 0.3, 0.55])('shows the one that was chosen: %d', (value) => {
    const ui = control(value);
    expect([ui.measured.checked, ui.one.checked]).toEqual([false, true]);
    expect(ui.slider()!.value).toBe(String(value));
    expect(ui.el.textContent).toContain(value.toFixed(2));
  });

  it('takes one number for all, goes back, and still has the number', () => {
    const ui = control(null);
    ui.pick(ui.one);
    expect(ui.props.value).toBe(0.3);
    ui.drag(0.45);
    expect(ui.props.value).toBe(0.45);
    ui.pick(ui.measured);
    expect(ui.props.value).toBeNull();
    expect(ui.slider()).toBeNull();
    ui.pick(ui.one);
    expect(ui.props.value).toBe(0.45);
  });
});
