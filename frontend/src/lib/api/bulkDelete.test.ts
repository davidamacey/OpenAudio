import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http } from './client';
import { deleteRecordings } from './recordings';
import { deleteIdentities } from './speakers';

type Sent = { url?: string; method?: string; data: unknown };

/** Answers each request with `answer(request)` and keeps what was sent. */
function serve(answer: (sent: Sent) => object) {
  const sent: Sent[] = [];
  http.defaults.adapter = async (config) => {
    const request = {
      url: config.url,
      method: config.method,
      data: config.data ? JSON.parse(config.data) : undefined,
    };
    sent.push(request);
    return { data: answer(request), status: 200, statusText: 'OK', headers: {}, config };
  };
  return sent;
}

const pending = { delete_id: 'd1', status: 'pending', count: null, error: null };
const done = (count: number, error: string | null = null) => ({
  ...pending,
  status: 'done',
  count,
  error,
});

describe('bulk delete of people', () => {
  it('sends one request for many ids', async () => {
    const sent = serve(() => ({ count: 3 }));
    await expect(deleteIdentities(['a', 'b', 'c'], 500)).resolves.toBe(3);
    expect(sent).toEqual([
      { url: '/identities/bulk-delete', method: 'post', data: { ids: ['a', 'b', 'c'] } },
    ]);
  });
});

describe('bulk delete of recordings', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('queues the delete and polls it until it is done', async () => {
    let polls = 0;
    const sent = serve((r) => (r.method === 'post' ? pending : ++polls < 2 ? pending : done(3)));
    const result = deleteRecordings(['a', 'b', 'c'], 500);
    await vi.advanceTimersByTimeAsync(10_000);
    await expect(result).resolves.toEqual({ deleted: 3, notes: [] });
    expect(sent.map((r) => `${r.method} ${r.url}`)).toEqual([
      'post /recordings/bulk-delete',
      'get /recordings/bulk-delete/d1',
      'get /recordings/bulk-delete/d1',
    ]);
    expect(sent[0].data).toEqual({ ids: ['a', 'b', 'c'] });
  });

  it('splits a selection over the server bound and adds up the counts', async () => {
    const sent = serve((r) =>
      r.method === 'post' ? done((r.data as { ids: [] }).ids.length) : {}
    );
    await expect(deleteRecordings(['a', 'b', 'c'], 2)).resolves.toEqual({ deleted: 3, notes: [] });
    expect(sent.map((r) => r.data)).toEqual([{ ids: ['a', 'b'] }, { ids: ['c'] }]);
  });

  it('passes on why some recordings were left', async () => {
    serve(() => done(1, '1 could not be deleted while new work kept starting on them'));
    await expect(deleteRecordings(['a', 'b'], 500)).resolves.toEqual({
      deleted: 1,
      notes: ['1 could not be deleted while new work kept starting on them'],
    });
  });

  it('says why a delete failed', async () => {
    serve(() => ({ ...pending, status: 'failed', error: 'the delete failed; see the worker log' }));
    await expect(deleteRecordings(['a'], 500)).rejects.toThrow('the delete failed');
  });

  it('stops waiting on a delete that stays pending and says it will still happen', async () => {
    // The server keeps a queued delete until a worker runs it (no expiry), so the page must not
    // say it did not happen: it is still queued or running and finishes without the page.
    const sent = serve(() => pending);
    const result = expect(deleteRecordings(['a'], 500)).rejects.toThrow(
      'still queued or running and will finish'
    );
    await vi.advanceTimersByTimeAsync(11 * 60_000);
    await result;
    const asked = sent.length;
    await vi.advanceTimersByTimeAsync(60_000);
    expect(sent.length).toBe(asked);
  });

  it('queues every run before it waits, so a wait that runs out leaves nothing unsent', async () => {
    let n = 0;
    const sent = serve((r) =>
      r.method === 'post' ? { ...pending, delete_id: `d${++n}` } : pending
    );
    const result = expect(deleteRecordings(['a', 'b', 'c'], 1)).rejects.toThrow('will finish');
    await vi.advanceTimersByTimeAsync(11 * 60_000);
    await result;
    expect(sent.filter((r) => r.method === 'post').map((r) => r.data)).toEqual([
      { ids: ['a'] },
      { ids: ['b'] },
      { ids: ['c'] },
    ]);
    expect(sent.findIndex((r) => r.method === 'get')).toBe(3);
  });

  it('stops asking when the caller leaves', async () => {
    const sent = serve(() => pending);
    const leave = new AbortController();
    const result = expect(deleteRecordings(['a'], 500, leave.signal)).rejects.toThrow();
    leave.abort();
    await vi.advanceTimersByTimeAsync(10_000);
    await result;
    expect(sent.map((r) => r.method)).toEqual(['post']);
  });
});
