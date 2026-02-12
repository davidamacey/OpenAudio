import { get, post } from "./client";
import type {
  SpeakerData,
  AudioEvent,
  AnalysisResult,
  TranscriptSegment,
} from "$lib/types/collection";

export interface AnalysisModel {
  id: string;
  name: string;
  description: string;
  type: AnalysisModelType;
  version: string;
  capabilities: string[];
  isDefault: boolean;
}

export type AnalysisModelType =
  | "diarization"
  | "transcription"
  | "event_detection"
  | "alignment";

export interface AnalysisOptions {
  numSpeakers?: number;
  minSpeakers?: number;
  maxSpeakers?: number;
  language?: string;
  detectLanguage?: boolean;
  eventTypes?: string[];
  minConfidence?: number;
  model?: string;
}

/** Response from individual per-file analysis endpoints */
export interface AnalysisTaskResponse {
  task_id: string;
  file_id: string;
  status: string;
  message: string;
}

/** Response from /analysis/full collection-level endpoint */
export interface FullAnalysisResponse {
  message: string;
  collection_id: string;
  task_ids: string[];
  file_count: number;
}

export async function getAvailableModels(): Promise<AnalysisModel[]> {
  return get<AnalysisModel[]>("/analysis/models");
}

export async function getModelsByType(
  type: AnalysisModelType,
): Promise<AnalysisModel[]> {
  return get<AnalysisModel[]>(`/analysis/models?type=${type}`);
}

/**
 * Start diarization for a single file.
 * Backend: POST /analysis/diarize/{file_id}
 */
export async function startDiarization(
  fileId: string,
  options?: AnalysisOptions,
): Promise<AnalysisTaskResponse> {
  return post<AnalysisTaskResponse>(`/analysis/diarize/${fileId}`, {
    min_speakers: options?.minSpeakers,
    max_speakers: options?.maxSpeakers,
    num_speakers: options?.numSpeakers,
    extract_embeddings: true,
  });
}

/**
 * Start event detection for a single file.
 * Backend: POST /analysis/detect-events/{file_id}
 */
export async function startEventDetection(
  fileId: string,
  options?: AnalysisOptions,
): Promise<AnalysisTaskResponse> {
  return post<AnalysisTaskResponse>(`/analysis/detect-events/${fileId}`, {
    model: options?.model ?? "yamnet",
    confidence_threshold: options?.minConfidence ?? 0.3,
  });
}

/**
 * Start VAD for a single file.
 * Backend: POST /analysis/vad/{file_id}
 */
export async function startVad(
  fileId: string,
): Promise<AnalysisTaskResponse> {
  return post<AnalysisTaskResponse>(`/analysis/vad/${fileId}`, {});
}

/**
 * Start emotion detection for a single file.
 * Backend: POST /analysis/detect-emotions/{file_id}
 */
export async function startEmotionDetection(
  fileId: string,
): Promise<AnalysisTaskResponse> {
  return post<AnalysisTaskResponse>(`/analysis/detect-emotions/${fileId}`, {
    use_diarization: true,
  });
}

/**
 * Start source separation for a single file.
 * Backend: POST /analysis/separate/{file_id}
 */
export async function startSeparation(
  fileId: string,
  model: "demucs" | "sam_audio",
  textPrompt?: string,
  stems?: string[],
): Promise<AnalysisTaskResponse> {
  return post<AnalysisTaskResponse>(`/analysis/separate/${fileId}`, {
    model,
    text_prompt: textPrompt,
    stems,
  });
}

/**
 * Start full analysis pipeline for all files in a collection.
 * Queues VAD, diarization, event detection, and emotion detection.
 * Backend: POST /analysis/full?collectionId={id}
 */
export async function startFullAnalysis(
  collectionId: string,
  options?: AnalysisOptions,
): Promise<FullAnalysisResponse> {
  const params = new URLSearchParams({ collectionId });
  if (options?.minSpeakers != null) params.set("minSpeakers", String(options.minSpeakers));
  if (options?.maxSpeakers != null) params.set("maxSpeakers", String(options.maxSpeakers));
  if (options?.language) params.set("language", options.language);
  return post<FullAnalysisResponse>(`/analysis/full?${params.toString()}`, undefined);
}

/**
 * Run a specific analysis type across all files in a collection.
 * Returns the total number of tasks dispatched.
 */
export async function startCollectionAnalysis(
  fileIds: string[],
  analysisType: "diarization" | "events" | "vad" | "emotion",
  options?: AnalysisOptions,
): Promise<{ taskCount: number; errors: string[] }> {
  const errors: string[] = [];
  let taskCount = 0;

  for (const fileId of fileIds) {
    try {
      switch (analysisType) {
        case "diarization":
          await startDiarization(fileId, options);
          break;
        case "events":
          await startEventDetection(fileId, options);
          break;
        case "vad":
          await startVad(fileId);
          break;
        case "emotion":
          await startEmotionDetection(fileId);
          break;
      }
      taskCount++;
    } catch (err) {
      errors.push(
        `File ${fileId}: ${err instanceof Error ? err.message : "Unknown error"}`,
      );
    }
  }

  return { taskCount, errors };
}

export async function startAutoAlignment(
  collectionId: string,
): Promise<AnalysisTaskResponse> {
  const params = new URLSearchParams({
    collection_id: collectionId,
  });
  return post<AnalysisTaskResponse>(`/analysis/alignment?${params.toString()}`, undefined);
}

export async function getAnalysisResult(
  collectionId: string,
): Promise<AnalysisResult | null> {
  try {
    return await get<AnalysisResult>(`/analysis/${collectionId}/result`);
  } catch {
    return null;
  }
}

export async function getSpeakers(
  collectionId: string,
): Promise<SpeakerData[]> {
  const response = await get<{ speakers: SpeakerData[] }>(
    `/analysis/${collectionId}/speakers`,
  );
  return response.speakers;
}

export async function updateSpeakerLabel(
  collectionId: string,
  speakerId: string,
  label: string,
): Promise<SpeakerData> {
  return post<SpeakerData>(`/analysis/${collectionId}/speakers/${speakerId}`, {
    label,
  });
}

export async function mergeSpeakers(
  collectionId: string,
  sourceSpeakerId: string,
  targetSpeakerId: string,
): Promise<SpeakerData[]> {
  return post<SpeakerData[]>(`/analysis/${collectionId}/speakers/merge`, {
    source: sourceSpeakerId,
    target: targetSpeakerId,
  });
}

export async function getEvents(collectionId: string): Promise<AudioEvent[]> {
  const response = await get<{ events: AudioEvent[] }>(
    `/analysis/${collectionId}/events`,
  );
  return response.events;
}

export async function getTranscript(
  collectionId: string,
): Promise<TranscriptSegment[]> {
  const response = await get<{ transcript: TranscriptSegment[] }>(
    `/analysis/${collectionId}/transcript`,
  );
  return response.transcript;
}
