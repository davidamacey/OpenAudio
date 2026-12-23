import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { http } from './client';
import { verifyOriginal } from './recordings';

/** Answers each request with the next check, then repeats the last one. */
function serve(...checks: object[]) {
  const sent: string[] = [];
  http.defaults.adapter = async (config) => {
    sent.push(`${config.method} ${config.url}`);
    const data = checks.length > 1 ? checks.shift() : checks[0];
    return { data, status: 200, statusText: 'OK', headers: {}, config };
  };
  return sent;
}

const pending = { check_id: 'c1', recording_id: 'r1', status: 'pending', report: null };
const report = { recording_id: 'r1', stored_sha256: 'ab', ok: true, detail: 'Unchanged' };

describe('verifyOriginal', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('polls the queued check until it is done', async () => {
    const sent = serve(pending, pending, { ...pending, status: 'done', report });
    const result = verifyOriginal('r1');
    await vi.advanceTimersByTimeAsync(10_000);
    await expect(result).resolves.toEqual(report);
    expect(sent).toEqual([
      'post /recordings/r1/verify',
      'get /recordings/r1/verify/c1',
      'get /recordings/r1/verify/c1',
    ]);
  });

  it('gives up on a check that stays pending', async () => {
    const sent = serve(pending);
    const result = expect(verifyOriginal('r1')).rejects.toThrow('Verification did not finish');
    await vi.advanceTimersByTimeAsync(11 * 60_000);
    await result;
    const asked = sent.length;
    await vi.advanceTimersByTimeAsync(60_000);
    expect(sent.length).toBe(asked);
  });

  it('says why a check failed', async () => {
    serve({ ...pending, status: 'failed', error: 'the file is gone' });
    await expect(verifyOriginal('r1')).rejects.toThrow('the file is gone');
  });

  it('stops asking when the caller leaves', async () => {
    const sent = serve(pending);
    const leave = new AbortController();
    const result = expect(verifyOriginal('r1', leave.signal)).rejects.toThrow();
    leave.abort();
    await vi.advanceTimersByTimeAsync(10_000);
    await result;
    expect(sent).toEqual(['post /recordings/r1/verify']);
  });
});
