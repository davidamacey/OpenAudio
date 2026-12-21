/** A time range in seconds. */
export interface Region {
  start: number;
  end: number;
}

export const MIN_REGION_S = 0.05;

/** The API takes times to the millisecond. */
export const toMs = (t: number): number => Math.round(t * 1000) / 1000;

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));

/** Put one edge of a range at `t`, making a short range when there is none yet. */
export function withBound(
  region: Region | null,
  side: keyof Region,
  t: number,
  duration: number
): Region {
  const at = clamp(t, 0, duration);
  let start = region?.start ?? (side === 'start' ? at : Math.max(0, at - 1));
  let end = region?.end ?? (side === 'end' ? at : Math.min(duration, at + 1));
  if (side === 'start') {
    start = Math.min(at, duration - MIN_REGION_S);
    if (end - start < MIN_REGION_S) end = Math.min(duration, start + 1);
  } else {
    end = Math.max(at, MIN_REGION_S);
    if (end - start < MIN_REGION_S) start = Math.max(0, end - 1);
  }
  return { start: Math.max(0, start), end };
}

/** A range after a pointer drag of `delta` seconds on its body or on one edge. */
export function dragBounds(
  from: Region,
  mode: 'move' | 'start' | 'end',
  delta: number,
  duration: number
): Region {
  if (mode === 'start') {
    return { start: clamp(from.start + delta, 0, from.end - MIN_REGION_S), end: from.end };
  }
  if (mode === 'end') {
    return { start: from.start, end: clamp(from.end + delta, from.start + MIN_REGION_S, duration) };
  }
  const shift = clamp(delta, -from.start, duration - from.end);
  return { start: from.start + shift, end: from.end + shift };
}

/** Ranges in time order with overlapping and touching ones joined. */
export function mergeRegions(regions: Region[]): Region[] {
  const out: Region[] = [];
  for (const r of [...regions].sort((a, b) => a.start - b.start)) {
    const last = out.at(-1);
    if (last && r.start <= last.end) last.end = Math.max(last.end, r.end);
    else out.push({ ...r });
  }
  return out;
}
