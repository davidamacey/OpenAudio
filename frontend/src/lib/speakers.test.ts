import { describe, expect, it } from 'vitest';
import type { Speaker } from './api/models';
import { paletteColor, speakerName } from './speakers';

const speaker = (local_label: string, display_name: string | null): Speaker => ({
  id: 's',
  recording_id: 'r',
  local_label,
  display_name,
  identity_id: null,
  speech_s: 0,
  segment_count: 0,
});

describe('speakerName', () => {
  it('prefers the given name, else numbers from one', () => {
    expect(speakerName(speaker('SPEAKER_00', 'Ana'))).toBe('Ana');
    expect(speakerName(speaker('SPEAKER_01', null))).toBe('Speaker 2');
    expect(speakerName(speaker('narrator', null))).toBe('narrator');
    expect(speakerName(undefined)).toBe('No speaker');
  });
});

describe('paletteColor', () => {
  it('cycles through eight colours', () => {
    expect(paletteColor(0)).toBe('var(--color-speaker-1)');
    expect(paletteColor(9)).toBe('var(--color-speaker-2)');
  });
});
