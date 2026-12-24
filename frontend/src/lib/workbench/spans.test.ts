import { describe, expect, it } from 'vitest';
import { addSpan, MAX_SPANS, overlaps, readRange } from './spans';

const many = (count: number) =>
  Array.from({ length: count }, (_, i) => ({ start: i, end: i + 0.5 }));

describe('addSpan', () => {
  it('keeps places in time order and makes one of those that overlap', () => {
    const { spans } = addSpan([{ start: 5, end: 7 }], { start: 1, end: 2 });
    expect(spans).toEqual([
      { start: 1, end: 2 },
      { start: 5, end: 7 },
    ]);
    expect(addSpan(spans, { start: 1.5, end: 6 }).spans).toEqual([{ start: 1, end: 7 }]);
  });

  it('takes as many as the server does, counted after joining', () => {
    const full = many(MAX_SPANS);
    const more = addSpan(full, { start: 900, end: 901 });
    expect(more.spans).toBe(full);
    expect(more.problem).toBe('At most 64 places can be marked.');
    expect(addSpan(full, { start: 0.2, end: 1.2 })).toMatchObject({ problem: '' });
    expect(addSpan(many(MAX_SPANS - 1), { start: 900, end: 901 }).spans).toHaveLength(MAX_SPANS);
  });
});

describe('readRange', () => {
  it('reads seconds and minutes, and ends with the recording', () => {
    expect(readRange('2.5', '1:03.25', 90)).toEqual({ start: 2.5, end: 63.25 });
    expect(readRange('2', '500', 90)).toEqual({ start: 2, end: 90 });
  });

  it.each([
    ['', '3', 'Give a start'],
    ['1', 'three', 'Give a start'],
    ['3', '3', 'The end has to come after'],
    ['91', '95', 'The recording ends at 1:30.000'],
  ])('says what is wrong with %s to %s', (from, to, said) => {
    expect(readRange(from, to, 90)).toContain(said);
  });
});

it('tells whether two ranges share time', () => {
  expect(overlaps({ start: 0, end: 2 }, { start: 1, end: 3 })).toBe(true);
  expect(overlaps({ start: 0, end: 2 }, { start: 2, end: 3 })).toBe(false);
});
