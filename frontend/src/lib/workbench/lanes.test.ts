import { describe, expect, it } from 'vitest';
import type { Layer } from '#lib/api/models.js';
import { annotation, speaker } from '#lib/test/fixtures.js';
import { buildLanes } from './lanes';

describe('buildLanes', () => {
  it('always offers the label lane, even with nothing in it', () => {
    expect(buildLanes([], [], []).map((l) => l.key)).toEqual(['label']);
  });

  it('gives each speaker a lane named as the speaker is', () => {
    const lanes = buildLanes(
      [
        annotation('1', { layer: 'speaker', speaker_id: 'b' }),
        annotation('2', { layer: 'speaker', speaker_id: 'a' }),
        annotation('3', { layer: 'event', label: 'Music' }),
      ],
      [speaker('a', { display_name: 'Ana' }), speaker('b', { local_label: 'SPEAKER_01' })],
      []
    );
    expect(lanes.map((l) => l.title)).toEqual(['My labels', 'Ana', 'Speaker 2', 'Sound events']);
  });

  it('stacks overlapping regions on separate rows', () => {
    const [lane] = buildLanes(
      [
        annotation('1', { start_s: 0, end_s: 3 }),
        annotation('2', { start_s: 1, end_s: 2 }),
        annotation('3', { start_s: 3, end_s: 4 }),
      ],
      [],
      []
    );
    expect(lane.rows).toBe(2);
    expect(lane.items.map((i) => i.row)).toEqual([0, 1, 0]);
  });

  it('marks a lane with marks of a model that are approximate', () => {
    const event = { layer: 'event', label: 'Dog', approximate: true } as const;
    const marked = (over: object) =>
      buildLanes([annotation('1', { ...event, source: 'model', ...over })], [], [])[1].approximate;
    expect(marked({})).toBe(true);
    expect(marked({ approximate: false })).toBe(false);
    // A person looked at it and changed it.
    expect(marked({ source: 'model_edited' })).toBe(false);
  });

  it('names languages and shows captions', () => {
    const lanes = buildLanes(
      [
        annotation('1', { layer: 'caption', label: 'A dog barks.' }),
        annotation('2', { layer: 'language', label: 'de' }),
      ],
      [],
      []
    );
    expect(lanes.map((l) => [l.title, l.items[0]?.text])).toEqual([
      ['My labels', undefined],
      ['Language', 'German'],
      ['Captions', 'A dog barks.'],
    ]);
  });

  it('skips a layer it does not know', () => {
    const lanes = buildLanes([annotation('1', { layer: 'hologram' as Layer })], [], []);
    expect(lanes.map((l) => [l.key, l.items.length])).toEqual([['label', 0]]);
  });
});
