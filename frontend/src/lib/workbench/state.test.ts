import { afterEach, describe, expect, it, vi } from 'vitest';
import { http } from '#lib/api/client.js';
import type { Recording } from '#lib/api/models.js';
import { Workbench } from './state.svelte.js';

afterEach(() => vi.restoreAllMocks());

describe('Workbench', () => {
  it('counts a new reading of the results once they are all there', async () => {
    const workbench = new Workbench('r1');
    let answer = () => {};
    const served = new Promise<void>((resolve) => (answer = resolve));
    const get = vi.spyOn(http, 'get').mockImplementation((async (url: string) => {
      await served;
      const paged = /annotations|transcript/.test(url);
      return { data: paged ? { items: [], next_cursor: null } : [] };
    }) as never);
    await workbench.refreshResults();
    expect(workbench.revision).toBe(0); // the recording is not ready: nothing was read
    workbench.recording = { id: 'r1', status: 'ready' } as Recording;
    const done = workbench.refreshResults();
    expect(get).toHaveBeenCalled();
    expect(workbench.revision).toBe(0);
    answer();
    await done;
    expect(workbench.revision).toBe(1);
  });
});
