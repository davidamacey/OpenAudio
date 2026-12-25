import type { AnalysisStep } from './api/models';

interface Step {
  value: AnalysisStep;
  label: string;
  hint: string;
  /** Left out of a full analysis: it has to be asked for. */
  optional?: boolean;
}

/** One entry per backend step, in the order they are offered; a new step fails the type check. */
const BY_STEP = {
  vad: { label: 'Speech detection', hint: 'Where somebody is speaking' },
  diarization: { label: 'Speakers', hint: 'Who speaks when, and overlaps' },
  transcription: { label: 'Transcript', hint: 'Words with times' },
  events: { label: 'Sound events', hint: 'Music, applause, animals, traffic and more' },
  emotion: {
    label: 'Emotion',
    hint: 'Experimental: a guess per speech turn, often wrong or unclear',
  },
  features: { label: 'Measurements', hint: 'Loudness, peak, tempo and key' },
  quality: { label: 'Speech quality', hint: 'How clean the speech sounds, from 1 to 5' },
  embed: { label: 'Search by description', hint: 'Lets Search find this recording' },
  fingerprint: { label: 'Duplicates', hint: 'Copies and shared stretches' },
  noise: {
    label: 'Background noise',
    hint: 'How far speech is above it, and loud sounds',
    optional: true,
  },
  sound_quality: {
    label: 'Sound quality',
    hint: 'A model rates enjoyment, usefulness, complexity and production quality',
    optional: true,
  },
  language: { label: 'Language', hint: 'Which language each part is in', optional: true },
  voice: {
    label: 'Voice measurements',
    hint: 'Pitch, formants and clarity per speaker',
    optional: true,
  },
  caption: {
    label: 'Captions',
    hint: 'A sentence about what is heard',
    optional: true,
  },
} satisfies Record<AnalysisStep, Omit<Step, 'value'>>;

export const STEPS: Step[] = (Object.keys(BY_STEP) as AnalysisStep[]).map((value) => ({
  value,
  ...BY_STEP[value],
}));

export const ALL_STEPS = STEPS.filter((s) => !s.optional).map((s) => s.value);

export const offeredSteps = (steps: AnalysisStep[]): AnalysisStep[] =>
  steps.filter((step) => Object.hasOwn(BY_STEP, step));
