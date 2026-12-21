import { describe, expect, it, vi } from 'vitest';
import { switchSource, type CompareSource } from './compare';

const source = (at: number, playing: boolean, duration = 100) => ({
  getCurrentTime: () => at,
  getDuration: () => duration,
  isPlaying: () => playing,
  setTime: vi.fn(),
  play: vi.fn(async () => {}),
  pause: vi.fn(),
});

describe('switchSource', () => {
  it('carries the position and keeps playing', () => {
    const from = source(12.5, true);
    const to = source(0, false);
    switchSource(from as CompareSource, to as CompareSource);
    expect(from.pause).toHaveBeenCalled();
    expect(to.setTime).toHaveBeenCalledWith(12.5);
    expect(to.play).toHaveBeenCalled();
  });

  it('stays paused when paused, and never seeks past the end', () => {
    const to = source(0, false, 10);
    switchSource(source(12.5, false) as CompareSource, to as CompareSource);
    expect(to.setTime).toHaveBeenCalledWith(10);
    expect(to.play).not.toHaveBeenCalled();
  });
});
