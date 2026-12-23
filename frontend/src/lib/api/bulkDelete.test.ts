import { describe, expect, it } from 'vitest';
import { http } from './client';
import { deleteRecordings } from './recordings';
import { deleteIdentities } from './speakers';

/** Answers every request and keeps what was sent. */
function record() {
  const sent: { url?: string; method?: string; data: unknown }[] = [];
  http.defaults.adapter = async (config) => {
    sent.push({ url: config.url, method: config.method, data: JSON.parse(config.data) });
    return { data: { count: 3 }, status: 200, statusText: 'OK', headers: {}, config };
  };
  return sent;
}

describe('bulk delete', () => {
  it.each([
    ['/recordings/bulk-delete', deleteRecordings],
    ['/identities/bulk-delete', deleteIdentities],
  ])('sends one request to %s for many ids', async (url, remove) => {
    const sent = record();
    await expect(remove(['a', 'b', 'c'], 500)).resolves.toBe(3);
    expect(sent).toEqual([{ url, method: 'post', data: { ids: ['a', 'b', 'c'] } }]);
  });

  it('splits a selection over the server bound', async () => {
    const sent = record();
    await expect(deleteRecordings(['a', 'b', 'c'], 2)).resolves.toBe(6);
    expect(sent.map((r) => r.data)).toEqual([{ ids: ['a', 'b'] }, { ids: ['c'] }]);
  });
});
