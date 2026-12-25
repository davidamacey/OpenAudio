/** Pulling one sound out: the form, the request it makes, and how a result was made, in words. */
import type {
  FindSpans,
  MadeBy,
  Preset,
  Recording,
  Separation,
  SeparationTool,
} from '../api/models';
import { formatTimestamp } from '../format';
import { licenceInWords } from '../licence';
import { toMs, type Region } from './region';
import { overlaps, readRange } from './spans';

export interface SeparationForm {
  prompt: string;
  /** Work on a part only; `from` and `to` as typed. */
  part: boolean;
  from: string;
  to: string;
  spans: Region[];
  preset: Preset;
  findSpans: FindSpans;
  keepRest: boolean;
  /** Digits; empty: a new one each time. Above 2^53 only text keeps all of them. */
  seed: string;
}

export const emptyForm = (): SeparationForm => ({
  prompt: '',
  part: false,
  from: '',
  to: '',
  spans: [],
  preset: 'balanced',
  findSpans: 'auto',
  keepRest: true,
  seed: '',
});

export const PRESETS: { value: Preset; label: string; hint: string }[] = [
  { value: 'fast', label: 'Fast', hint: 'The least work, for a first try.' },
  { value: 'balanced', label: 'Balanced', hint: 'A good start for most sounds.' },
  { value: 'best', label: 'Best', hint: 'The most work, for a sound that is hard to pull apart.' },
];

const FIND_LABEL: Record<FindSpans, string> = {
  auto: 'When no place is marked',
  on: 'Always',
  off: 'Never',
};

/**
 * Whether the engine should find the sound itself. Nothing to choose while it has no model for
 * that, which it says by not serving `on` (`GET /sound-tools`): then it never looks.
 */
export const findChoices = (served: FindSpans[] | undefined) =>
  served?.includes('on') ? served.map((value) => ({ value, label: FIND_LABEL[value] })) : [];

/** The part to work on, null for all of it, or what is wrong with it. */
export const partOf = (form: SeparationForm, duration: number): Region | null | string =>
  form.part ? readRange(form.from, form.to, duration) : null;

const MAX_SEED = 2n ** 64n - 1n;

/** Whether an engine that finds sounds itself (it serves `on`) would look for this one. */
const looks = (form: SeparationForm, tool: SeparationTool) =>
  tool.find_spans.includes('on') &&
  (form.findSpans === 'on' || (form.findSpans === 'auto' && !form.spans.length));

/** Why the form cannot be sent, or ''. `tool`: what the engine serves, where that is known. */
export function problemOf(form: SeparationForm, duration: number, tool?: SeparationTool): string {
  if (!form.prompt.trim()) return 'Say which sound to pull out.';
  const part = partOf(form, duration);
  if (typeof part === 'string') return `The part to work on: ${part}`;
  if (part && form.spans.length && !form.spans.some((span) => overlaps(span, part))) {
    return 'None of the marked places is in the part to work on.';
  }
  const worked = part ? part.end - part.start : duration;
  if (tool && looks(form, tool) && worked > tool.find_spans_max_s) {
    const hours = tool.find_spans_max_s / 3600;
    return `The engine looks for a sound in at most ${hours} hours at once. Work on a shorter part, or mark the places yourself.`;
  }
  const seed = form.seed.trim();
  if (seed && (!/^\d{1,20}$/.test(seed) || BigInt(seed) > MAX_SEED)) {
    return `The seed is a whole number from 0 to ${MAX_SEED}.`;
  }
  return '';
}

/** The request of a form without a problem. */
export function requestOf(form: SeparationForm, duration: number, served: FindSpans[]): Separation {
  const part = partOf(form, duration);
  const range = part && typeof part !== 'string' ? part : null;
  return {
    prompt: form.prompt.trim(),
    ...(range && { start_s: toMs(range.start), end_s: toMs(range.end) }),
    sound_spans: form.spans.map((s) => ({ start_s: toMs(s.start), end_s: toMs(s.end) })),
    // A form filled from an old result may ask for what this engine does not serve.
    find_spans: served.includes(form.findSpans) ? form.findSpans : 'auto',
    preset: form.preset,
    keep_residual: form.keepRest,
    ...(form.seed.trim() && { seed: form.seed.trim() }),
  };
}

/** The form that asks for a result again, or null when it does not say how it was made. */
export function formOf(made: MadeBy | null | undefined, duration: number): SeparationForm | null {
  const asked = made?.separated;
  if (!asked) return null;
  const part = asked.start_s != null || asked.end_s != null;
  return {
    prompt: asked.prompt,
    part,
    from: part ? formatTimestamp(asked.start_s ?? 0) : '',
    to: part ? formatTimestamp(asked.end_s ?? duration) : '',
    spans: asked.sound_spans.map((s) => ({ start: s.start_s, end: s.end_s })),
    preset: asked.preset ?? 'balanced',
    findSpans: asked.find_spans,
    keepRest: asked.keep_residual,
    seed: asked.seed ?? '',
  };
}

// Words that open a description in another language and never one in English.
const FOREIGN = /^(un|une|le|les|des|der|das|ein|eine|el|los|las|una|il|gli|het|een|uma)\s/i;

/** Whether the description looks like another language than English, the only one the model knows. */
export function looksForeign(prompt: string): boolean {
  const text = prompt.trim();
  // Letters outside plain English, without the accents of borrowed words such as "café".
  return /[^\p{ASCII}\p{P}\p{S}\p{Z}éèêïç]/u.test(text) || FOREIGN.test(text);
}

export interface Extraction {
  key: string;
  made: MadeBy | null;
  sound?: Recording;
  rest?: Recording;
}

/** The sound and the rest of one run side by side, in the order given. */
export function extractions(results: Recording[]): Extraction[] {
  const found = new Map<string, Extraction>();
  for (const recording of results) {
    const part = recording.derivation === 'residual' ? 'rest' : 'sound';
    const key = recording.made_by?.job_id ?? recording.id;
    const one = found.get(key) ?? { key, made: recording.made_by ?? null };
    found.set(key, { ...one, [part]: recording });
  }
  return [...found.values()];
}

const range = (start: number, end: number) =>
  `${formatTimestamp(start)} to ${formatTimestamp(end)}`;

/** How a result was made, a name and a value each. */
export function detailsOf(made: MadeBy, duration: number): [string, string][] {
  const rows: [string, string][] = [];
  const asked = made.separated;
  if (asked) {
    const whole = asked.start_s == null && asked.end_s == null;
    rows.push(
      ['Description', asked.prompt],
      [
        'Worked on',
        whole ? 'The whole recording' : range(asked.start_s ?? 0, asked.end_s ?? duration),
      ],
      [
        'Marked places',
        asked.sound_spans.map((s) => range(s.start_s, s.end_s)).join(', ') || 'None',
      ],
      // What was asked for: the engine does not say where it found the sound.
      ['Find the sound', FIND_LABEL[asked.find_spans]],
      ['Quality', PRESETS.find((p) => p.value === asked.preset)?.label ?? 'Not recorded'],
      ['Seed', asked.seed ?? 'Not recorded']
    );
  }
  rows.push(['Model', `${made.model}, revision ${made.revision}`]);
  rows.push(['Licence', licenceInWords(made.licence, made.licence_use)]);
  if (asked) rows.push(['Watermark', asked.watermark ? `Yes, code ${asked.watermark}` : 'No']);
  return rows;
}
