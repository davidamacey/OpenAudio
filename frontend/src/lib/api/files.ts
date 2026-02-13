import { get, post, put, del, uploadFile } from "./client";
import { snakeToCamel } from "$lib/utils/transform";

/**
 * Frontend representation of an audio file from the files API.
 * Matches backend AudioFileResponse fields after snake_case → camelCase conversion.
 */
export interface AudioFileItem {
  id: string;
  name: string;
  originalFilename: string;
  fileFormat: string;
  fileSize: number;
  duration: number | null;
  sampleRate: number | null;
  channels: number | null;
  collectionId: string | null;
  createdAt: string;
  updatedAt: string;
  metadata: Record<string, unknown> | null;
  isDuplicate?: boolean;
}

function toAudioFileItem(raw: Record<string, unknown>): AudioFileItem {
  const data = snakeToCamel(raw) as Record<string, unknown>;
  return {
    id: String(data.id ?? ""),
    name: String(data.name ?? ""),
    originalFilename: String(data.originalFilename ?? ""),
    fileFormat: String(data.fileFormat ?? ""),
    fileSize: Number(data.fileSize ?? 0),
    duration: data.duration != null ? Number(data.duration) : null,
    sampleRate: data.sampleRate != null ? Number(data.sampleRate) : null,
    channels: data.channels != null ? Number(data.channels) : null,
    collectionId: data.collectionId != null ? String(data.collectionId) : null,
    createdAt: String(data.createdAt ?? ""),
    updatedAt: String(data.updatedAt ?? ""),
    metadata: (data.metadata as Record<string, unknown>) ?? null,
    isDuplicate: Boolean(data.isDuplicate ?? false),
  };
}

export interface FileListParams {
  skip?: number;
  limit?: number;
  collectionId?: string;
  search?: string;
}

export async function listFiles(
  params?: FileListParams,
): Promise<AudioFileItem[]> {
  const searchParams = new URLSearchParams();

  if (params?.skip) searchParams.set("skip", String(params.skip));
  if (params?.limit) searchParams.set("limit", String(params.limit));
  if (params?.collectionId)
    searchParams.set("collection_id", params.collectionId);
  if (params?.search) searchParams.set("search", params.search);

  const query = searchParams.toString();
  const raw = await get<Record<string, unknown>[]>(
    `/files/${query ? `?${query}` : ""}`,
  );
  return raw.map(toAudioFileItem);
}

export async function getFile(fileId: string): Promise<AudioFileItem> {
  const raw = await get<Record<string, unknown>>(`/files/${fileId}`);
  return toAudioFileItem(raw);
}

/**
 * Get file with full analysis data (speakers, segments, events, VAD, emotions).
 * Returns raw camelCased response preserving all nested analysis fields.
 */
export async function getFileWithAnalysis(fileId: string): Promise<
  AudioFileItem & {
    speakers: Record<string, unknown>[];
    segments: Record<string, unknown>[];
    events: Record<string, unknown>[];
    vadSegments: Record<string, unknown>[];
    emotionSegments: Record<string, unknown>[];
  }
> {
  const raw = await get<Record<string, unknown>>(`/files/${fileId}`);
  const data = snakeToCamel(raw) as Record<string, unknown>;
  return {
    ...toAudioFileItem(raw),
    speakers: Array.isArray(data.speakers)
      ? (data.speakers as Record<string, unknown>[])
      : [],
    segments: Array.isArray(data.segments)
      ? (data.segments as Record<string, unknown>[])
      : [],
    events: Array.isArray(data.events)
      ? (data.events as Record<string, unknown>[])
      : [],
    vadSegments: Array.isArray(data.vadSegments)
      ? (data.vadSegments as Record<string, unknown>[])
      : [],
    emotionSegments: Array.isArray(data.emotionSegments)
      ? (data.emotionSegments as Record<string, unknown>[])
      : [],
  };
}

export async function uploadFiles(
  files: File[],
  collectionId?: string,
  onProgress?: (fileIndex: number, progress: number) => void,
): Promise<AudioFileItem[]> {
  const results: AudioFileItem[] = [];

  for (let i = 0; i < files.length; i++) {
    const file = files[i];

    // Upload file - backend computes imohash and checks for duplicates server-side
    const additionalData: Record<string, string> = {};
    if (collectionId) {
      additionalData.collection_id = collectionId;
    }

    const raw = await uploadFile<Record<string, unknown>>(
      "/files/",
      file,
      (progress) => onProgress?.(i, progress),
      additionalData,
    );
    results.push(toAudioFileItem(raw));
  }

  return results;
}

export async function deleteFile(fileId: string): Promise<void> {
  return del<void>(`/files/${fileId}`);
}

export async function updateFile(
  fileId: string,
  data: {
    name?: string;
    collection_id?: string | null;
    metadata?: Record<string, unknown>;
  },
): Promise<AudioFileItem> {
  const raw = await put<Record<string, unknown>>(`/files/${fileId}`, data);
  return toAudioFileItem(raw);
}

export async function getFileStreamUrl(fileId: string): Promise<string> {
  const response = await get<{ url: string; expires_in: number }>(
    `/files/${fileId}/stream-url`,
  );
  return response.url;
}

export async function getProcessingStatus(fileId: string): Promise<{
  file_id: string;
  pipeline_status: string;
  overall_progress: number;
  total_tasks: number;
  completed_tasks: number;
  failed_tasks: number;
  has_errors: boolean;
  tasks: Array<{
    id: string;
    type: string;
    type_label: string;
    status: string;
    progress: number;
    model: string;
    result_summary: string | null;
    created_at: string | null;
    started_at: string | null;
    completed_at: string | null;
    error: string | null;
  }>;
}> {
  return get(`/files/${fileId}/processing-status`);
}
