/** The labelling keys, in one table so the overlay and the handler cannot disagree. */
import type { LabelClass } from '#lib/api/models.js';
import { typingTarget } from '#lib/keys.js';

export type Action =
  | { type: 'playPause' }
  | { type: 'seek'; delta: number }
  | { type: 'step'; dir: 1 | -1 }
  | { type: 'add' }
  | { type: 'bound'; side: 'start' | 'end' }
  | { type: 'split' }
  | { type: 'merge' }
  | { type: 'delete' }
  | { type: 'undo' }
  | { type: 'clear' }
  | { type: 'help' }
  | { type: 'class'; id: string };

export const SHORTCUTS: { keys: string[]; text: string }[] = [
  { keys: ['space'], text: 'Play or pause' },
  { keys: ['arrowleft', 'arrowright'], text: 'Move the playhead by 1 s (with Shift, 0.1 s)' },
  { keys: ['arrowup', 'arrowdown'], text: 'Select the previous or next label' },
  { keys: ['l'], text: 'Add a label for the selected range' },
  { keys: ['['], text: 'Start of the label or range at the playhead' },
  { keys: [']'], text: 'End of the label or range at the playhead' },
  { keys: ['s'], text: 'Split the label at the playhead' },
  { keys: ['m'], text: 'Merge the ticked labels' },
  { keys: ['delete'], text: 'Delete the label' },
  { keys: ['ctrl+z'], text: 'Undo' },
  { keys: ['escape'], text: 'Clear the selection' },
  { keys: ['?'], text: 'Show this list' },
];

/** Keys a label class cannot take. */
export const RESERVED_KEYS = [' ', 'l', 's', 'm', '[', ']', '?'];

/** Why a label class cannot take this key, or nothing. */
export function hotkeyProblem(
  hotkey: string | null | undefined,
  classes: LabelClass[],
  ownId?: string
): string | undefined {
  if (!hotkey) return undefined;
  const key = hotkey.toLowerCase();
  if (!/^[0-9a-z]$/.test(key)) return 'A class key is one letter or digit.';
  if (RESERVED_KEYS.includes(key)) return `The key ${key} already does something else.`;
  const other = classes.find((c) => c.id !== ownId && c.hotkey?.toLowerCase() === key);
  return other ? `The key ${key} belongs to ${other.name}.` : undefined;
}

const SIMPLE: Record<string, Action> = {
  ' ': { type: 'playPause' },
  ArrowUp: { type: 'step', dir: -1 },
  ArrowDown: { type: 'step', dir: 1 },
  l: { type: 'add' },
  '[': { type: 'bound', side: 'start' },
  ']': { type: 'bound', side: 'end' },
  s: { type: 'split' },
  m: { type: 'merge' },
  Delete: { type: 'delete' },
  Backspace: { type: 'delete' },
  Escape: { type: 'clear' },
  '?': { type: 'help' },
};

export function shortcutFor(
  e: Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'metaKey' | 'shiftKey' | 'altKey'>,
  classes: LabelClass[]
): Action | null {
  if (e.altKey) return null;
  if (e.ctrlKey || e.metaKey) {
    return e.key.toLowerCase() === 'z' && !e.shiftKey ? { type: 'undo' } : null;
  }
  if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
    const size = e.shiftKey ? 0.1 : 1;
    return { type: 'seek', delta: e.key === 'ArrowLeft' ? -size : size };
  }
  const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  if (SIMPLE[key]) return SIMPLE[key];
  const labelClass = classes.find((c) => c.hotkey?.toLowerCase() === key);
  return labelClass ? { type: 'class', id: labelClass.id } : null;
}

/** True when the focused control needs the key for itself. */
export function ignoresShortcut(target: EventTarget | null, key: string): boolean {
  if (typingTarget(target)) return true;
  if (!(target instanceof Element)) return false;
  if ((key === ' ' || key === 'Enter') && target.closest('button, a, summary, audio')) return true;
  return (
    (key.startsWith('Arrow') || key === 'Home' || key === 'End') &&
    !!target.closest(
      '[role="tablist"], [role="radiogroup"], [role="slider"], [role="toolbar"], audio'
    )
  );
}
