import { http, query } from './client';
import { allPages } from './paging';
import type { Appearance, Identity, Matches, Page, Speaker, SpeakerUpdate } from './models';

export const listSpeakers = async (recordingId: string): Promise<Speaker[]> =>
  (await http.get(`/recordings/${recordingId}/speakers`)).data;

export const patchSpeaker = async (id: string, body: SpeakerUpdate): Promise<Speaker> =>
  (await http.patch(`/speakers/${id}`, body)).data;

export const mergeSpeakers = async (sourceIds: string[], targetId: string): Promise<void> => {
  await http.post('/speakers/merge', { source_ids: sourceIds, target_id: targetId });
};

/** People, and speakers of other recordings, that sound alike. */
export const speakerMatches = async (id: string): Promise<Matches> =>
  (await http.get(`/speakers/${id}/matches`, { params: { limit: 5 } })).data;

export const listIdentities = async (cursor?: string, q?: string): Promise<Page<Identity>> =>
  (await http.get('/identities', { params: query({ cursor, q, limit: 48 }) })).data;

export const createIdentity = async (name: string): Promise<Identity> =>
  (await http.post('/identities', { name })).data;

export const updateIdentity = async (
  id: string,
  body: { name?: string; notes?: string | null; verified?: boolean }
): Promise<Identity> => (await http.patch(`/identities/${id}`, body)).data;

export const deleteIdentity = async (id: string): Promise<void> => {
  await http.delete(`/identities/${id}`);
};

export const mergeIdentities = async (targetId: string, sourceIds: string[]): Promise<void> => {
  await http.post(`/identities/${targetId}/merge`, { source_ids: sourceIds });
};

export const appearances = (id: string): Promise<Appearance[]> =>
  allPages(
    async (cursor) =>
      (await http.get(`/identities/${id}/appearances`, { params: query({ cursor, limit: 100 }) }))
        .data,
    5
  );
