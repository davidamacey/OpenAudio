/** How the voice figures are named and explained, for the overlay and the Measure tab. */
import type { VoiceSummary } from './api/models';

export const TRACKS = [
  { key: 'f0', label: 'Pitch', color: 'text-speaker-6' },
  { key: 'f1', label: 'F1', color: 'text-fg-1' },
  { key: 'f2', label: 'F2', color: 'text-speaker-2' },
  { key: 'f3', label: 'F3', color: 'text-speaker-3' },
] as const;

export interface VoiceMeasure {
  key: keyof VoiceSummary;
  label: string;
  /** One plain line saying what the figure means. */
  meaning: string;
  unit: 'Hz' | 'dB' | '%' | 'share';
}

export const MEASURES: VoiceMeasure[] = [
  { key: 'f0_median_hz', label: 'Pitch', meaning: 'How high the voice usually is', unit: 'Hz' },
  { key: 'f0_min_hz', label: 'Lowest pitch', meaning: 'The bottom of the range used', unit: 'Hz' },
  { key: 'f0_max_hz', label: 'Highest pitch', meaning: 'The top of the range used', unit: 'Hz' },
  { key: 'f1_hz', label: 'Formant 1', meaning: 'Rises as the mouth opens', unit: 'Hz' },
  { key: 'f2_hz', label: 'Formant 2', meaning: 'Rises as the tongue moves forward', unit: 'Hz' },
  { key: 'f3_hz', label: 'Formant 3', meaning: 'Part of what makes a voice its own', unit: 'Hz' },
  {
    key: 'hnr_db',
    label: 'Clarity',
    meaning: 'Higher is a cleaner, less breathy tone',
    unit: 'dB',
  },
  { key: 'jitter_pct', label: 'Jitter', meaning: 'How much the pitch wavers', unit: '%' },
  { key: 'shimmer_pct', label: 'Shimmer', meaning: 'How much the loudness wavers', unit: '%' },
  {
    key: 'voiced_fraction',
    label: 'Voiced',
    meaning: 'Share of the time with a tone in the voice',
    unit: 'share',
  },
];

export function formatMeasure(
  value: number | null | undefined,
  unit: VoiceMeasure['unit']
): string {
  if (value == null) return 'none';
  if (unit === 'share') return `${Math.round(value * 100)}%`;
  if (unit === 'Hz') return `${Math.round(value)} Hz`;
  return unit === '%' ? `${value.toFixed(1)}%` : `${value.toFixed(1)} dB`;
}
