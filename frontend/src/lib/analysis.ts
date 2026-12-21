import type { AnalysisStep } from './api/models';

interface Step {
  value: AnalysisStep;
  label: string;
  hint: string;
  /** Left out of a full analysis: it has to be asked for. */
  optional?: boolean;
}

export const STEPS: Step[] = [
  { value: 'vad', label: 'Speech detection', hint: 'Where somebody is speaking' },
  { value: 'diarization', label: 'Speakers', hint: 'Who speaks when, and overlaps' },
  { value: 'transcription', label: 'Transcript', hint: 'Words with times' },
  { value: 'events', label: 'Sound events', hint: 'Music, applause, animals, traffic and more' },
  { value: 'emotion', label: 'Emotion', hint: 'Per speech segment' },
  { value: 'features', label: 'Measurements', hint: 'Loudness, peak, tempo and key' },
  { value: 'quality', label: 'Quality score', hint: 'How clear the speech and sound are' },
  { value: 'embed', label: 'Search by description', hint: 'Lets Search find this recording' },
  { value: 'fingerprint', label: 'Duplicates', hint: 'Copies and shared stretches' },
  { value: 'language', label: 'Language', hint: 'Which language each part is in', optional: true },
  {
    value: 'voice',
    label: 'Voice measurements',
    hint: 'Pitch, formants and clarity per speaker',
    optional: true,
  },
  {
    value: 'synthetic',
    label: 'Synthetic voice hint',
    hint: 'Voices that may be generated',
    optional: true,
  },
  {
    value: 'caption',
    label: 'Captions',
    hint: 'A sentence about what is heard',
    optional: true,
  },
];

export const ALL_STEPS = STEPS.filter((s) => !s.optional).map((s) => s.value);
