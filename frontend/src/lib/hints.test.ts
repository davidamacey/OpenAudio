import { describe, expect, it } from 'vitest';
import { languageName, syntheticHint } from './hints';

describe('hints', () => {
  it('words the synthetic voice hint as the contract does', () => {
    expect(syntheticHint(0.912)).toBe(
      'Possibly synthetic voice (score 0.91). Detectors are often wrong on new voices, phone audio and noisy recordings, so treat this as a hint, not proof.'
    );
  });

  it('names a language code, and keeps a code it does not know', () => {
    expect(languageName('de')).toBe('German');
    expect(languageName('')).toBe('');
    expect(languageName('not a code')).toBe('not a code');
  });
});
