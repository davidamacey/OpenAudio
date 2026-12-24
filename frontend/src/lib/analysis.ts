import type { AnalysisStep } from './api/models';
import type { OfferedStep } from './offered';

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
  emotion: { label: 'Emotion', hint: 'Per speech segment' },
  features: { label: 'Measurements', hint: 'Loudness, peak, tempo and key' },
  quality: { label: 'Quality score', hint: 'How clear the speech and sound are' },
  embed: { label: 'Search by description', hint: 'Lets Search find this recording' },
  fingerprint: { label: 'Duplicates', hint: 'Copies and shared stretches' },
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
} satisfies Record<OfferedStep, Omit<Step, 'value'>>;

export const STEPS: Step[] = (Object.keys(BY_STEP) as OfferedStep[]).map((value) => ({
  value,
  ...BY_STEP[value],
}));

export const ALL_STEPS = STEPS.filter((s) => !s.optional).map((s) => s.value);

export const offeredSteps = (steps: AnalysisStep[]): AnalysisStep[] =>
  steps.filter((step) => Object.hasOwn(BY_STEP, step));
