/**
 * Every API shape the app uses, in one place. Names follow the revival plan, sections 3.2 and 3.5
 * (docs/design/revival_plan.md) and the backend's enums.
 */

export interface Page<T> {
  items: T[];
  next_cursor: string | null;
}

export type Derivation =
  'original' | 'cleaned' | 'stem' | 'residual' | 'excerpt' | 'trimmed' | 'redacted';
export type RecordingStatus = 'ingesting' | 'ready' | 'failed';

export interface Recording {
  id: string;
  parent_id: string | null;
  derivation: Derivation;
  name: string;
  original_filename: string | null;
  origin: 'upload' | 'url' | 'import' | 'derived';
  status: RecordingStatus;
  error: string | null;
  container: string | null;
  codec: string | null;
  duration_s: number | null;
  sample_rate: number | null;
  channels: number | null;
  size_bytes: number | null;
  created_at: string;
}

export interface Peaks {
  peaks: number[][];
  duration_s: number;
}

export type JobKind =
  | 'ingest'
  | 'url_import'
  | 'analyze'
  | 'vad'
  | 'diarization'
  | 'events'
  | 'emotion'
  | 'transcription'
  | 'features'
  | 'enhance'
  | 'separation'
  | 'export'
  | 'label_import'
  | 'cluster'
  | 'align'
  | 'trim'
  | 'split'
  | 'redact'
  | 'batch';

export type JobStatus =
  'queued' | 'running' | 'cancelling' | 'succeeded' | 'failed' | 'cancelled' | 'skipped';

export interface JobOutput {
  id: string;
  kind: 'audio' | 'labels' | 'archive' | 'report';
  name: string;
  format: string;
  media_type: string;
  size_bytes: number;
  recording_id: string | null;
}

export interface Job {
  id: string;
  kind: JobKind;
  status: JobStatus;
  /** 0 to 1. */
  progress: number;
  recording_id: string | null;
  collection_id: string | null;
  summary: string | null;
  error: string | null;
  params: Record<string, unknown>;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  outputs: JobOutput[];
}

export type Layer = 'speech' | 'speaker' | 'overlap' | 'event' | 'emotion' | 'transcript' | 'label';
export type Source = 'model' | 'model_edited' | 'human';

export interface Word {
  idx: number;
  start_s: number;
  end_s: number;
  word: string;
  confidence: number | null;
  speaker_id: string | null;
}

export interface Annotation {
  id: string;
  recording_id: string;
  layer: Layer;
  source: Source;
  start_s: number;
  end_s: number;
  label: string | null;
  label_class_id: string | null;
  speaker_id: string | null;
  confidence: number | null;
  /** Transcript segments only. */
  words?: Word[] | null;
}

export interface AnnotationCreate {
  layer: Layer;
  start_s: number;
  end_s: number;
  label?: string | null;
  label_class_id?: string | null;
  speaker_id?: string | null;
}

export type AnnotationPatch = Partial<AnnotationCreate>;

export interface AnnotationSet {
  label?: string | null;
  label_class_id?: string | null;
  speaker_id?: string | null;
  layer?: Layer;
}

export interface LabelClass {
  id: string;
  name: string;
  description: string | null;
  color_index: number;
  hotkey: string | null;
}

export type LabelClassInput = Omit<LabelClass, 'id'>;

export interface Speaker {
  id: string;
  recording_id: string;
  local_label: string;
  display_name: string | null;
  identity_id: string | null;
  speech_s: number;
  segment_count: number;
}

export interface SpeakerMatch {
  identity_id: string;
  name: string;
  score: number;
}

export interface Identity {
  id: string;
  name: string;
  notes: string | null;
  verified: boolean;
  created_at: string;
}

export interface Appearance {
  recording_id: string;
  recording_name: string;
  speaker_id: string;
  speech_s: number;
}

export interface Collection {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  recording_count?: number;
}

export type ModelState = 'absent' | 'idle' | 'loading' | 'loaded';

export interface ModelInfo {
  key: string;
  task: string;
  revision: string;
  state: ModelState;
  vram_gb: number | null;
  licence: string | null;
}

export interface SystemInfo {
  gpu: { name: string; vram_used_gb: number; vram_total_gb: number } | null;
  workers: { name: string; queues: string[] }[];
  disk_free_bytes: number | null;
}

export interface Health {
  status: 'ok' | 'degraded';
  checks: Record<string, boolean>;
}

export type AnalysisStep =
  'vad' | 'diarization' | 'events' | 'emotion' | 'transcription' | 'features';

export interface Settings {
  analysis_steps: AnalysisStep[];
  language: string | null;
  analyze_on_upload: boolean;
}

export interface CleanRequest {
  strength: number;
  normalize_lufs: number | null;
}

export interface SeparateRequest {
  prompt: string;
  start_s?: number;
  end_s?: number;
  size: 'small' | 'base';
  keep_residual: boolean;
}

export interface TrimRequest {
  min_silence_s: number;
}

export interface SplitRequest {
  min_pause_s: number;
}

export interface RedactRequest {
  regions: { start_s: number; end_s: number }[];
  mode: 'mute' | 'bleep';
}

export type BatchOperation = 'clean' | 'analyze';

export type ExportKind = 'labels' | 'audio' | 'stems' | 'speaker_clips' | 'collection';
export type ExportFormat =
  | 'rttm'
  | 'audacity'
  | 'csv'
  | 'json'
  | 'srt'
  | 'vtt'
  | 'textgrid'
  | 'wav'
  | 'flac'
  | 'mp3'
  | 'zip';

export interface ExportRequest {
  recording_ids: string[];
  kind: ExportKind;
  format: ExportFormat;
  layers?: Layer[];
  start_s?: number;
  end_s?: number;
  speaker_ids?: string[];
}

export type ImportFormat = 'rttm' | 'audacity' | 'csv' | 'json';
