/**
 * Analysis Timeline Types
 *
 * Types for the unified analysis results timeline.
 */

export type AnalysisRowType =
  | "vad"
  | "speakers"
  | "events"
  | "emotion"
  | "clap"
  | "separation";

export interface TimelineSegment {
  id: string;
  start: number;
  end: number;
  label: string;
  color: string;
  confidence?: number;
  metadata?: Record<string, unknown>;
}

export interface VadSegment {
  id: string;
  start: number;
  end: number;
  confidence: number;
  isSpeech: boolean;
  model: string;
}

export interface EmotionSegment {
  id: string;
  start: number;
  end: number;
  emotion: string;
  confidence: number;
  scores: Record<string, number>;
  speakerSegmentId?: string;
  model: string;
}

export interface AnalysisResultRow {
  type: AnalysisRowType;
  label: string;
  model?: string;
  segments: TimelineSegment[];
  subRows?: AnalysisResultRow[];
}
