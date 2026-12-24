/**
 * Hearing several recordings of the same moment, one at a time. All of them play together and only
 * one is audible, so a switch is a change of volumes and has no gap.
 */
import type { Peaks } from '../api/models';

export interface CompareSource {
  getCurrentTime(): number;
  getDuration(): number;
  isPlaying(): boolean;
  setTime(seconds: number): void;
  setVolume(volume: number): void;
  setPlaybackRate(rate: number): void;
  play(): Promise<void>;
  pause(): void;
}

interface Track {
  source: CompareSource;
  /** Where the compared stretch starts in this recording. */
  offset: number;
  volume: number;
}

/** A silent one this far off jumps; one nearer catches up by playing a little faster or slower. */
const JUMP_S = 0.5;
const TOGETHER_S = 0.015;
/**
 * Inaudible (-80 dB), and not zero: Chrome plays a muted element without the sound card, and moving it
 * to the card at the first switch is heard as a gap.
 */
export const SILENT = 1e-4;

export class Comparison {
  #tracks = new Map<string, Track>();
  #active: string;

  constructor(active: string) {
    this.#active = active;
  }

  add(id: string, source: CompareSource, offset = 0): void {
    this.#tracks.set(id, { source, offset, volume: 1 });
    this.#mix();
    source.setTime(offset);
  }

  remove(id: string): void {
    this.#tracks.delete(id);
  }

  /** Seconds that every recording has. */
  get length(): number {
    const lengths = [...this.#tracks.values()].map((t) => t.source.getDuration() - t.offset);
    return lengths.length ? Math.max(0, Math.min(...lengths)) : 0;
  }

  get time(): number {
    const track = this.#tracks.get(this.#active);
    return track ? Math.max(0, track.source.getCurrentTime() - track.offset) : 0;
  }

  choose(id: string): void {
    const next = this.#tracks.get(id);
    if (!next || id === this.#active) return;
    this.#follow(next, this.time);
    next.source.setPlaybackRate(1);
    this.#active = id;
    this.#mix();
  }

  /** How loud this one is while it is heard, 0 to 1. */
  setVolume(id: string, volume: number): void {
    const track = this.#tracks.get(id);
    if (track) track.volume = volume;
    this.#mix();
  }

  seek(seconds: number): void {
    const to = Math.max(0, Math.min(this.length, seconds));
    for (const { source, offset } of this.#tracks.values()) source.setTime(to + offset);
  }

  playPause(): void {
    if (this.#tracks.get(this.#active)?.source.isPlaying()) return this.pause();
    this.seek(this.time >= this.length - TOGETHER_S ? 0 : this.time);
    for (const { source } of this.#tracks.values()) void source.play().catch(() => {});
  }

  pause(): void {
    for (const { source } of this.#tracks.values()) source.pause();
  }

  /** Call it as the audible one goes on: the silent ones stay with it, and all stop at the end. */
  tick(): void {
    const active = this.#tracks.get(this.#active);
    if (!active?.source.isPlaying()) return;
    if (this.time >= this.length) return this.pause();
    for (const track of this.#tracks.values()) {
      if (track !== active) this.#follow(track, this.time);
    }
  }

  #mix(): void {
    for (const [id, { source, volume }] of this.#tracks) {
      source.setVolume(id === this.#active ? volume : SILENT);
    }
  }

  #follow({ source, offset }: Track, time: number): void {
    const behind = time + offset - source.getCurrentTime();
    if (Math.abs(behind) > JUMP_S) source.setTime(time + offset);
    else source.setPlaybackRate(Math.abs(behind) > TOGETHER_S ? 1 + behind : 1);
  }
}

// --- loudness ---------------------------------------------------------------------------------------

const db = (power: number) => 10 * Math.log10(power);
/** What is this far below the average of the rest is a pause and does not count (as in EBU R 128). */
const PAUSE_DB = 10;
const SILENCE = 1e-6; // -60 dB
/** More than this is no difference in loudness: one of them has next to nothing in it. */
const MOST_DB = 20;

/** About how loud a stretch is, in dB, from the drawn waveform; null when it is silent. */
export function levelOf(peaks: Peaks, start = 0, length = Infinity): number | null {
  const pps = peaks.peaks_per_second;
  const powers = (peaks.peaks[0] ?? [])
    .slice(Math.floor(start * pps), Math.ceil((start + length) * pps))
    .map((p) => p * p)
    .filter((p) => p > SILENCE);
  const mean = (of: number[]) => of.reduce((sum, p) => sum + p, 0) / of.length;
  if (!powers.length) return null;
  const gate = mean(powers) / 10 ** (PAUSE_DB / 10);
  return db(mean(powers.filter((p) => p >= gate)));
}

/** How far to turn each one down, in dB, so that all sound as loud as the quietest. */
export function turnDown(levels: Record<string, number | null>): Record<string, number> {
  const known = Object.values(levels).filter((l) => l !== null);
  const quietest = Math.min(...known);
  return Object.fromEntries(
    Object.entries(levels).map(([id, level]) => [
      id,
      level === null ? 0 : Math.min(MOST_DB, level - quietest),
    ])
  );
}

export const volumeOf = (down: number): number => 10 ** (-down / 20);
