import type * as api from './types';
import { http, query } from './client';
import type { AskRequest, AskEngineInfo, Page, Question } from './models';

/** The two question engines, and why one is not ready. */
export const listEngines = async (): Promise<AskEngineInfo[]> =>
  (await http.get<api.AskEngineInfo[]>('/ask/engines')).data;

export const ask = async (recordingId: string, body: AskRequest): Promise<api.AskAccepted> =>
  (await http.post<api.AskAccepted>(`/recordings/${recordingId}/ask`, body)).data;

/** Newest first. */
export const listQuestions = async (
  recordingId: string,
  cursor?: string
): Promise<Page<Question>> =>
  (
    await http.get<api.PageQuestion>(`/recordings/${recordingId}/questions`, {
      params: query({ cursor, limit: 20 }),
    })
  ).data;
