import { describe, expect, it } from 'vitest';
import { hzToY, spectrogramRange, trackPath } from './measure';

describe('hzToY', () => {
  it('puts 0 Hz at the bottom and the top frequency at the top, on both scales', () => {
    for (const scale of ['mel', 'linear'] as const) {
      expect(hzToY(0, scale, 200)).toBe(200);
      expect(hzToY(8000, scale, 200)).toBe(0);
    }
  });

  it('follows the scale of the spectrogram', () => {
    expect(hzToY(4000, 'linear', 200)).toBe(100);
    // 1000 Hz is 999.99 of 2840.02 mel.
    expect(hzToY(1000, 'mel', 200)).toBeCloseTo(129.58, 1);
  });

  it('keeps what lies above the top inside the picture', () => {
    expect(hzToY(12_000, 'mel', 200)).toBe(0);
  });
});

describe('spectrogramRange', () => {
  const view = { start: 0, end: 600 };

  it('takes the picked range over the view', () => {
    expect(spectrogramRange({ start: 5, end: 9 }, view, 0, 120)).toEqual({ start: 5, end: 9 });
  });

  it('never asks for more than two minutes', () => {
    expect(spectrogramRange({ start: 10, end: 400 }, view, 0, 120)).toEqual({
      start: 10,
      end: 130,
    });
    expect(spectrogramRange(null, view, 0, 120)).toEqual({ start: 0, end: 120 });
  });

  it('keeps the playhead inside a long view, without leaving the view', () => {
    expect(spectrogramRange(null, view, 300, 120)).toEqual({ start: 240, end: 360 });
    expect(spectrogramRange(null, view, 590, 120)).toEqual({ start: 480, end: 600 });
  });
});

describe('trackPath', () => {
  const y = (hz: number) => hz / 10;

  it('breaks the line where there is no voice', () => {
    expect(trackPath([100, 110, null, 0, 120], 0.5, y)).toBe('M0 10L0.5 11M2 12h0');
  });

  it('draws separate dots for formants', () => {
    expect(trackPath([500, 510], 0.5, y, true)).toBe('M0 50h0M0.5 51h0');
  });
});
