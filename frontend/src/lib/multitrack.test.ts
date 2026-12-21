import { describe, expect, it } from 'vitest';
import { timeline, trackTime } from './multitrack';

const tracks = [
  { offset: 0, duration: 10 },
  { offset: -1.5, duration: 5 },
  { offset: 8, duration: 6 },
];

describe('multitrack timing', () => {
  it('spans the earliest start to the latest end', () => {
    expect(timeline(tracks)).toEqual({ start: -1.5, end: 14 });
    expect(timeline([])).toEqual({ start: 0, end: 0 });
  });

  it('places a moment in each track by its offset', () => {
    expect(trackTime(0, tracks[1])).toBe(1.5);
    expect(trackTime(2, tracks[2])).toBeNull();
    expect(trackTime(9, tracks[2])).toBe(1);
    expect(trackTime(4, tracks[1])).toBeNull();
  });
});
