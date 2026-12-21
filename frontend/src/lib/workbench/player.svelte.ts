/** Playback state shared by the waveform, the lanes and the tabs. */
import { withBound, type Region } from './region';

/** What the waveform offers; absent until the audio is ready. */
export interface Engine {
  setTime(seconds: number): void;
  play(start?: number, end?: number): void;
  pause(): void;
  zoom(pxPerSecond: number): void;
}

export class Player {
  time = $state(0);
  duration = $state(0);
  playing = $state(false);
  ready = $state(false);
  failed = $state('');
  /** The range the person picked, the input of most actions. */
  region = $state.raw<Region | null>(null);
  /** The part of the timeline the waveform shows; the lanes mirror it. */
  view = $state.raw<Region>({ start: 0, end: 0 });
  #engine: Engine | null = null;

  attach(engine: Engine): () => void {
    this.#engine = engine;
    return () => {
      if (this.#engine === engine) this.#engine = null;
      this.ready = false;
      this.playing = false;
    };
  }

  seek(seconds: number): void {
    const to = Math.max(0, Math.min(this.duration, seconds));
    this.time = to;
    this.#engine?.setTime(to);
  }

  playPause(): void {
    if (this.playing) this.#engine?.pause();
    else this.#engine?.play();
  }

  playRange(range: Region): void {
    this.#engine?.play(range.start, range.end);
  }

  zoom(pxPerSecond: number): void {
    this.#engine?.zoom(pxPerSecond);
  }

  setBound(side: keyof Region): void {
    this.region = withBound(this.region, side, this.time, this.duration);
  }
}
