import { describe, expect, it } from 'vitest';
import { offeredSteps } from './analysis';
import type { AnalysisStep } from './api/models';

describe('offeredSteps', () => {
  it('drops a saved step the picker cannot show, so it is not saved back unseen', () => {
    expect(offeredSteps(['vad', 'hologram' as AnalysisStep, 'caption'])).toEqual([
      'vad',
      'caption',
    ]);
  });
});
