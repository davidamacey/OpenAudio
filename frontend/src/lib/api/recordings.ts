import type * as api from './types';
import { inBatches } from './batches';
import { API_BASE, http, query } from './client';
import type {
  AnalysisStep,
  BatchOperation,
  CleanRequest,
  Derivation,
  IngestAccepted,
  IntegrityReport,
  Measure,
  Page,
  Peaks,
  RecordingQuality,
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
  (
    await http.get<api.PageRecording>('/recordings', {
      params: query(filters),
    })
  ).data;

export const getRecording = async (id: string): Promise<Recording> =>
  (await http.get<api.Recording>(`/recordings/${id}`)).data;

export const renameRecording = async (id: string, name: string): Promise<Recording> =>
  (await http.patch<api.Recording>(`/recordings/${id}`, { name } satisfies api.RecordingUpdate))
    .data;

export const deleteRecording = async (id: string): Promise<void> => {
  await http.delete(`/recordings/${id}`);
};

/** One request per `perRequest` ids; answers how many recordings were deleted. */
export const deleteRecordings = (ids: string[], perRequest: number): Promise<number> =>
  inBatches(ids, perRequest, async (run) => {
    const body = { ids: run } satisfies api.DeleteIds;
    return (await http.post<api.Count>('/recordings/bulk-delete', body)).data.count;
  });

/** The recording's family: the original and everything derived from it. */
export const listVersions = async (id: string): Promise<Recording[]> =>
  (await http.get<api.Recording[]>(`/recordings/${id}/versions`)).data;

export const getPeaks = async (id: string): Promise<Peaks> =>
  (await http.get<api.Peaks>(`/recordings/${id}/peaks`)).data;

const VERIFY_POLL_MS = 2000;
/** A check the server has dropped reads "pending" for ever, so the wait is bounded. */
const VERIFY_DEADLINE_MS = 10 * 60_000;

/** Queues a re-hash of the stored original against its upload hash and waits for the answer. */
export async function verifyOriginal(id: string, signal?: AbortSignal): Promise<IntegrityReport> {
  let check = (await http.post<api.IntegrityCheck>(`/recordings/${id}/verify`)).data;
  const deadline = Date.now() + VERIFY_DEADLINE_MS;
  while (check.status === 'pending') {
    if (Date.now() >= deadline) throw new Error('Verification did not finish.');
    await new Promise((resolve) => setTimeout(resolve, VERIFY_POLL_MS));
    signal?.throwIfAborted();
    const url = `/recordings/${id}/verify/${check.check_id}`;
    check = (await http.get<api.IntegrityCheck>(url, { signal })).data;
  }
  if (!check.report) throw new Error(check.error ?? 'Verification failed.');
  return check.report;
}

export const audioUrl = (id: string): string =>
  `${API_BASE}/recordings/${id}/audio?variant=canonical`;

const bounds = (range: Region) => ({ start_s: toMs(range.start), end_s: toMs(range.end) });

/** A stretch of the recording as WAV, two minutes at most. */
export const excerptUrl = (id: string, range: Region): string => {
  const { start_s, end_s } = bounds(range);
  return `${API_BASE}/recordings/${id}/excerpt?start_s=${start_s}&end_s=${end_s}`;
};

/** Pitch, formants and voice figures of up to 30 seconds. */
export const getMeasure = async (id: string, range: Region): Promise<Measure> =>
  (await http.get<api.Measure>(`/recordings/${id}/measure`, { params: bounds(range) })).data;

/** The scores of a recording, and of the one it was made from. */
export const getQuality = async (id: string): Promise<RecordingQuality> =>
  (await http.get<api.RecordingQuality>(`/recordings/${id}/quality`)).data;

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
  const res = await http.post<api.IngestAccepted>('/recordings', form, {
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
  (
    await http.post<api.IngestAccepted>('/recordings/import-url', {
      url,
      collection_id: collectionId,
      analyze,
    } satisfies api.UrlImport)
  ).data;

/** Every job route answers the queued job. */
const work = async <T>(path: string, body: object): Promise<T> =>
  (await http.post<T>(path, body)).data;

export const analyze = (id: string, steps: AnalysisStep[]) =>
  work<api.Job>(`/recordings/${id}/analyze`, {
    steps,
  } satisfies api.AnalyzeRequest);
export const clean = (id: string, body: CleanRequest) =>
  work<api.Job>(`/recordings/${id}/clean`, body);
export const separate = (id: string, body: SeparateRequest) =>
  work<api.Job>(`/recordings/${id}/separate`, body);
export const trimSilence = (id: string, body: TrimRequest) =>
  work<api.Job>(`/recordings/${id}/trim`, body);
export const splitAtPauses = (id: string, body: SplitRequest) =>
  work<api.Job>(`/recordings/${id}/split`, body);
export const redact = (id: string, body: RedactRequest) =>
  work<api.Job>(`/recordings/${id}/redact`, body);
export const runBatch = (
  recordingIds: string[],
  operation: BatchOperation,
  params: NonNullable<api.BatchRequest['params']>
) =>
  work<api.Job>('/batch', {
    recording_ids: recordingIds,
    operation,
    params,
  } satisfies api.BatchRequest);
