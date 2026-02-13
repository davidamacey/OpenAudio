import type { PageLoad } from "./$types";
import { getCollection } from "$lib/api/collections";
import { getFileWithAnalysis } from "$lib/api/files";
import { error } from "@sveltejs/kit";
import type {
  Collection,
  SpeakerData,
  AudioEvent,
  VadSegmentData,
  EmotionSegmentData,
} from "$lib/types/collection";
import { getSpeakerColor } from "$lib/types/speaker";

export interface ViewPageData {
  mode: "file" | "collection";
  collection: Collection;
}

/**
 * Map raw backend analysis data from a single file into Collection-compatible types.
 */
function mapFileAnalysis(
  fileId: string,
  speakers: Record<string, unknown>[],
  segments: Record<string, unknown>[],
  events: Record<string, unknown>[],
  vadSegments: Record<string, unknown>[],
  emotionSegments: Record<string, unknown>[],
): {
  speakers: SpeakerData[];
  events: AudioEvent[];
  vadSegments: VadSegmentData[];
  emotionSegments: EmotionSegmentData[];
} {
  // Group segments by speaker_id
  const segmentsBySpeaker = new Map<string, Record<string, unknown>[]>();
  for (const seg of segments) {
    const spkId = String(seg.speakerId ?? seg.speaker_id ?? "");
    if (!spkId) continue;
    const list = segmentsBySpeaker.get(spkId) ?? [];
    list.push(seg);
    segmentsBySpeaker.set(spkId, list);
  }

  // Map speakers with their segments
  const mappedSpeakers: SpeakerData[] = speakers.map((s, idx) => {
    const spkId = String(s.id ?? "");
    const spkSegments = segmentsBySpeaker.get(spkId) ?? [];
    return {
      speakerId: spkId,
      label: String(s.name ?? s.label ?? `Speaker ${idx + 1}`),
      color: getSpeakerColor(idx),
      segments: spkSegments.map((seg) => ({
        id: String(seg.id ?? ""),
        speakerId: spkId,
        fileId: String(seg.fileId ?? seg.file_id ?? fileId),
        start: Number(seg.startTime ?? seg.start_time ?? seg.start ?? 0),
        end: Number(seg.endTime ?? seg.end_time ?? seg.end ?? 0),
        confidence: Number(seg.confidence ?? 0),
      })),
    };
  });

  // Map events
  const mappedEvents: AudioEvent[] = events.map((e) => ({
    id: String(e.id ?? ""),
    fileId: String(e.fileId ?? e.file_id ?? fileId),
    type: String(e.category ?? e.type ?? ""),
    label: String(e.label ?? ""),
    start: Number(e.startTime ?? e.start_time ?? e.start ?? 0),
    end: Number(e.endTime ?? e.end_time ?? e.end ?? 0),
    confidence: Number(e.confidence ?? 0),
    model: e.model ? String(e.model) : undefined,
  }));

  // Map VAD segments
  const mappedVad: VadSegmentData[] = vadSegments.map((v) => ({
    id: String(v.id ?? ""),
    fileId: String(v.fileId ?? v.file_id ?? fileId),
    startTime: Number(v.startTime ?? v.start_time ?? 0),
    endTime: Number(v.endTime ?? v.end_time ?? 0),
    confidence: Number(v.confidence ?? 0),
    isSpeech: Boolean(v.isSpeech ?? v.is_speech ?? true),
  }));

  // Map emotion segments
  const mappedEmotions: EmotionSegmentData[] = emotionSegments.map((e) => ({
    id: String(e.id ?? ""),
    fileId: String(e.fileId ?? e.file_id ?? fileId),
    startTime: Number(e.startTime ?? e.start_time ?? 0),
    endTime: Number(e.endTime ?? e.end_time ?? 0),
    emotion: String(e.emotion ?? ""),
    confidence: Number(e.confidence ?? 0),
    scores: (e.scores as Record<string, number>) ?? undefined,
  }));

  return {
    speakers: mappedSpeakers,
    events: mappedEvents,
    vadSegments: mappedVad,
    emotionSegments: mappedEmotions,
  };
}

export const load: PageLoad = async ({ params, url }) => {
  const id = params.id;
  const type = url.searchParams.get("type");

  // Explicit collection type
  if (type === "collection") {
    try {
      const collection = await getCollection(id);
      return { mode: "collection" as const, collection };
    } catch (err: unknown) {
      const status = (err as { status?: number })?.status ?? 500;
      const message =
        (err as { message?: string })?.message ?? "Failed to load collection";
      throw error(status, { message });
    }
  }

  // Try as file first, then fall back to collection
  try {
    const file = await getFileWithAnalysis(id);
    const analysis = mapFileAnalysis(
      file.id,
      file.speakers,
      file.segments,
      file.events,
      file.vadSegments,
      file.emotionSegments,
    );

    // Wrap single file into a pseudo-collection for the viewer
    const collection: Collection = {
      id: file.id,
      name: file.name,
      description: undefined,
      fileCount: 1,
      totalDuration: file.duration ?? 0,
      files: [
        {
          id: file.id,
          filename: file.name,
          originalFilename: file.originalFilename,
          duration: file.duration ?? 0,
          sampleRate: file.sampleRate ?? 0,
          channels: file.channels ?? 1,
          format: file.fileFormat,
          size: file.fileSize,
          url: "",
          createdAt: file.createdAt,
          updatedAt: file.updatedAt,
        },
      ],
      alignments: [],
      speakers: analysis.speakers,
      events: analysis.events,
      vadSegments: analysis.vadSegments,
      emotionSegments: analysis.emotionSegments,
      createdAt: file.createdAt,
      updatedAt: file.updatedAt,
    };
    return { mode: "file" as const, collection };
  } catch {
    // Not a file, try as collection
    try {
      const collection = await getCollection(id);
      return { mode: "collection" as const, collection };
    } catch (err: unknown) {
      const status = (err as { status?: number })?.status ?? 500;
      const message = (err as { message?: string })?.message ?? "Not found";
      if (status === 404) {
        throw error(404, { message: "File or collection not found" });
      }
      throw error(status, { message });
    }
  }
};
