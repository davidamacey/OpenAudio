export interface Speaker {
  id: string;
  label: string;
  color: string;
  thumbnail?: string;
  metadata?: SpeakerMetadata;
}

export interface SpeakerMetadata {
  gender?: "male" | "female" | "unknown";
  ageGroup?: "child" | "young" | "adult" | "senior" | "unknown";
  language?: string;
  confidence?: number;
}

export interface SpeakerSegment {
  id: string;
  speakerId: string;
  fileId: string;
  start: number;
  end: number;
  confidence: number;
  embedding?: number[];
}

export interface SpeakerCluster {
  speakerId: string;
  segments: SpeakerSegment[];
  totalDuration: number;
  avgConfidence: number;
}

export interface DiarizationResult {
  speakers: Speaker[];
  segments: SpeakerSegment[];
  clusters: SpeakerCluster[];
}

export interface SpeakerEditRequest {
  speakerId: string;
  label?: string;
  color?: string;
  mergeTo?: string;
}

export const SPEAKER_COLORS = [
  "#3b82f6", // blue
  "#ef4444", // red
  "#22c55e", // green
  "#f59e0b", // amber
  "#8b5cf6", // violet
  "#ec4899", // pink
  "#06b6d4", // cyan
  "#f97316", // orange
  "#84cc16", // lime
  "#6366f1", // indigo
  "#14b8a6", // teal
  "#a855f7", // purple
] as const;

export function getSpeakerColor(index: number): string {
  return SPEAKER_COLORS[index % SPEAKER_COLORS.length];
}
