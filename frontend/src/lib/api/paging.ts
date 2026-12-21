import type { Page } from './models';

/** Follows cursors to the end of a list, or to `maxPages`. */
export async function allPages<T>(
  read: (cursor: string | undefined) => Promise<Page<T>>,
  maxPages = 100
): Promise<T[]> {
  const items: T[] = [];
  let cursor: string | undefined;
  for (let page = 0; page < maxPages; page++) {
    const result = await read(cursor);
    items.push(...result.items);
    if (!result.next_cursor) break;
    cursor = result.next_cursor;
  }
  return items;
}
