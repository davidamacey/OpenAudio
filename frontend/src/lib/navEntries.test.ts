import { describe, expect, it } from 'vitest';
import { currentEntry } from './navEntries';

describe('currentEntry', () => {
  it('marks a section for its pages, and the library for a recording', () => {
    expect(currentEntry('/collections/abc')).toBe('/collections');
    expect(currentEntry('/r/abc')).toBe('/library');
    expect(currentEntry('/jobs')).toBe('/jobs');
    expect(currentEntry('/jobsite')).toBe('');
  });
});
