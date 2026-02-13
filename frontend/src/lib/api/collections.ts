import { get, post, put, del, uploadFile } from "./client";
import { uploadFiles } from "./files";
import { snakeToCamel } from "$lib/utils/transform";
import type {
  Collection,
  CollectionCreateRequest,
  CollectionUpdateRequest,
  AudioFile,
  AudioEvent,
  VadSegmentData,
  EmotionSegmentData,
  FileUploadResponse,
  TrackAlignment,
} from "$lib/types/collection";

/**
 * Transform a backend collection response into the frontend Collection type.
 * Provides sensible defaults for fields the backend doesn't return.
 */
function toCollection(raw: Record<string, unknown>): Collection {
  const data = snakeToCamel(raw) as Record<string, unknown>;

  // Transform files to match AudioFile interface
  const rawFiles = Array.isArray(data.files) ? data.files : [];
  const files = rawFiles.map((f: Record<string, unknown>) => ({
    id: String(f.id ?? ""),
    filename: String(f.name ?? f.filename ?? ""),
    originalFilename: String(
      f.originalFilename ?? f.original_filename ?? f.name ?? "",
    ),
    duration: Number(f.duration ?? 0),
    sampleRate: Number(f.sampleRate ?? f.sample_rate ?? 0),
    channels: Number(f.channels ?? 1),
    format: String(f.fileFormat ?? f.file_format ?? f.format ?? ""),
    size: Number(f.fileSize ?? f.file_size ?? f.size ?? 0),
    url: String(f.url ?? ""),
    createdAt: String(f.createdAt ?? f.created_at ?? ""),
    updatedAt: String(f.updatedAt ?? f.updated_at ?? ""),
  })) as AudioFile[];

  // Transform alignments
  const rawAlignments = Array.isArray(data.alignments) ? data.alignments : [];
  const alignments = rawAlignments.map((a: Record<string, unknown>) => ({
    fileId: String(a.fileId ?? a.file_id ?? ""),
    offset: Number(a.offset ?? 0),
    gain: Number(a.gain ?? 1),
    muted: Boolean(a.muted ?? false),
    solo: Boolean(a.solo ?? false),
  })) as TrackAlignment[];

  // Transform speakers
  const rawSpeakers = Array.isArray(data.speakers) ? data.speakers : [];
  const speakers = rawSpeakers.map((s: Record<string, unknown>) => {
    const rawSegments = Array.isArray(s.segments) ? s.segments : [];
    const metadata = (s.speakerMetadata ?? s.speaker_metadata ?? {}) as Record<
      string,
      unknown
    >;
    const clusterId =
      metadata.cluster_id != null ? Number(metadata.cluster_id) : undefined;
    return {
      speakerId: String(s.id ?? s.speakerId ?? ""),
      label: String(s.name ?? s.label ?? ""),
      color: String(s.color ?? ""),
      clusterId,
      segments: rawSegments.map((seg: Record<string, unknown>) => ({
        id: String(seg.id ?? ""),
        fileId: String(seg.fileId ?? seg.file_id ?? ""),
        start: Number(seg.startTime ?? seg.start_time ?? seg.start ?? 0),
        end: Number(seg.endTime ?? seg.end_time ?? seg.end ?? 0),
        confidence: Number(seg.confidence ?? 0),
      })),
    };
  });

  // Transform events
  const rawEvents = Array.isArray(data.events) ? data.events : [];
  const events = rawEvents.map((e: Record<string, unknown>) => ({
    id: String(e.id ?? ""),
    fileId: String(e.fileId ?? e.file_id ?? ""),
    type: String(e.category ?? e.type ?? ""),
    label: String(e.label ?? ""),
    start: Number(e.startTime ?? e.start_time ?? e.start ?? 0),
    end: Number(e.endTime ?? e.end_time ?? e.end ?? 0),
    confidence: Number(e.confidence ?? 0),
    model: e.model ? String(e.model) : undefined,
  })) as AudioEvent[];

  // Transform VAD segments
  const rawVadSegments = Array.isArray(data.vadSegments)
    ? data.vadSegments
    : [];
  const vadSegments = rawVadSegments.map((v: Record<string, unknown>) => ({
    id: String(v.id ?? ""),
    fileId: String(v.fileId ?? v.file_id ?? ""),
    startTime: Number(v.startTime ?? v.start_time ?? 0),
    endTime: Number(v.endTime ?? v.end_time ?? 0),
    confidence: Number(v.confidence ?? 0),
    isSpeech: Boolean(v.isSpeech ?? v.is_speech ?? true),
  })) as VadSegmentData[];

  // Transform emotion segments
  const rawEmotionSegments = Array.isArray(data.emotionSegments)
    ? data.emotionSegments
    : [];
  const emotionSegments = rawEmotionSegments.map(
    (e: Record<string, unknown>) => ({
      id: String(e.id ?? ""),
      fileId: String(e.fileId ?? e.file_id ?? ""),
      startTime: Number(e.startTime ?? e.start_time ?? 0),
      endTime: Number(e.endTime ?? e.end_time ?? 0),
      emotion: String(e.emotion ?? ""),
      confidence: Number(e.confidence ?? 0),
      scores: (e.scores as Record<string, number>) ?? undefined,
    }),
  ) as EmotionSegmentData[];

  // Use file_count from backend if available, fall back to files array length
  const fileCount = Number(data.fileCount ?? data.file_count ?? files.length);
  const totalDuration = Number(data.totalDuration ?? data.total_duration ?? 0);

  return {
    id: String(data.id ?? ""),
    name: String(data.name ?? ""),
    description: data.description as string | undefined,
    fileCount,
    totalDuration,
    files,
    alignments,
    speakers,
    events,
    vadSegments,
    emotionSegments,
    analysis: data.analysis as Collection["analysis"],
    createdAt: String(data.createdAt ?? ""),
    updatedAt: String(data.updatedAt ?? ""),
  } as Collection;
}

