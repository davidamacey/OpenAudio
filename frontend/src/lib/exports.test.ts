import { describe, expect, it } from 'vitest';
import { FORMATS, KINDS, kindsFor, layersFor } from './exports';

describe('export choices', () => {
  it('offers a format for every kind, and all seven label formats', () => {
    for (const kind of KINDS) expect(FORMATS[kind.value].length).toBeGreaterThan(0);
    expect(FORMATS.labels.map((f) => f.value)).toEqual([
      'rttm',
      'audacity',
      'csv',
      'json',
      'srt',
      'vtt',
      'textgrid',
    ]);
  });

  it('matches the server: bundles are ZIP, a voice set needs one recording', () => {
    for (const kind of ['stems', 'speaker_clips', 'voice_dataset', 'collection'] as const) {
      expect(FORMATS[kind].map((f) => f.value)).toEqual(['zip']);
    }
    expect(kindsFor(3, false).map((k) => k.value)).not.toContain('voice_dataset');
    expect(kindsFor(1, false).map((k) => k.value)).toContain('voice_dataset');
    expect(kindsFor(0, true).map((k) => k.value)).toEqual(['collection']);
  });

  it('offers only the layers a format can carry', () => {
    expect(layersFor('rttm')).toEqual(['speaker']);
    expect(layersFor('srt')).toEqual(['transcript', 'label']);
    expect(layersFor('json')).toContain('event');
  });
});
