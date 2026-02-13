export interface AudioFile {
  id: string;
  filename: string;
  originalFilename: string;
  duration: number;
  sampleRate: number;
  channels: number;
  format: string;
  size: number;
  url: string;
  waveformUrl?: string;
  createdAt: string;
  updatedAt: string;
}

export interface VadSegmentData {
  id: string;
  fileId: string;
  startTime: number;
  endTime: number;
  confidence: number;
  isSpeech: boolean;
}

export interface EmotionSegmentData {
  id: string;
  fileId: string;
  startTime: number;
  endTime: number;
  emotion: string;
  confidence: number;
  scores?: Record<string, number>;
}

export interface Collection {
  id: string;
  name: string;
  description?: string;
  fileCount: number;
  totalDuration: number;
  files: AudioFile[];
  alignments: TrackAlignment[];
  speakers: SpeakerData[];
  events: AudioEvent[];
  vadSegments?: VadSegmentData[];
  emotionSegments?: EmotionSegmentData[];
  analysis?: AnalysisResult;
  createdAt: string;
  updatedAt: string;
}

export interface TrackAlignment {
  fileId: string;
  offset: number;
  gain: number;
  muted: boolean;
  solo: boolean;
}

export interface SpeakerData {
  speakerId: string;
  label: string;
  color: string;
  segments: SpeakerSegment[];
  clusterId?: number;
}

// SpeakerSegment is defined in speaker.ts
import type { SpeakerSegment } from "./speaker";
export type { SpeakerSegment };

export interface AudioEvent {
  id: string;
  fileId: string;
  type: string;
  label: string;
  start: number;
  end: number;
  confidence: number;
  model?: string;
  metadata?: Record<string, unknown>;
}

export interface AnalysisResult {
  id: string;
  collectionId: string;
  model: string;
  status: AnalysisStatus;
  speakers: SpeakerData[];
  events: AudioEvent[];
  transcript?: TranscriptSegment[];
  createdAt: string;
  completedAt?: string;
}

export type AnalysisStatus = "pending" | "processing" | "completed" | "failed";

export interface TranscriptSegment {
  fileId: string;
  speakerId?: string;
  start: number;
  end: number;
  text: string;
  confidence: number;
}

export interface CollectionCreateRequest {
  name: string;
  description?: string;
}

export interface CollectionUpdateRequest {
  name?: string;
  description?: string;
  alignments?: TrackAlignment[];
}

export interface FileUploadResponse {
  file: AudioFile;
  collectionId: string;
  isDuplicate?: boolean;
}
