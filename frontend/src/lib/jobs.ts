import type { Job, JobKind, JobStatus } from './api/models';
import type { OfferedKind } from './offered';

const DONE: JobStatus[] = ['succeeded', 'failed', 'cancelled', 'skipped'];

export const isFinished = (status: JobStatus): boolean => DONE.includes(status);
export const canCancel = (status: JobStatus): boolean =>
  status === 'queued' || status === 'running';
export const canRetry = (status: JobStatus): boolean =>
  status === 'failed' || status === 'cancelled' || status === 'skipped';

/** A job's own recording, or one of the steps of a batch. Lists only return top-level jobs. */
export const concerns = (job: Pick<Job, 'recording_id' | 'steps'>, recordingId: string): boolean =>
  job.recording_id === recordingId || job.steps.some((s) => s.recording_id === recordingId);

export const STATUS_LOOK: Record<JobStatus, { chip: string; label: string }> = {
  queued: { chip: '', label: 'Queued' },
  running: { chip: 'chip-warn', label: 'Running' },
  cancelling: { chip: 'chip-warn', label: 'Cancelling' },
  succeeded: { chip: 'chip-success', label: 'Done' },
  failed: { chip: 'chip-danger', label: 'Failed' },
  cancelled: { chip: '', label: 'Cancelled' },
  skipped: { chip: '', label: 'Skipped' },
};

export const KIND_LABEL: Record<OfferedKind, string> = {
  ingest: 'Import',
  url_import: 'URL import',
  analyze: 'Analysis',
  vad: 'Speech detection',
  diarization: 'Speaker detection',
  events: 'Sound events',
  emotion: 'Emotion',
  transcription: 'Transcription',
  features: 'Measurements',
  enhance: 'Clean',
  separation: 'Extract',
  export: 'Export',
  cluster: 'Speaker grouping',
  align: 'Alignment',
  trim: 'Trim silence',
  split: 'Split at pauses',
  redact: 'Mute or bleep',
  batch: 'Batch',
  pipeline: 'Chat tool request',
  language: 'Language',
  quality: 'Quality score',
  embed: 'Search index',
  voice: 'Voice measurements',
  caption: 'Captions',
  fingerprint: 'Duplicate check',
  find_clip: 'Clip search',
  ask_audio: 'Answer from the audio',
  ask_text: 'Answer from the analysis',
};

const LABELS: Partial<Record<JobKind, string>> = KIND_LABEL;

/** A kind the screen does not offer, such as an old job's, still has a name. */
export const kindLabel = (kind: JobKind): string => LABELS[kind] ?? 'Job';

/** A chat tool's job says which operation it asked for. */
export function jobTitle(job: { kind: JobKind; params: Record<string, unknown> }): string {
  const operation = job.kind === 'pipeline' ? job.params.operation : undefined;
  if (typeof operation !== 'string') return kindLabel(job.kind);
  return `Chat request: ${operation}`;
}
