import { describe, expect, it } from 'vitest';
import { clipMatches } from './clips';

describe('clipMatches', () => {
  it('reads the matches of a clip search, and none from another job', () => {
    const match = { recording_id: 'r2', name: 'Two', start_s: 12, end_s: 17, score: 0.9 };
    expect(clipMatches({ result: { clip_s: 5, matches: [match] } })).toEqual([match]);
    // A duplicate check counts its matches instead of listing them.
    expect(clipMatches({ result: { matches: 2 } })).toEqual([]);
    expect(clipMatches({ result: {} })).toEqual([]);
  });
});
