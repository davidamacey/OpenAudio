import { describe, expect, it } from 'vitest';
import { Comparison, levelOf, SILENT, turnDown, volumeOf, type CompareSource } from './compare';

class Fake implements CompareSource {
  time = 0;
  playing = false;
  volume = 1;
  rate = 1;
  seeks = 0;
  constructor(readonly duration = 100) {}
  getCurrentTime = () => this.time;
  getDuration = () => this.duration;
  isPlaying = () => this.playing;
  setTime = (t: number) => {
    this.time = t;
    this.seeks += 1;
  };
  setVolume = (volume: number) => void (this.volume = volume);
  setPlaybackRate = (rate: number) => void (this.rate = rate);
  play = async () => void (this.playing = true);
  pause = () => void (this.playing = false);
}

/** The original, and two results made of it from second 5 on. */
function three() {
  const [original, sound, rest] = [new Fake(100), new Fake(20), new Fake(20)];
  const comparison = new Comparison('sound');
  comparison.add('original', original, 5);
  comparison.add('sound', sound);
  comparison.add('rest', rest);
  return { comparison, original, sound, rest, all: [original, sound, rest] };
}

describe('switchSource', () => {
  it('carries the position and keeps playing', () => {
    const { comparison, original, sound, rest, all } = three();
    comparison.playPause();
    expect(all.map((s) => s.playing)).toEqual([true, true, true]);
    expect(all.map((s) => s.volume)).toEqual([SILENT, 1, SILENT]);
    [original.time, sound.time, rest.time] = [15, 10, 10];
    const seeks = all.map((s) => s.seeks);
    comparison.setVolume('original', 0.5);
    comparison.choose('original');
    expect(comparison.time).toBe(10);
    expect(all.map((s) => s.volume)).toEqual([0.5, SILENT, SILENT]);
    // Nothing stops, starts or seeks: that is what a gap would be.
    expect(all.map((s) => s.playing)).toEqual([true, true, true]);
    expect(all.map((s) => s.seeks)).toEqual(seeks);
  });

  it('stays paused when paused, and never seeks past the end', () => {
    const { comparison, original, all } = three();
    comparison.seek(50);
    expect(all.map((s) => s.time)).toEqual([25, 20, 20]);
    comparison.choose('original');
    expect(original.playing).toBe(false);
    expect(comparison.time).toBe(20);
  });
});

describe('Comparison', () => {
  it('keeps the silent ones with the audible one', () => {
    const { comparison, original, sound, rest } = three();
    comparison.playPause();
    [original.time, sound.time, rest.time] = [14.9, 10, 12];
    comparison.tick();
    expect(original.rate).toBeCloseTo(1.1);
    expect(rest.time).toBe(10);
    expect(sound.rate).toBe(1);
    original.time = 15;
    comparison.tick();
    expect(original.rate).toBe(1);
  });

  it('gives the one that becomes audible its own speed back', () => {
    const { comparison, original, sound } = three();
    comparison.playPause();
    [original.time, sound.time] = [14.9, 10];
    comparison.tick();
    comparison.choose('original');
    expect(original.rate).toBe(1);
  });

  it('stops all at the end of the shortest, and starts again from there', () => {
    const { comparison, original, all } = three();
    comparison.playPause();
    comparison.choose('original');
    original.time = 25.1;
    comparison.tick();
    expect(all.map((s) => s.playing)).toEqual([false, false, false]);
    comparison.playPause();
    expect(all.map((s) => s.time)).toEqual([5, 0, 0]);
  });
});

describe('loudness', () => {
  const peaks = (...values: number[]) => ({
    duration_s: values.length,
    peaks_per_second: 1,
    peaks: [values],
  });

  it('counts the sound and not its pauses', () => {
    expect(levelOf(peaks(0.1, 0.1, 0, 0.001, 0.1))).toBeCloseTo(-20);
    expect(levelOf(peaks(0, 0))).toBeNull();
  });

  it('looks only at the stretch that is compared', () => {
    expect(levelOf(peaks(1, 0.1, 0.1, 1), 1, 2)).toBeCloseTo(-20);
  });

  it('turns the louder ones down, never one up, and a silent one not at all', () => {
    expect(turnDown({ a: -10, b: -16, c: null })).toEqual({ a: 6, b: 0, c: 0 });
    expect(turnDown({ a: -10, b: -55 })).toEqual({ a: 20, b: 0 });
    expect(turnDown({ a: null })).toEqual({ a: 0 });
    expect(volumeOf(20)).toBeCloseTo(0.1);
  });
});
