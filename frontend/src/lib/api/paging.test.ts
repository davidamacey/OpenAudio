import { describe, expect, it } from 'vitest';
import { allPages, somePages } from './paging';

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

describe('somePages', () => {
  const endless = async () => ({ items: [1], next_cursor: 'again' });

  it('says that the list is cut', async () => {
    await expect(somePages(endless, 2)).resolves.toEqual({ items: [1, 1], next_cursor: 'again' });
  });

  it('has no cursor when it reached the end', async () => {
    const read = async () => ({ items: [1], next_cursor: null });
    await expect(somePages(read, 2)).resolves.toEqual({ items: [1], next_cursor: null });
  });
});
