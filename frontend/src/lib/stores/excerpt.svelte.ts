/** Plays one stretch of any recording at a time, outside the workbench player. */
import { excerptUrl } from '#lib/api/recordings.js';
import type { Region } from '#lib/workbench/region.js';
import { limitsStore } from './limits.svelte';
import { toast } from './toast.svelte';

class ExcerptPlayer {
  /** The stretch that is playing; empty when silent. */
  playing = $state('');
  #audio: HTMLAudioElement | null = null;

  toggle(recordingId: string, range: Region): void {
    const url = this.#url(recordingId, range);
    const again = this.playing === url;
    this.stop();
    if (again) return;
    const audio = new Audio(url);
    audio.onended = () => this.stop();
    this.#audio = audio;
    this.playing = url;
    audio.play().catch(() => {
      if (this.#audio !== audio) return;
      this.stop();
      toast.error('That stretch of audio could not be played.');
    });
  }

  is(recordingId: string, range: Region): boolean {
    return this.playing === this.#url(recordingId, range);
  }

  stop(): void {
    this.#audio?.pause();
    this.#audio = null;
    this.playing = '';
  }

  #url(recordingId: string, { start, end }: Region): string {
    return excerptUrl(recordingId, {
      start,
      end: Math.min(end, start + limitsStore.current.max_excerpt_s),
    });
  }
}

export const excerptPlayer = new ExcerptPlayer();
