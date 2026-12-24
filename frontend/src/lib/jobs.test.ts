import { describe, expect, it } from 'vitest';
import type { JobKind } from './api/models';
import { concerns, jobTitle, kindLabel } from './jobs';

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

describe('job names', () => {
  const unknown = 'hologram' as JobKind;

  it('gives a kind it does not know a neutral name', () => {
    expect(kindLabel(unknown)).toBe('Job');
    expect(jobTitle({ kind: unknown, params: {} })).toBe('Job');
  });

  it('names a known kind, and a chat request by its operation', () => {
    expect(jobTitle({ kind: 'enhance', params: {} })).toBe('Clean');
    expect(jobTitle({ kind: 'pipeline', params: { operation: 'clean' } })).toBe(
      'Chat request: clean'
    );
  });
});
