// @vitest-environment jsdom
import { describe, expect, it } from 'vitest';
import { hotkeyProblem, ignoresShortcut, shortcutFor } from './shortcuts';

const press = (key: string, mods: Partial<KeyboardEvent> = {}) =>
  shortcutFor({ key, ctrlKey: false, metaKey: false, shiftKey: false, altKey: false, ...mods }, [
    { id: 'c1', name: 'Cough', description: null, color_index: 0, hotkey: 'c' },
  ]);

describe('shortcutFor', () => {
  it('maps the labelling keys, with or without Caps Lock', () => {
    expect(press('L')).toEqual({ type: 'add' });
    expect(press(']')).toEqual({ type: 'bound', side: 'end' });
    expect(press('ArrowLeft', { shiftKey: true })).toEqual({ type: 'seek', delta: -0.1 });
    expect(press('z', { ctrlKey: true })).toEqual({ type: 'undo' });
    expect(press('c')).toEqual({ type: 'class', id: 'c1' });
  });

  it('leaves browser shortcuts alone', () => {
    expect(press('l', { ctrlKey: true })).toBeNull();
    expect(press('s', { metaKey: true })).toBeNull();
    expect(press('q')).toBeNull();
  });
});

describe('ignoresShortcut', () => {
  it('yields to fields, and to buttons and tabs for their own keys', () => {
    document.body.innerHTML =
      '<input id="i"/><button id="b">x</button><div role="tablist"><span id="t"></span></div>' +
      '<div role="toolbar"><button id="p">x</button></div>';
    const el = (id: string) => document.getElementById(id);
    expect(ignoresShortcut(el('i'), 'l')).toBe(true);
    expect(ignoresShortcut(el('b'), ' ')).toBe(true);
    expect(ignoresShortcut(el('b'), 'l')).toBe(false);
    expect(ignoresShortcut(el('t'), 'ArrowRight')).toBe(true);
    expect(ignoresShortcut(el('p'), 'ArrowRight')).toBe(true);
    expect(ignoresShortcut(el('b'), 'ArrowRight')).toBe(false);
    expect(ignoresShortcut(document.body, ' ')).toBe(false);
  });
});

describe('hotkeyProblem', () => {
  const classes = [{ id: 'c1', name: 'Cough', description: null, color_index: 0, hotkey: 'c' }];

  it('refuses reserved and taken keys, and allows keeping your own', () => {
    expect(hotkeyProblem('L', classes)).toContain('something else');
    expect(hotkeyProblem('C', classes)).toContain('Cough');
    expect(hotkeyProblem('c', classes, 'c1')).toBeUndefined();
    expect(hotkeyProblem(null, classes)).toBeUndefined();
  });
});
