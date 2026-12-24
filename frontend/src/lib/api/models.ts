/**
 * The names the app uses for the API's shapes. Everything comes from `types.ts`, generated from
 * the backend's OpenAPI document (`npm run gen:api`), so a change there fails the type check here.
 */
import type * as api from './types';

/** Every list answer has the generated page shape; only the item differs. */
export type Page<T> = Omit<api.PageRecording, 'items'> & { items: T[] };

export type {
  Annotation,
  AnnotationCreate,
  Appearance,
  AskEngine,
  AskRequest,
  CleanRequest,
  ClipRange,
  Collection,
  Derivation,
  EventPreview,
  EventScores,
  AskEngineInfo,
  EngineInfo,
  ExportRequest,
  Identity,
  IngestAccepted,
  IntegrityReport,
  Job,
  JobKind,
  JobStatus,
  JobStep,
  LabelClass,
  LabelImportResult,
  Layer,
  Limits,
  MadeBy,
  Matches,
  MatchKind,
  ModelInfo,
  Peaks,
  RecordingQuality,
  QualityScore,
  Question,
  Readiness,
  Recording,
  RecordingMatch,
  RecordingStatus,
  RedactRequest,
  ReviewItem,
  SearchHit,
  SimilarRequest,
  SearchResults,
  RecordingMatches,
  SoundTools,
  Source,
  Speaker,
  SpeakerUpdate,
  SplitRequest,
  SystemInfo,
  TranscriptSegment,
  TrimRequest,
  Word,
} from './types';

/** The fields the app edits. `null` clears a link; the times and layer are never null. */
export type AnnotationPatch = Partial<
  Pick<
    api.Annotation,
    'layer' | 'start_s' | 'end_s' | 'label' | 'label_class_id' | 'speaker_id' | 'attrs'
  >
>;
/** Clean settings with both values chosen. */
export type CleanSettings = Required<api.CleanRequest>;
export type Preset = NonNullable<api.SeparateRequest['preset']>;
/** What an engine may serve (`SoundTools`); the request's own type leaves out what none did yet. */
export type FindSpans = api.SeparationTool['find_spans'][number];
export type Separation = Omit<api.SeparateRequest, 'find_spans'> & { find_spans: FindSpans };
export type AnnotationSet = api.BulkSet;
export type LabelClassInput = api.LabelClassCreate;
export type JobOutput = api.Output;
export type ModelState = api.ModelInfo['state'];
export type Settings = api.AnalysisSettings;
export type AnalysisStep = api.AnalyzeRequest['steps'][number];
export type BatchOperation = api.BatchRequest['operation'];
export type ExportKind = api.ExportRequest['kind'];
export type ExportFormat = api.ExportRequest['format'];
export type ImportFormat = api.BodyImportLabelsApiV1RecordingsRecordingIdLabelsImportPost['format'];
export type AlignMethod = NonNullable<api.AlignRequest['method']>;
export type Measure = api.Measure;
export type VoiceSummary = api.VoiceSummary;
