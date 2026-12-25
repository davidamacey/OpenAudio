/** How a model task is shown: the job in the reader's words, its icon and its colour. */
import type { ModelInfo } from '#lib/api/models.js';
import type { IconName } from '#lib/components/ui/iconRegistry.js';

// Which models do a job comes from the server.
interface ModelJob {
  name: string;
  icon: IconName;
  tint: string;
}

export const JOBS: Record<ModelInfo['task'], ModelJob> = {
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
  quality: { name: 'Speech quality', icon: 'gauge', tint: 'bg-speaker-2/15 text-speaker-2' },
  language: {
    name: 'Language per segment',
    icon: 'languages',
    tint: 'bg-layer-language/15 text-layer-language',
  },
  audio_embedding: {
    name: 'Search by description',
    icon: 'search',
    tint: 'bg-speaker-1/15 text-speaker-1',
  },
  captioning: {
    name: 'Captions and questions',
    icon: 'message-square-text',
    tint: 'bg-layer-caption/15 text-layer-caption',
  },
  fingerprint: {
    name: 'Duplicates and clip finding',
    icon: 'fingerprint-pattern',
    tint: 'bg-speaker-8/15 text-speaker-8',
  },
  voice: { name: 'Voice measurements', icon: 'activity', tint: 'bg-speaker-4/15 text-speaker-4' },
  sound_spans: {
    name: 'Finding a sound you name',
    icon: 'crosshair',
    tint: 'bg-speaker-5/15 text-speaker-5',
  },
  sound_quality: {
    name: 'Sound quality',
    icon: 'gauge',
    tint: 'bg-speaker-3/15 text-speaker-3',
  },
  noise: { name: 'Background noise', icon: 'volume-x', tint: 'bg-speaker-6/15 text-speaker-6' },
};

const BY_TASK: Partial<Record<ModelInfo['task'], ModelJob>> = JOBS;

/** Each model with its job; one whose task the screen does not offer is left out. */
export const withJobs = (models: ModelInfo[]) =>
  models.flatMap((model) => {
    const job = BY_TASK[model.task];
    return job ? [{ ...model, job }] : [];
  });

/** `org/name:variant` reads better as its name. */
export const shortName = (key: string) => key.split('/').pop()?.split(':')[0] ?? key;
