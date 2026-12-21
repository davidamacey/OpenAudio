import { describe, expect, it } from 'vitest';
import { errorMessage, query } from './client';

describe('errorMessage', () => {
  it('reads the API detail field', () => {
    expect(errorMessage({ detail: 'Recording not found', code: 'not_found' }, 'x')).toBe(
      'Recording not found'
    );
  });

  it('joins request validation messages', () => {
    expect(errorMessage({ detail: [{ msg: 'too long' }, { msg: 'required' }] }, 'x')).toBe(
      'too long; required'
    );
  });

  it('falls back when there is no body', () => {
    expect(errorMessage(undefined, 'Network Error')).toBe('Network Error');
  });
});

describe('query', () => {
  it('drops unset filters and keeps zero and false', () => {
    expect(query({ q: '', cursor: undefined, a: null, limit: 0, flag: false })).toEqual({
      limit: 0,
      flag: false,
    });
  });
});
