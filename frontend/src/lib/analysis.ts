import type { AnalysisStep } from './api/models';

export const STEPS: { value: AnalysisStep; label: string; hint: string }[] = [
  { value: 'vad', label: 'Speech detection', hint: 'Where somebody is speaking' },
  { value: 'diarization', label: 'Speakers', hint: 'Who speaks when, and overlaps' },
  { value: 'transcription', label: 'Transcript', hint: 'Words with times' },
  { value: 'events', label: 'Sound events', hint: 'Music, applause, animals, traffic and more' },
  { value: 'emotion', label: 'Emotion', hint: 'Per speech segment' },
  { value: 'features', label: 'Measurements', hint: 'Loudness, peak, tempo and key' },
];

export const ALL_STEPS = STEPS.map((s) => s.value);
