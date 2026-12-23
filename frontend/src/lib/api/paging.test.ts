import { describe, expect, it } from 'vitest';
import { ApiError } from './client';
import { allPages, isStaleCursor, somePages } from './paging';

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

describe('a cursor whose row was deleted', () => {
  const stale = () => new ApiError('the cursor is not valid for this list', 400, 'bad_cursor');

  it('is recognised by its code only', () => {
    expect(isStaleCursor(stale())).toBe(true);
    expect(isStaleCursor(new ApiError('nope', 400, 'invalid'))).toBe(false);
    expect(isStaleCursor(new Error('bad_cursor'))).toBe(false);
  });

  it('makes somePages read the list again from the start, once', async () => {
    let calls = 0;
    const page = await somePages(async (cursor) => {
      calls++;
      if (calls === 2) throw stale();
      return cursor ? { items: [2], next_cursor: null } : { items: [1], next_cursor: 'second' };
    }, 5);
    expect(page.items).toEqual([1, 2]);
    expect(calls).toBe(4);
  });

  it('is not retried forever', async () => {
    await expect(
      somePages(async (cursor) => {
        if (cursor) throw stale();
        return { items: [1], next_cursor: 'second' };
      }, 5)
    ).rejects.toThrow('the cursor is not valid');
  });
});
