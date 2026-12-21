import { describe, expect, it } from 'vitest';
import { descendants, formatLine } from './recordings';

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

describe('descendants', () => {
  it('finds everything a delete removes, at any depth', () => {
    const tree = [
      { id: 'root', parent_id: null },
      { id: 'clean', parent_id: 'root' },
      { id: 'trim', parent_id: 'clean' },
      { id: 'stem', parent_id: 'root' },
    ];
    expect(descendants(tree, 'root').map((r) => r.id)).toEqual(['clean', 'stem', 'trim']);
    expect(descendants(tree, 'clean').map((r) => r.id)).toEqual(['trim']);
    expect(descendants(tree, 'trim')).toEqual([]);
  });
});
