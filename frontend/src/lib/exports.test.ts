import { describe, expect, it } from 'vitest';
import { FORMATS, KINDS, layersFor } from './exports';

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

  it('offers only the layers a format can carry', () => {
    expect(layersFor('rttm')).toEqual(['speaker']);
    expect(layersFor('srt')).toEqual(['transcript', 'label']);
    expect(layersFor('json')).toContain('event');
  });
});
