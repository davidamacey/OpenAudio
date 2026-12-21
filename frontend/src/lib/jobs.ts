import type { Job, JobKind, JobStatus } from './api/models';

const DONE: JobStatus[] = ['succeeded', 'failed', 'cancelled', 'skipped'];

export const isFinished = (status: JobStatus): boolean => DONE.includes(status);
export const canCancel = (status: JobStatus): boolean =>
  status === 'queued' || status === 'running';
export const canRetry = (status: JobStatus): boolean =>
  status === 'failed' || status === 'cancelled' || status === 'skipped';

export const STATUS_LOOK: Record<JobStatus, { chip: string; label: string }> = {
  queued: { chip: '', label: 'Queued' },
  running: { chip: 'chip-warn', label: 'Running' },
  cancelling: { chip: 'chip-warn', label: 'Cancelling' },
  succeeded: { chip: 'chip-success', label: 'Done' },
  failed: { chip: 'chip-danger', label: 'Failed' },
  cancelled: { chip: '', label: 'Cancelled' },
  skipped: { chip: '', label: 'Skipped' },
};

export const KIND_LABEL: Record<JobKind, string> = {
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
  label_import: 'Label import',
  cluster: 'Speaker grouping',
  align: 'Alignment',
  trim: 'Trim silence',
  split: 'Split at pauses',
  redact: 'Mute or bleep',
  batch: 'Batch',
};
