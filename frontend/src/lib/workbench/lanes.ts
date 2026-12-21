/** Turns annotations into timeline lanes: one per speaker, one per other layer. */
import type { Annotation, LabelClass, Layer, Speaker } from '#lib/api/models.js';
import { LAYER_LABEL } from '#lib/exports.js';
import { languageName, syntheticHint } from '#lib/hints.js';
import { paletteColor, speakerName } from '#lib/speakers.js';

export interface LaneItem {
  annotation: Annotation;
  text: string;
  /** What hovering shows, where the short text is not enough. */
  hint: string;
  color: string;
  /** Sub-row, so that overlapping items stay visible. */
  row: number;
}

export interface Lane {
  key: string;
  title: string;
  items: LaneItem[];
  rows: number;
}

const ORDER: Layer[] = [
  'label',
  'speaker',
  'transcript',
  'language',
  'caption',
  'speech',
  'overlap',
  'event',
  'emotion',
  'synthetic',
];

export function annotationText(a: Annotation, speakers: Speaker[], classes: LabelClass[]): string {
  const speaker = speakers.find((s) => s.id === a.speaker_id);
  if (a.layer === 'speaker') return speakerName(speaker);
  if (a.layer === 'language' && a.label) return languageName(a.label);
  if (a.layer === 'synthetic') {
    const score = a.confidence == null ? '' : ` (${a.confidence.toFixed(2)})`;
    return `Possibly synthetic${score}`;
  }
  const named = classes.find((c) => c.id === a.label_class_id)?.name;
  return [named, a.label].filter(Boolean).join(': ') || LAYER_LABEL[a.layer];
}

export function annotationColor(a: Annotation, speakers: Speaker[], classes: LabelClass[]): string {
  if (a.layer === 'speaker') {
    const at = speakers.findIndex((s) => s.id === a.speaker_id);
    return at < 0 ? 'var(--color-fg-3)' : paletteColor(at);
  }
  const labelClass = classes.find((c) => c.id === a.label_class_id);
  return labelClass ? paletteColor(labelClass.color_index) : `var(--color-layer-${a.layer})`;
}

/** Greedy interval packing over items already sorted by start. */
function pack(items: LaneItem[]): number {
  const ends: number[] = [];
  for (const item of items) {
    let row = ends.findIndex((end) => end <= item.annotation.start_s);
    if (row < 0) row = ends.length;
    ends[row] = item.annotation.end_s;
    item.row = row;
  }
  return Math.max(1, ends.length);
}

/** The `label` lane is always present: it is where hand labelling happens. */
export function buildLanes(
  annotations: Annotation[],
  speakers: Speaker[],
  classes: LabelClass[]
): Lane[] {
  const lanes: Lane[] = [];
  const sorted = [...annotations].sort((a, b) => a.start_s - b.start_s);
  const add = (key: string, title: string, list: Annotation[]) => {
    const items = list.map((annotation) => ({
      annotation,
      text: annotationText(annotation, speakers, classes),
      hint:
        annotation.layer === 'synthetic' && annotation.confidence != null
          ? syntheticHint(annotation.confidence)
          : annotationText(annotation, speakers, classes),
      color: annotationColor(annotation, speakers, classes),
      row: 0,
    }));
    lanes.push({ key, title, items, rows: pack(items) });
  };
  for (const layer of ORDER) {
    const list = sorted.filter((a) => a.layer === layer);
    if (layer === 'speaker') {
      for (const speaker of speakers) {
        const own = list.filter((a) => a.speaker_id === speaker.id);
        if (own.length) add(`speaker-${speaker.id}`, speakerName(speaker), own);
      }
      const rest = list.filter((a) => !speakers.some((s) => s.id === a.speaker_id));
      if (rest.length) add('speaker', 'Speakers', rest);
    } else if (list.length || layer === 'label') {
      add(layer, LAYER_LABEL[layer], list);
    }
  }
  return lanes;
}
