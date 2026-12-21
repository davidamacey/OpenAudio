import { describe, expect, it } from 'vitest';
import { concerns } from './jobs';

describe('concerns', () => {
  const step = (recording_id: string) => ({
    id: 's',
    kind: 'enhance' as const,
    status: 'queued' as const,
    progress: 0,
    recording_id,
  });

  it('matches a job on the recording, or a batch with a step on it', () => {
    expect(concerns({ recording_id: 'a', steps: [] }, 'a')).toBe(true);
    expect(concerns({ recording_id: null, steps: [step('b'), step('a')] }, 'a')).toBe(true);
    expect(concerns({ recording_id: null, steps: [step('b')] }, 'a')).toBe(false);
  });
});
