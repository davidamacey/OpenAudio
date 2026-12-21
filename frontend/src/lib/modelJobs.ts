/** How a model task is shown: the job in the reader's words, its icon and its colour. */
import type { ModelInfo } from '#lib/api/models.js';
import type { IconName } from '#lib/components/ui/iconRegistry.js';

// Which models do a job comes from the server.
export const JOBS: Record<ModelInfo['task'], { name: string; icon: IconName; tint: string }> = {
  enhance: {
    name: 'Noise removal',
    icon: 'wand-sparkles',
    tint: 'bg-speaker-1/15 text-speaker-1',
  },
  vad: { name: 'Finding speech', icon: 'audio-lines', tint: 'bg-speaker-2/15 text-speaker-2' },
  diarization: { name: 'Who spoke when', icon: 'users', tint: 'bg-speaker-3/15 text-speaker-3' },
  embedding: { name: 'Recognizing a voice', icon: 'mic', tint: 'bg-speaker-4/15 text-speaker-4' },
  events: { name: 'Naming sounds', icon: 'tags', tint: 'bg-speaker-5/15 text-speaker-5' },
  emotion: { name: 'Emotion', icon: 'volume-2', tint: 'bg-speaker-6/15 text-speaker-6' },
  transcription: {
    name: 'Words and timestamps',
    icon: 'pencil',
    tint: 'bg-speaker-7/15 text-speaker-7',
  },
  separation: {
    name: 'Extracting a sound',
    icon: 'scissors',
    tint: 'bg-speaker-8/15 text-speaker-8',
  },
  features: {
    name: 'Loudness and tempo',
    icon: 'sliders-horizontal',
    tint: 'bg-accent-soft text-accent-text',
  },
};

/** `org/name:variant` reads better as its name. */
export const shortName = (key: string) => key.split('/').pop()?.split(':')[0] ?? key;
