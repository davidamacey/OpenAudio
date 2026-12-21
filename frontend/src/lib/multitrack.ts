/** Time on a shared timeline, where each track starts at its alignment offset (seconds). */

export interface Track {
  offset: number;
  duration: number;
}

export function timeline(tracks: Track[]): { start: number; end: number } {
  if (!tracks.length) return { start: 0, end: 0 };
  return {
    start: Math.min(0, ...tracks.map((t) => t.offset)),
    end: Math.max(...tracks.map((t) => t.offset + t.duration)),
  };
}

/** Where a track is at timeline time `at`, or null while it is not sounding. */
export function trackTime(at: number, track: Track): number | null {
  const local = at - track.offset;
  return local >= 0 && local < track.duration ? local : null;
}
