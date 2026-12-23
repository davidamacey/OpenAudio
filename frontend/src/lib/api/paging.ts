import { ApiError } from './client';
import type { Page } from './models';

/** A cursor names the last row shown; when that row was deleted the server answers `bad_cursor`, and
 * the list has to be read again from the start. */
export function isStaleCursor(err: unknown): boolean {
  return err instanceof ApiError && err.code === 'bad_cursor';
}

async function readPages<T>(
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

/** Follows cursors for at most `maxPages`; `next_cursor` is set when the list goes on. A row deleted
 * between two pages restarts the read once. */
export async function somePages<T>(
  read: (cursor: string | undefined) => Promise<Page<T>>,
  maxPages: number
): Promise<Page<T>> {
  try {
    return await readPages(read, maxPages);
  } catch (err) {
    if (!isStaleCursor(err)) throw err;
    return readPages(read, maxPages);
  }
}

/** Follows cursors to the end of a list, or to `maxPages`. */
export async function allPages<T>(
  read: (cursor: string | undefined) => Promise<Page<T>>,
  maxPages = 100
): Promise<T[]> {
  return (await somePages(read, maxPages)).items;
}
