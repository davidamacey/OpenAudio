/** Turns annotations into timeline lanes: one per speaker, one per other layer. */
import type { Annotation, LabelClass, Layer, Speaker } from '#lib/api/models.js';
import { LAYER_LABEL } from '#lib/exports.js';
import { languageName } from '#lib/hints.js';
import { paletteColor, speakerName } from '#lib/speakers.js';

export interface LaneItem {
  annotation: Annotation;
  text: string;
  color: string;
  /** Sub-row, so that overlapping items stay visible. */
  row: number;
}

export interface Lane {
  key: string;
  title: string;
  items: LaneItem[];
  rows: number;
  /** A model's marks that were kept from stored scores, not found by its own analysis. */
  approximate: boolean;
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
];

export function annotationText(a: Annotation, speakers: Speaker[], classes: LabelClass[]): string {
  const speaker = speakers.find((s) => s.id === a.speaker_id);
  if (a.layer === 'speaker') return speakerName(speaker);
  if (a.layer === 'language' && a.label) return languageName(a.label);
  const named = classes.find((c) => c.id === a.label_class_id)?.name;
  const text = [named, a.label].filter(Boolean).join(': ');
  // The model judged this turn and none of its scores was high enough to name an emotion.
  if (!text && a.layer === 'emotion' && a.source === 'model') return 'No clear emotion';
  return text || LAYER_LABEL[a.layer];
}

export function annotationColor(a: Annotation, speakers: Speaker[], classes: LabelClass[]): string {
  if (a.layer === 'speaker') {
    const at = speakers.findIndex((s) => s.id === a.speaker_id);
    return at < 0 ? 'var(--color-fg-3)' : paletteColor(at);
  }
  const labelClass = classes.find((c) => c.id === a.label_class_id);
  return labelClass ? paletteColor(labelClass.color_index) : `var(--color-layer-${a.layer})`;
}

/** The sub-row of each span, so that overlapping ones stay visible: greedy, over spans sorted by start. */
export function packRows(spans: { start_s: number; end_s: number }[]): number[] {
  const ends: number[] = [];
  return spans.map((span) => {
    let row = ends.findIndex((end) => end <= span.start_s);
    if (row < 0) row = ends.length;
    ends[row] = span.end_s;
    return row;
  });
}

/** How many rows a lane needs; one when it is empty. */
export const rowCount = (rows: number[]): number =>
  rows.reduce((most, row) => Math.max(most, row + 1), 1);

export const isApproximate = (a: Annotation): boolean =>
  a.source === 'model' && a.approximate === true;

/** The `label` lane is always present: it is where hand labelling happens. */
export function buildLanes(
  annotations: Annotation[],
  speakers: Speaker[],
  classes: LabelClass[]
): Lane[] {
  const lanes: Lane[] = [];
  const sorted = [...annotations].sort((a, b) => a.start_s - b.start_s);
  const add = (key: string, title: string, list: Annotation[]) => {
    const rows = packRows(list);
    const items = list.map((annotation, i) => ({
      annotation,
      text: annotationText(annotation, speakers, classes),
      color: annotationColor(annotation, speakers, classes),
      row: rows[i],
    }));
    const approximate = list.some(isApproximate);
    lanes.push({ key, title, items, rows: rowCount(rows), approximate });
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
