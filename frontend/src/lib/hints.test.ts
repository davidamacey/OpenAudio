import { describe, expect, it } from 'vitest';
import { languageName } from './hints';

describe('hints', () => {
  it('names a language code, and keeps a code it does not know', () => {
    expect(languageName('de')).toBe('German');
    expect(languageName('')).toBe('');
    expect(languageName('not a code')).toBe('not a code');
  });
});
