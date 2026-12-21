import { describe, expect, it } from 'vitest';
import { pickRecordingType, takeName } from './recorder';

describe('pickRecordingType', () => {
  it('prefers WebM with Opus and falls back to what the browser has', () => {
    expect(pickRecordingType(() => true)?.extension).toBe('webm');
    expect(pickRecordingType((m) => m === 'audio/mp4')?.extension).toBe('m4a');
    expect(pickRecordingType(() => false)).toBeUndefined();
  });
});

describe('takeName', () => {
  it('has no characters a file system rejects', () => {
    expect(takeName(new Date(2026, 11, 20, 9, 5))).toBe('Recording 2026-12-20 09.05');
  });
});
