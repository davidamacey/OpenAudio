/** Search by description, sounds-like, duplicates and clip finding. */
import { toMs, type Region } from '../workbench/region';
import { http, query } from './client';
import type {
  FindClipAccepted,
  Job,
  RecordingMatches,
  SearchResults,
  SimilarRequest,
} from './models';

export const searchByText = async (q: string, collection = ''): Promise<SearchResults> =>
  (await http.get('/search', { params: query({ q, collection, limit: 30 }) })).data;

export const searchSimilar = async (body: SimilarRequest): Promise<SearchResults> =>
  (await http.post('/search/similar', body)).data;

/** Copies of this recording, and stretches it shares with others. */
export const listMatches = async (recordingId: string): Promise<RecordingMatches> =>
  (await http.get(`/recordings/${recordingId}/matches`)).data;

/** The longest clip the server looks for. */
export const MAX_CLIP_S = 60;

export const findClip = async (recordingId: string, range: Region): Promise<Job> => {
  const body = { start_s: toMs(range.start), end_s: toMs(range.end) };
  const res = await http.post<FindClipAccepted>(`/recordings/${recordingId}/find-clip`, body);
  return res.data.job;
};

export const findClipFile = async (file: File): Promise<Job> => {
  const form = new FormData();
  form.append('file', file);
  return (await http.post<FindClipAccepted>('/find-clip', form, { timeout: 0 })).data.job;
};
