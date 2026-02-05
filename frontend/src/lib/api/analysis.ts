import { get, post } from "./client";
import type { Task } from "$lib/types/task";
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

export interface AnalysisRequest {
  collectionId: string;
  type: AnalysisModelType;
  modelId?: string;
  options?: AnalysisOptions;
}

export interface AnalysisOptions {
  numSpeakers?: number;
  minSpeakers?: number;
  maxSpeakers?: number;
  language?: string;
  detectLanguage?: boolean;
  eventTypes?: string[];
  minConfidence?: number;
}

export interface DiarizationResponse {
  taskId: string;
  speakers: SpeakerData[];
}

export interface TranscriptionResponse {
  taskId: string;
  transcript: TranscriptSegment[];
}

export interface EventDetectionResponse {
  taskId: string;
  events: AudioEvent[];
}

export interface AlignmentResponse {
  taskId: string;
  alignments: {
    fileId: string;
    offset: number;
    confidence: number;
  }[];
}

export async function getAvailableModels(): Promise<AnalysisModel[]> {
  return get<AnalysisModel[]>("/analysis/models");
}

export async function getModelsByType(
  type: AnalysisModelType,
): Promise<AnalysisModel[]> {
  return get<AnalysisModel[]>(`/analysis/models?type=${type}`);
}

export async function startDiarization(
  collectionId: string,
  options?: AnalysisOptions,
): Promise<DiarizationResponse> {
  return post<DiarizationResponse>("/analysis/diarization", {
    collectionId,
    ...options,
  });
}

export async function startTranscription(
  collectionId: string,
  options?: AnalysisOptions,
): Promise<TranscriptionResponse> {
  return post<TranscriptionResponse>("/analysis/transcription", {
    collectionId,
    ...options,
  });
}

export async function startEventDetection(
  collectionId: string,
  options?: AnalysisOptions,
): Promise<EventDetectionResponse> {
  return post<EventDetectionResponse>("/analysis/events", {
    collectionId,
    ...options,
  });
}

export async function startAutoAlignment(
  collectionId: string,
): Promise<AlignmentResponse> {
  return post<AlignmentResponse>("/analysis/alignment", {
    collectionId,
  });
}

export async function startFullAnalysis(
  collectionId: string,
  options?: AnalysisOptions,
): Promise<Task> {
  return post<Task>("/analysis/full", {
    collectionId,
    ...options,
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
