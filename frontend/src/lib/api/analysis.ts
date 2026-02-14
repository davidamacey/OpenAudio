import { get, post, del } from "./client";
import type {
  SpeakerData,
  AudioEvent,
  AnalysisResult,
  TranscriptSegment,
} from "$lib/types/collection";
import type { SeparationResult } from "$lib/types/separation";
import type { EnhancementResult } from "$lib/types/enhancement";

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
  opts?: { threshold?: number },
): Promise<AnalysisTaskResponse> {
  return post<AnalysisTaskResponse>(`/analysis/vad/${fileId}`, {
    threshold: opts?.threshold ?? 0.5,
  });
}

/**
 * Start emotion detection for a single file.
 * Backend: POST /analysis/detect-emotions/{file_id}
 */
export async function startEmotionDetection(
  fileId: string,
  opts?: { useDiarization?: boolean },
): Promise<AnalysisTaskResponse> {
  return post<AnalysisTaskResponse>(`/analysis/detect-emotions/${fileId}`, {
    use_diarization: opts?.useDiarization ?? true,
  });
}

/**
 * Start source separation for a single file.
 * Backend: POST /analysis/separate/{file_id}
 */
export async function startSeparation(
  fileId: string,
  textPrompt?: string,
  opts?: {
    startTime?: number;
    endTime?: number;
    modelSize?: string;
    chunkDuration?: number;
  },
): Promise<AnalysisTaskResponse> {
  return post<AnalysisTaskResponse>(`/analysis/separate/${fileId}`, {
    text_prompt: textPrompt,
    start_time: opts?.startTime ?? null,
    end_time: opts?.endTime ?? null,
    model_size: opts?.modelSize ?? "base",
    chunk_duration: opts?.chunkDuration ?? 25,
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
  if (options?.minSpeakers != null)
    params.set("minSpeakers", String(options.minSpeakers));
  if (options?.maxSpeakers != null)
    params.set("maxSpeakers", String(options.maxSpeakers));
  if (options?.language) params.set("language", options.language);
  return post<FullAnalysisResponse>(
    `/analysis/full?${params.toString()}`,
    undefined,
  );
}

/**
 * Run a specific analysis type across all files in a collection.
 * Returns the total number of tasks dispatched.
 */
export async function startCollectionAnalysis(
  fileIds: string[],
  analysisType: "diarization" | "events" | "vad" | "emotion",
  options?: AnalysisOptions,
  overrides?: {
    vadThreshold?: number;
    emotionUseDiarization?: boolean;
  },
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
          await startVad(fileId, { threshold: overrides?.vadThreshold });
          break;
        case "emotion":
          await startEmotionDetection(fileId, {
            useDiarization: overrides?.emotionUseDiarization,
          });
          break;
      }
      taskCount++;
    } catch (err) {
      errors.push(
        `File ${fileId}: ${
          err instanceof Error ? err.message : "Unknown error"
        }`,
      );
    }
  }

  return { taskCount, errors };
}

export async function startAutoAlignment(
  collectionId: string,
  method: string = "correlation",
  maxLagSeconds: number = 10.0,
): Promise<AnalysisTaskResponse> {
  const params = new URLSearchParams({
    collection_id: collectionId,
    method,
    max_lag_seconds: String(maxLagSeconds),
  });
  return post<AnalysisTaskResponse>(
    `/analysis/alignment?${params.toString()}`,
    undefined,
  );
}

/**
 * Start speaker clustering across files in a collection.
 * Backend: POST /analysis/cluster-speakers
 */
export async function startSpeakerClustering(
  collectionId: string,
  threshold: number = 0.7,
): Promise<AnalysisTaskResponse> {
  return post<AnalysisTaskResponse>(`/analysis/cluster-speakers`, {
    collection_id: collectionId,
    threshold,
  });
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

/**
 * Get all completed separation results for a file.
 * Backend: GET /analysis/separation/{fileId}/results
 */
export async function getSeparationResults(
  fileId: string,
): Promise<SeparationResult[]> {
  const raw = await get<
    Array<{
      task_id: string;
      file_id: string;
      text_prompt: string;
      model: string;
      stems: string[];
      stream_urls: { extracted: string; residual: string };
      audio_duration: number | null;
      completed_at: string | null;
    }>
  >(`/analysis/separation/${fileId}/results`);

  return raw.map((r) => ({
    taskId: r.task_id,
    fileId: r.file_id,
    textPrompt: r.text_prompt,
    model: r.model,
    stems: r.stems,
    streamUrls: r.stream_urls,
    audioDuration: r.audio_duration,
    completedAt: r.completed_at,
  }));
}

/**
 * Delete a separation result and its audio files.
 * Backend: DELETE /analysis/separation/{taskId}
 */
export async function deleteSeparationResult(taskId: string): Promise<void> {
  await del(`/analysis/separation/${taskId}`);
}

/**
 * Start enhancement for a single file.
 * Backend: POST /analysis/enhance/{file_id}
 */
export async function startEnhancement(
  fileId: string,
  noiseReduction: number,
  attenLimit: number = 100.0,
): Promise<AnalysisTaskResponse> {
  return post<AnalysisTaskResponse>(`/analysis/enhance/${fileId}`, {
    noise_reduction: noiseReduction,
    atten_limit: attenLimit,
  });
}

/**
 * Get completed enhancement results for a file.
 * Backend: GET /analysis/enhancement/{fileId}/results
 */
export async function getEnhancementResults(
  fileId: string,
): Promise<EnhancementResult[]> {
  const raw = await get<
    Array<{
      task_id: string;
      file_id: string;
      noise_reduction: number;
      stream_urls: { original: string; enhanced: string };
      completed_at: string | null;
    }>
  >(`/analysis/enhancement/${fileId}/results`);

  return raw.map((r) => ({
    taskId: r.task_id,
    fileId: r.file_id,
    noiseReduction: r.noise_reduction,
    streamUrls: r.stream_urls,
    completedAt: r.completed_at,
  }));
}

/**
 * Delete an enhancement result and its audio file.
 * Backend: DELETE /analysis/enhancement/{taskId}
 */
export async function deleteEnhancementResult(taskId: string): Promise<void> {
  await del(`/analysis/enhancement/${taskId}`);
}
