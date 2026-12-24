import type * as api from './types';
import { http } from './client';
import type { EventPreview, EventScores } from './models';

export const getEventScores = async (
  recordingId: string,
  signal: AbortSignal
): Promise<EventScores> =>
  (await http.get<api.EventScores>(`/recordings/${recordingId}/event-scores`, { signal })).data;

/** The sound events at another threshold; nothing is changed. */
export const previewEvents = async (
  recordingId: string,
  threshold: number,
  signal: AbortSignal
): Promise<EventPreview> =>
  (
    await http.get<api.EventPreview>(`/recordings/${recordingId}/event-scores/events`, {
      params: { threshold },
      signal,
    })
  ).data;

/** Makes a preview's events the recording's own; answers how many there are. */
export const keepEvents = async (recordingId: string, preview: EventPreview): Promise<number> =>
  (
    await http.post<api.Count>(`/recordings/${recordingId}/event-scores/keep`, {
      threshold: preview.threshold,
      scores_id: preview.scores_id,
    } satisfies api.KeepThreshold)
  ).data.count;
