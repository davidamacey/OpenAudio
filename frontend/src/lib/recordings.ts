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
    (r.codec ?? r.container ?? '').toUpperCase(),
    r.sample_rate ? `${Number((r.sample_rate / 1000).toFixed(1))} kHz` : '',
    channels || '',
  ]
    .filter(Boolean)
    .join(' ');
}
