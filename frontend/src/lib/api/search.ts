/** Search by description, sounds-like, duplicates and clip finding. */
import { toMs, type Region } from '../workbench/region';
import type * as api from './types';
import { http, query } from './client';
import type { ClipRange, Job, RecordingMatches, SearchResults, SimilarRequest } from './models';

export const searchByText = async (q: string, collection = ''): Promise<SearchResults> =>
  (
    await http.get<api.SearchResults>('/search', {
      params: query({ q, collection, limit: 30 }),
    })
  ).data;

export const searchSimilar = async (body: SimilarRequest): Promise<SearchResults> =>
  (await http.post<api.SearchResults>('/search/similar', body)).data;

/** Copies of this recording, and stretches it shares with others. */
export const listMatches = async (recordingId: string): Promise<RecordingMatches> =>
  (await http.get<api.RecordingMatches>(`/recordings/${recordingId}/matches`)).data;

/** The longest clip the server looks for. */
export const MAX_CLIP_S = 60;

export const findClip = async (recordingId: string, range: Region): Promise<Job> => {
  const body: ClipRange = { start_s: toMs(range.start), end_s: toMs(range.end) };
  return (await http.post<api.Job>(`/recordings/${recordingId}/find-clip`, body)).data;
};

export const findClipFile = async (file: File): Promise<Job> => {
  const form = new FormData();
  form.append('file', file);
  return (await http.post<api.Job>('/find-clip', form, { timeout: 0 })).data;
};
