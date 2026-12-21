import { http, query } from './client';
import type { Appearance, Identity, Page, Speaker, SpeakerMatch } from './models';

export const listSpeakers = async (recordingId: string): Promise<Speaker[]> =>
  (await http.get(`/recordings/${recordingId}/speakers`)).data.items;

export const patchSpeaker = async (
  id: string,
  body: { display_name?: string | null; identity_id?: string | null }
): Promise<Speaker> => (await http.patch(`/speakers/${id}`, body)).data;

export const mergeSpeakers = async (sourceIds: string[], targetId: string): Promise<void> => {
  await http.post('/speakers/merge', { source_ids: sourceIds, target_id: targetId });
};

export const speakerMatches = async (id: string): Promise<SpeakerMatch[]> =>
  (await http.get(`/speakers/${id}/matches`, { params: { limit: 5 } })).data.items;

export const listIdentities = async (cursor?: string): Promise<Page<Identity>> =>
  (await http.get('/identities', { params: query({ cursor, limit: 48 }) })).data;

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

export const appearances = async (id: string): Promise<Appearance[]> =>
  (await http.get(`/identities/${id}/appearances`)).data.items;
