import { API_BASE, http, query } from './client';
import type {
  AnalysisStep,
  BatchOperation,
  CleanRequest,
  Derivation,
  IngestAccepted,
  IntegrityReport,
  Job,
  Measurement,
  Page,
  Peaks,
  QualityReport,
  Recording,
  RecordingStatus,
  RedactRequest,
  SeparateRequest,
  SplitRequest,
  TrimRequest,
} from './models';
import { toMs, type Region } from '../workbench/region';

export interface RecordingFilters {
  collection?: string;
  status?: RecordingStatus | '';
  derivation?: Derivation | '';
  q?: string;
  cursor?: string;
  limit?: number;
}

export const listRecordings = async (filters: RecordingFilters = {}): Promise<Page<Recording>> =>
  (await http.get('/recordings', { params: query(filters) })).data;

export const getRecording = async (id: string): Promise<Recording> =>
  (await http.get(`/recordings/${id}`)).data;

export const renameRecording = async (id: string, name: string): Promise<Recording> =>
  (await http.patch(`/recordings/${id}`, { name })).data;

export const deleteRecording = async (id: string): Promise<void> => {
  await http.delete(`/recordings/${id}`);
};

/** The recording's family: the original and everything derived from it. */
export const listVersions = async (id: string): Promise<Recording[]> =>
  (await http.get(`/recordings/${id}/versions`)).data;

export const getPeaks = async (id: string): Promise<Peaks> =>
  (await http.get(`/recordings/${id}/peaks`)).data;

/** Re-hashes the stored original and compares it with the hash taken at upload. */
export const verifyOriginal = async (id: string): Promise<IntegrityReport> =>
  (await http.post(`/recordings/${id}/verify`)).data;

export const audioUrl = (id: string): string =>
  `${API_BASE}/recordings/${id}/audio?variant=canonical`;

const bounds = (range: Region) => ({ start_s: toMs(range.start), end_s: toMs(range.end) });

/** A stretch of the recording as WAV, two minutes at most. */
export const excerptUrl = (id: string, range: Region): string => {
  const { start_s, end_s } = bounds(range);
  return `${API_BASE}/recordings/${id}/excerpt?start_s=${start_s}&end_s=${end_s}`;
};

/** Pitch, formants and voice figures of up to 30 seconds. */
export const getMeasure = async (id: string, range: Region): Promise<Measurement> =>
  (await http.get(`/recordings/${id}/measure`, { params: bounds(range) })).data;

/** The scores of a recording, and of the one it was made from. */
export const getQuality = async (id: string): Promise<QualityReport> =>
  (await http.get(`/recordings/${id}/quality`)).data;

export interface IngestOptions {
  collectionId?: string;
  /** Left out, the saved setting decides. */
  analyze?: boolean;
}

export async function uploadRecording(
  file: File,
  { collectionId, analyze }: IngestOptions = {},
  onProgress?: (fraction: number) => void
): Promise<IngestAccepted> {
  const form = new FormData();
  form.append('file', file);
  if (collectionId) form.append('collection_id', collectionId);
  if (analyze !== undefined) form.append('analyze', String(analyze));
  const res = await http.post('/recordings', form, {
    // A large upload takes as long as it takes.
    timeout: 0,
    onUploadProgress: (e) => e.total && onProgress?.(e.loaded / e.total),
  });
  return res.data;
}

export const importUrl = async (
  url: string,
  { collectionId, analyze }: IngestOptions = {}
): Promise<IngestAccepted> =>
  (await http.post('/recordings/import-url', { url, collection_id: collectionId, analyze })).data;

const work = async (path: string, body: object): Promise<Job> => (await http.post(path, body)).data;

export const analyze = (id: string, steps: AnalysisStep[]) =>
  work(`/recordings/${id}/analyze`, { steps });
export const clean = (id: string, body: CleanRequest) => work(`/recordings/${id}/clean`, body);
export const separate = (id: string, body: SeparateRequest) =>
  work(`/recordings/${id}/separate`, body);
export const trimSilence = (id: string, body: TrimRequest) => work(`/recordings/${id}/trim`, body);
export const splitAtPauses = (id: string, body: SplitRequest) =>
  work(`/recordings/${id}/split`, body);
export const redact = (id: string, body: RedactRequest) => work(`/recordings/${id}/redact`, body);
export const runBatch = (
  recordingIds: string[],
  operation: BatchOperation,
  params: object
): Promise<Job> => work('/batch', { recording_ids: recordingIds, operation, params });
