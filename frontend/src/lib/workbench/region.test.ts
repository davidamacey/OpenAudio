import { describe, expect, it } from 'vitest';
import { dragBounds, mergeRegions, withBound } from './region';

describe('withBound', () => {
  it('starts a one-second range when there is none', () => {
    expect(withBound(null, 'start', 4, 10)).toEqual({ start: 4, end: 5 });
    expect(withBound(null, 'end', 4, 10)).toEqual({ start: 3, end: 4 });
  });

  it('moves one edge and keeps the range valid', () => {
    expect(withBound({ start: 1, end: 5 }, 'end', 3, 10)).toEqual({ start: 1, end: 3 });
    expect(withBound({ start: 1, end: 2 }, 'start', 6, 10)).toEqual({ start: 6, end: 7 });
    expect(withBound({ start: 5, end: 8 }, 'end', 2, 10)).toEqual({ start: 1, end: 2 });
  });
});

describe('dragBounds', () => {
  const from = { start: 2, end: 4 };

  it('moves without changing the length, stopping at the ends', () => {
    expect(dragBounds(from, 'move', 3, 10)).toEqual({ start: 5, end: 7 });
    expect(dragBounds(from, 'move', -9, 10)).toEqual({ start: 0, end: 2 });
    expect(dragBounds(from, 'move', 99, 10)).toEqual({ start: 8, end: 10 });
  });

  it('never lets an edge cross the other', () => {
    expect(dragBounds(from, 'start', 9, 10).start).toBeCloseTo(3.95);
    expect(dragBounds(from, 'end', -9, 10).end).toBeCloseTo(2.05);
  });
});

describe('mergeRegions', () => {
  it('sorts and joins overlapping ranges', () => {
    expect(
      mergeRegions([
        { start: 5, end: 6 },
        { start: 1, end: 3 },
        { start: 2, end: 2.5 },
        { start: 3, end: 4 },
      ])
    ).toEqual([
      { start: 1, end: 4 },
      { start: 5, end: 6 },
    ]);
  });
});
