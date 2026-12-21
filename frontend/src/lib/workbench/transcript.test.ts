import { describe, expect, it } from 'vitest';
import type { Word } from '#lib/api/models.js';
import { annotation } from '#lib/test/fixtures.js';
import { timedWords, wordAt, wordRange } from './transcript';

const word = (idx: number, text: string): Word => ({
  idx,
  start_s: idx,
  end_s: idx + 0.8,
  word: text,
  confidence: null,
  speaker_id: null,
});
const words = [word(0, ' Hello'), word(1, ' there.')];

describe('transcript helpers', () => {
  it('finds the word at a time', () => {
    expect(wordAt(words, 1.5)).toBe(1);
    expect(wordAt(words, 0.9)).toBe(-1);
  });

  it('drops word timing once the text has been corrected', () => {
    expect(timedWords(annotation('1', { label: 'Hello there.', words }))).toHaveLength(2);
    expect(timedWords(annotation('1', { label: 'Hello dear.', words }))).toEqual([]);
  });

  it('covers a run of words in either direction', () => {
    expect(wordRange(words, 1, 0)).toEqual({ start: 0, end: 1.8 });
  });
});
