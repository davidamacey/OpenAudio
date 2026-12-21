import type { Speaker } from './api/models';

/** The name a speaker shows everywhere: the given one, else `Speaker 1` from `SPEAKER_00`. */
export function speakerName(speaker: Speaker | undefined): string {
  if (!speaker) return 'No speaker';
  if (speaker.display_name) return speaker.display_name;
  const n = /(\d+)$/.exec(speaker.local_label);
  return n ? `Speaker ${Number(n[1]) + 1}` : speaker.local_label;
}

/** The CSS colour of the speaker or label class at `index`; there are eight. */
export const paletteColor = (index: number): string =>
  `var(--color-speaker-${(((index % 8) + 8) % 8) + 1})`;
