/**
 * The names the app uses for the API's shapes. Everything comes from `types.ts`, generated from
 * the backend's OpenAPI document (`npm run gen:api`), so a change there fails the type check here.
 */
import type * as api from './types';

export interface Page<T> {
  items: T[];
  next_cursor?: string | null;
}

export type {
  Annotation,
  AnnotationCreate,
  Appearance,
  AskEngine,
  AskRequest,
  CleanRequest,
  Collection,
  Derivation,
  EngineInfo,
  FindClipAccepted,
  ExportRequest,
  Identity,
  IngestAccepted,
  IntegrityReport,
  Job,
  JobKind,
  JobStatus,
  LabelClass,
  LabelImportResult,
  Layer,
  Matches,
  MatchKind,
  ModelInfo,
  Peaks,
  QualityReport,
  QualityScore,
  Question,
  Readiness,
  Recording,
  RecordingMatch,
  RecordingStatus,
  RedactRequest,
  ReviewItem,
  SearchItem,
  SimilarRequest,
  SearchResults,
  RecordingMatches,
  SeparateRequest,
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
export type Measurement = api.Measurement;
export type VoiceSummary = api.VoiceSummary;
