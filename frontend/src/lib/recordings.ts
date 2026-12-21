import type { Derivation, Recording } from './api/models';

export const DERIVATION_LABEL: Record<Derivation, string> = {
  original: 'Original',
  cleaned: 'Cleaned',
  stem: 'Extracted',
  residual: 'Residual',
  excerpt: 'Excerpt',
  trimmed: 'Trimmed',
  redacted: 'Redacted',
};

/** `FLAC 48 kHz stereo`, leaving out what is unknown. */
export function formatLine(
  r: Pick<Recording, 'codec' | 'container' | 'sample_rate' | 'channels'>
): string {
  const channels =
    r.channels === 1 ? 'mono' : r.channels === 2 ? 'stereo' : r.channels && `${r.channels} ch`;
  return [
    // ffprobe names every PCM layout separately (`pcm_s16le`, `pcm_f32le`).
    (r.codec?.startsWith('pcm_') ? 'PCM' : (r.codec ?? r.container ?? '')).toUpperCase(),
    r.sample_rate ? `${Number((r.sample_rate / 1000).toFixed(1))} kHz` : '',
    channels || '',
  ]
    .filter(Boolean)
    .join(' ');
}

/** Every recording made from `id`, directly or not, nearest first. */
export function descendants<T extends Pick<Recording, 'id' | 'parent_id'>>(
  tree: T[],
  id: string
): T[] {
  const found: T[] = [];
  const queue = [id];
  for (const parent of queue) {
    for (const r of tree.filter((v) => v.parent_id === parent)) {
      found.push(r);
      queue.push(r.id);
    }
  }
  return found;
}