export interface CollectionListResponse {
  collections: Collection[];
  total: number;
}

export interface CollectionListParams {
  skip?: number;
  limit?: number;
  search?: string;
}

export async function getCollections(
  params?: CollectionListParams,
): Promise<CollectionListResponse> {
  const searchParams = new URLSearchParams();

  if (params?.skip) searchParams.set("skip", String(params.skip));
  if (params?.limit) searchParams.set("limit", String(params.limit));
  if (params?.search) searchParams.set("search", params.search);

  const query = searchParams.toString();
  const raw = await get<Record<string, unknown>[]>(
    `/collections/${query ? `?${query}` : ""}`,
  );

  const collections = raw.map(toCollection);
  return {
    collections,
    total: collections.length,
  };
}

export async function getCollection(id: string): Promise<Collection> {
  const raw = await get<Record<string, unknown>>(`/collections/${id}`);
  return toCollection(raw);
}

export async function createCollection(
  data: CollectionCreateRequest,
): Promise<Collection> {
  const raw = await post<Record<string, unknown>>("/collections/", data);
  return toCollection(raw);
}

export async function updateCollection(
  id: string,
  data: CollectionUpdateRequest,
): Promise<Collection> {
  return put<Collection>(`/collections/${id}`, data);
}

export async function deleteCollection(id: string): Promise<void> {
  return del<void>(`/collections/${id}`);
}

export async function uploadFileToCollection(
  collectionId: string,
  file: File,
  onProgress?: (progress: number) => void,
): Promise<FileUploadResponse> {
  // Backend computes imohash and checks for duplicates server-side
  const results = await uploadFiles(
    [file],
    collectionId,
    onProgress ? (_fileIndex, progress) => onProgress(progress) : undefined,
  );
  const uploaded = results[0];
  return {
    file: {
      id: uploaded.id,
      filename: uploaded.name,
      originalFilename: uploaded.originalFilename,
      duration: uploaded.duration ?? 0,
      sampleRate: uploaded.sampleRate ?? 0,
      channels: uploaded.channels ?? 1,
      format: uploaded.fileFormat,
      size: uploaded.fileSize,
      url: "",
      createdAt: uploaded.createdAt,
      updatedAt: uploaded.updatedAt,
    },
    collectionId,
    isDuplicate: uploaded.isDuplicate,
  };
}

export async function uploadFilesWithNewCollection(
  files: File[],
  collectionName: string,
  onProgress?: (fileIndex: number, progress: number) => void,
): Promise<Collection> {
  const collection = await createCollection({ name: collectionName });

  for (let i = 0; i < files.length; i++) {
    await uploadFileToCollection(
      collection.id,
      files[i],
      (progress) => onProgress?.(i, progress),
    );
  }

  return getCollection(collection.id);
}

export async function deleteFileFromCollection(
  collectionId: string,
  fileId: string,
): Promise<void> {
  return del<void>(`/collections/${collectionId}/files/${fileId}`);
}

export async function updateTrackAlignments(
  collectionId: string,
  alignments: TrackAlignment[],
): Promise<Collection> {
  const raw = await put<Record<string, unknown>>(
    `/collections/${collectionId}/alignments`,
    {
      alignments,
    },
  );
  return toCollection(raw);
}

export async function getAudioFileUrl(
  collectionId: string,
  fileId: string,
): Promise<string> {
  const response = await get<{ url: string }>(
    `/collections/${collectionId}/files/${fileId}/url`,
  );
  return response.url;
}

export async function getWaveformData(
  collectionId: string,
  fileId: string,
): Promise<number[]> {
  const response = await get<{ waveform: number[] }>(
    `/collections/${collectionId}/files/${fileId}/waveform`,
  );
  return response.waveform;
}
