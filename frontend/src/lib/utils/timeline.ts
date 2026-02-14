/**
 * Timeline Utilities
 *
 * Normalize raw collection data into AnalysisResultRow arrays
 * for the UnifiedTimeline component.
 */

import type {
  AnalysisResultRow,
  AnalysisRowType,
  TimelineSegment,
  VadSegment,
  EmotionSegment,
} from "$lib/types/analysis";
import type { SpeakerData, AudioEvent } from "$lib/types/collection";
import { SPEAKER_COLORS } from "$lib/types/speaker";

// Emotion colors
const EMOTION_COLORS: Record<string, string> = {
  angry: "#EF4444",
  disgusted: "#84CC16",
  fearful: "#A855F7",
  happy: "#F59E0B",
  neutral: "#6B7280",
  other: "#94A3B8",
  sad: "#3B82F6",
  surprised: "#EC4899",
};

// Event category colors — distinct hues for broad categories
const CATEGORY_COLORS: Record<string, string> = {
  Human: "#60A5FA", // blue
  Music: "#F472B6", // pink
  Animal: "#34D399", // green
  Vehicle: "#FBBF24", // yellow
  Impact: "#F87171", // red
  Nature: "#2DD4BF", // teal
  Ambient: "#A78BFA", // purple
  Alarm: "#FB923C", // orange
  Mechanical: "#E879F9", // magenta
  Domestic: "#FDE047", // lime
  Other: "#94A3B8", // gray
};

export function normalizeVad(segments: VadSegment[]): AnalysisResultRow {
  const timelineSegments: TimelineSegment[] = segments.map((s) => ({
    id: s.id,
    start: s.start,
    end: s.end,
    label: s.isSpeech ? "Speech" : "Silence",
    color: s.isSpeech ? "#22C55E" : "#374151",
    confidence: s.confidence,
  }));

  const speechCount = segments.filter((s) => s.isSpeech).length;

  return {
    type: "vad",
    label: `Voice Activity (${speechCount})`,
    model: segments[0]?.model ?? "silero_vad",
    segments: timelineSegments,
  };
}

export function normalizeSpeakers(speakers: SpeakerData[]): AnalysisResultRow {
  // Single condensed row: all speaker segments with their colors.
  // Overlapping segments from different speakers are rendered with opacity
  // so both are visible.
  const allSegments: TimelineSegment[] = speakers.flatMap((speaker, index) => {
    const color =
      speaker.color || SPEAKER_COLORS[index % SPEAKER_COLORS.length];
    return speaker.segments.map((seg) => ({
      id: `${speaker.speakerId}-${seg.start}`,
      start: seg.start,
      end: seg.end,
      label: speaker.label,
      color,
      confidence: seg.confidence,
    }));
  });

  // Sort by start time for proper layering
  allSegments.sort((a, b) => a.start - b.start);

  const speakerCount = speakers.length;

  return {
    type: "speakers",
    label: `Speakers (${speakerCount})`,
    model: "pyannote_v4",
    segments: allSegments,
  };
}

// Model display names for event detection models
const MODEL_DISPLAY_NAMES: Record<string, string> = {
  yamnet: "YAMNet",
  beats: "BEATs",
  ast: "AST",
};

export function normalizeEvents(events: AudioEvent[]): AnalysisResultRow {
  // Group events by model into subRows
  const modelMap = new Map<string, AudioEvent[]>();
  for (const event of events) {
    const model = event.model || "unknown";
    const list = modelMap.get(model) || [];
    list.push(event);
    modelMap.set(model, list);
  }

  const subRows: AnalysisResultRow[] = Array.from(modelMap.entries()).map(
    ([model, modelEvents]) => ({
      type: "events" as AnalysisRowType,
      label: `${MODEL_DISPLAY_NAMES[model] || model} (${modelEvents.length})`,
      model,
      segments: modelEvents.map((e) => ({
        id: e.id,
        start: e.start,
        end: e.end,
        label: e.label,
        color: CATEGORY_COLORS[e.type] ?? CATEGORY_COLORS.Other,
        confidence: e.confidence,
        metadata: e.metadata,
      })),
    }),
  );

  return {
    type: "events",
    label: `Events (${events.length})`,
    segments: [],
    subRows,
  };
}

export function normalizeEmotion(
  segments: EmotionSegment[],
): AnalysisResultRow {
  const timelineSegments: TimelineSegment[] = segments.map((s) => ({
    id: s.id,
    start: s.start,
    end: s.end,
    label: s.emotion,
    color: EMOTION_COLORS[s.emotion] ?? EMOTION_COLORS.other,
    confidence: s.confidence,
    metadata: { scores: s.scores },
  }));

  return {
    type: "emotion",
    label: "Emotion",
    model: segments[0]?.model ?? "emotion2vec_plus",
    segments: timelineSegments,
  };
}

export interface TimelineData {
  vadSegments?: VadSegment[];
  emotionSegments?: EmotionSegment[];
}

export interface VadSegmentInput {
  id: string;
  fileId: string;
  startTime: number;
  endTime: number;
  confidence: number;
  isSpeech: boolean;
}

export interface EmotionSegmentInput {
  id: string;
  fileId: string;
  startTime: number;
  endTime: number;
  emotion: string;
  confidence: number;
  scores?: Record<string, number>;
}

export interface BuildTimelineRowsOptions {
  speakers?: SpeakerData[];
  events?: AudioEvent[];
  timelineData?: TimelineData;
  vadSegments?: VadSegmentInput[];
  emotionSegments?: EmotionSegmentInput[];
}

export function buildTimelineRows(
  options: BuildTimelineRowsOptions,
): AnalysisResultRow[] {
  const { speakers, events, timelineData, vadSegments, emotionSegments } =
    options;
  const rows: AnalysisResultRow[] = [];

  // 1. VAD (voice activity)
  if (timelineData?.vadSegments && timelineData.vadSegments.length > 0) {
    rows.push(normalizeVad(timelineData.vadSegments));
  } else if (vadSegments && vadSegments.length > 0) {
    // Convert VadSegmentInput to VadSegment format
    const converted: VadSegment[] = vadSegments.map((s) => ({
      id: s.id,
      start: s.startTime,
      end: s.endTime,
      confidence: s.confidence,
      isSpeech: s.isSpeech,
      model: "silero_vad",
    }));
    rows.push(normalizeVad(converted));
  }

  // 2. Speakers (who speaks when)
  if (speakers && speakers.length > 0) {
    rows.push(normalizeSpeakers(speakers));
  }

  // 3. Emotion (how speakers sound)
  if (
    timelineData?.emotionSegments &&
    timelineData.emotionSegments.length > 0
  ) {
    rows.push(normalizeEmotion(timelineData.emotionSegments));
  } else if (emotionSegments && emotionSegments.length > 0) {
    // Convert EmotionSegmentInput to EmotionSegment format
    const converted: EmotionSegment[] = emotionSegments.map((s) => ({
      id: s.id,
      start: s.startTime,
      end: s.endTime,
      emotion: s.emotion,
      confidence: s.confidence,
      scores: s.scores ?? {},
      model: "emotion2vec_plus",
    }));
    rows.push(normalizeEmotion(converted));
  }

  // 4. Events (expandable with model sub-rows: YAMNet, BEATs, etc.)
  if (events && events.length > 0) {
    rows.push(normalizeEvents(events));
  }

  return rows;
}
