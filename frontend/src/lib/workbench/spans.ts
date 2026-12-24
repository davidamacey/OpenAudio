/** The places where a described sound is, and the range fields that work without a mouse. */
import { formatTimestamp, parseTimestamp } from '../format';
import { mergeRegions, MIN_REGION_S, type Region } from './region';

/** The most places one request takes (`sound_spans` in the API). */
export const MAX_SPANS = 64;

/** The places with one more. Those that overlap or touch become one. */
export function addSpan(spans: Region[], span: Region): { spans: Region[]; problem: string } {
  const next = mergeRegions([...spans, span]);
  if (next.length > MAX_SPANS) {
    return { spans, problem: `At most ${MAX_SPANS} places can be marked.` };
  }
  return { spans: next, problem: '' };
}

/** A range as typed: `83.4` or `1:23.4`. A string says what is wrong with it. */
export function readRange(from: string, to: string, duration: number): Region | string {
  const start = parseTimestamp(from);
  const end = parseTimestamp(to);
  if (start === null || end === null) {
    return 'Give a start and an end, in seconds or as minutes:seconds.';
  }
  if (end - start < MIN_REGION_S) return 'The end has to come after the start.';
  if (start >= duration) return `The recording ends at ${formatTimestamp(duration)}.`;
  return { start, end: Math.min(end, duration) };
}

export const overlaps = (a: Region, b: Region): boolean => a.start < b.end && b.start < a.end;
