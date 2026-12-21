/** Switching between two recordings of the same moment without losing the place. */

export interface CompareSource {
  getCurrentTime(): number;
  getDuration(): number;
  isPlaying(): boolean;
  setTime(seconds: number): void;
  play(): Promise<void>;
  pause(): void;
}

export function switchSource(from: CompareSource, to: CompareSource): void {
  const at = from.getCurrentTime();
  const playing = from.isPlaying();
  from.pause();
  to.setTime(Math.min(at, to.getDuration()));
  if (playing) void to.play().catch(() => {});
}
