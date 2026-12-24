import { describe, expect, it } from 'vitest';
import type { ModelInfo } from './api/models';
import { withJobs } from './modelJobs';

describe('withJobs', () => {
  const model = (task: string) => ({ key: task, task }) as ModelInfo;

  it('leaves out a model whose task it does not know', () => {
    const shown = withJobs([model('vad'), model('hologram')]);
    expect(shown.map((m) => [m.task, m.job.name])).toEqual([['vad', 'Finding speech']]);
  });
});
