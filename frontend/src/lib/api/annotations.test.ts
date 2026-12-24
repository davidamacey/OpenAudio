import { afterEach, describe, expect, it, vi } from 'vitest';
import { listAnnotations, listReview, searchLabels } from './annotations';
import { http } from './client';

afterEach(() => vi.restoreAllMocks());

const annotation = (id: string, layer: string) => ({ id, layer });
const item = (id: string, layer: string) => ({ annotation: annotation(id, layer) });

/** Answers each request with the next page. */
function pages(...bodies: { items: unknown[]; next_cursor: string | null }[]) {
  const get = vi.spyOn(http, 'get');
  for (const data of bodies) get.mockResolvedValueOnce({ data });
  return get;
}

describe('labels of a layer the screen does not offer', () => {
  it('are left out of a recording, on every page', async () => {
    pages(
      { items: [annotation('1', 'hologram'), annotation('2', 'speech')], next_cursor: 'a' },
      { items: [annotation('3', 'hologram')], next_cursor: null }
    );
    expect((await listAnnotations('r1')).map((a) => a.id)).toEqual(['2']);
  });

  it('do not leave the review queue on an empty page while more follow', async () => {
    const get = pages(
      { items: [item('1', 'hologram')], next_cursor: 'a' },
      { items: [item('2', 'event')], next_cursor: 'b' }
    );
    const page = await listReview({ limit: 50 });
    expect(page.items.map((i) => i.annotation.id)).toEqual(['2']);
    expect(page.next_cursor).toBe('b');
    expect(get.mock.calls[1]?.[1]?.params).toMatchObject({ cursor: 'a', limit: 50 });
  });

  it('are left out of search results, to the end of them', async () => {
    pages(
      { items: [item('1', 'hologram')], next_cursor: 'a' },
      { items: [item('2', 'hologram')], next_cursor: null }
    );
    expect(await searchLabels('dog')).toEqual({ items: [], next_cursor: null });
  });
});
