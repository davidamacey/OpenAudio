import type { Page } from './models';

/** Follows cursors for at most `maxPages`; `next_cursor` is set when the list goes on. */
export async function somePages<T>(
  read: (cursor: string | undefined) => Promise<Page<T>>,
  maxPages: number
): Promise<Page<T>> {
  const items: T[] = [];
  let cursor: string | undefined;
  for (let page = 0; page < maxPages; page++) {
    const result = await read(cursor);
    items.push(...result.items);
    cursor = result.next_cursor ?? undefined;
    if (!cursor) break;
  }
  return { items, next_cursor: cursor ?? null };
}

/** Follows cursors to the end of a list, or to `maxPages`. */
export async function allPages<T>(
  read: (cursor: string | undefined) => Promise<Page<T>>,
  maxPages = 100
): Promise<T[]> {
  return (await somePages(read, maxPages)).items;
}
