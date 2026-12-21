import type { Annotation, Word } from '#lib/api/models.js';
import type { Region } from './region';

export const transcriptSegments = (annotations: Annotation[]): Annotation[] =>
  annotations.filter((a) => a.layer === 'transcript').sort((a, b) => a.start_s - b.start_s);

/** The word being spoken at `t`, or -1. */
export const wordAt = (words: Word[], t: number): number =>
  words.findIndex((w) => t >= w.start_s && t < w.end_s);

/** The words to show, or none when the text was corrected and no longer matches them. */
export function timedWords(segment: Annotation): Word[] {
  const words = segment.words ?? [];
  const plain = (s: string) => s.replace(/\s+/g, '');
  const spoken = plain(words.map((w) => w.word).join(''));
  return segment.label === null || plain(segment.label) === spoken ? words : [];
}

export function wordRange(words: Word[], from: number, to: number): Region {
  const [first, last] = from <= to ? [from, to] : [to, from];
  return { start: words[first].start_s, end: words[last].end_s };
}
