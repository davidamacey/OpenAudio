import { describe, expect, it } from 'vitest';
import { allPages } from './paging';

describe('allPages', () => {
  it('follows cursors to the end', async () => {
    const seen: (string | undefined)[] = [];
    const items = await allPages(async (cursor) => {
      seen.push(cursor);
      return cursor ? { items: [2], next_cursor: null } : { items: [1], next_cursor: 'second' };
    });
    expect(items).toEqual([1, 2]);
    expect(seen).toEqual([undefined, 'second']);
  });

  it('stops at the page bound when a cursor never ends', async () => {
    const items = await allPages(async () => ({ items: [1], next_cursor: 'again' }), 3);
    expect(items).toEqual([1, 1, 1]);
  });
});
