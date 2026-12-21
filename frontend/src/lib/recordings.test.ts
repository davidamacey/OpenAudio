import { describe, expect, it } from 'vitest';
import { formatLine } from './recordings';

describe('formatLine', () => {
  it('names codec, rate and channels, and skips the unknown', () => {
    expect(formatLine({ codec: 'flac', container: 'flac', sample_rate: 44100, channels: 2 })).toBe(
      'FLAC 44.1 kHz stereo'
    );
    expect(
      formatLine({ codec: 'pcm_s16le', container: 'wav', sample_rate: 16000, channels: 1 })
    ).toBe('PCM 16 kHz mono');
    expect(formatLine({ codec: null, container: 'mkv', sample_rate: null, channels: 6 })).toBe(
      'MKV 6 ch'
    );
  });
});
