import { http, query } from './client';
import type { AskRequest, AskEngineInfo, Job, Page, Question } from './models';

/** The two question engines, and why one is not ready. */
export const listEngines = async (): Promise<AskEngineInfo[]> =>
  (await http.get('/ask/engines')).data;

export const ask = async (
  recordingId: string,
  body: AskRequest
): Promise<{ question: Question; job: Job }> =>
  (await http.post(`/recordings/${recordingId}/ask`, body)).data;

/** Newest first. */
export const listQuestions = async (
  recordingId: string,
  cursor?: string
): Promise<Page<Question>> =>
  (
    await http.get(`/recordings/${recordingId}/questions`, {
      params: query({ cursor, limit: 20 }),
    })
  ).data;
