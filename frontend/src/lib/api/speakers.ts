import type * as api from './types';
import { inBatches } from './batches';
import { http, query } from './client';
import { allPages } from './paging';
import type { Appearance, Identity, Job, Matches, Page, Speaker, SpeakerUpdate } from './models';

export const listSpeakers = async (recordingId: string): Promise<Speaker[]> =>
  (await http.get<api.Speaker[]>(`/recordings/${recordingId}/speakers`)).data;

export const patchSpeaker = async (id: string, body: SpeakerUpdate): Promise<Speaker> =>
  (await http.patch<api.Speaker>(`/speakers/${id}`, body)).data;

export const mergeSpeakers = async (sourceIds: string[], targetId: string): Promise<void> => {
  await http.post('/speakers/merge', {
    source_ids: sourceIds,
    target_id: targetId,
  } satisfies api.SpeakerMerge);
};

/** Only one without turns, words or other marks. */
export const deleteSpeaker = async (id: string): Promise<void> => {
  await http.delete(`/speakers/${id}`);
};

/** People, and speakers of other recordings, that sound alike. */
export const speakerMatches = async (id: string): Promise<Matches> =>
  (await http.get<api.Matches>(`/speakers/${id}/matches`, { params: { limit: 5 } })).data;

/** How many recordings have voiceprints that only match those of the same, older model. */
export const outdatedVoiceprints = async (): Promise<number> =>
  (await http.get<api.Voiceprints>('/voiceprints')).data.recordings_to_analyze;

export const analyzeVoiceprintsAgain = async (): Promise<Job> =>
  (await http.post<api.Job>('/voiceprints/analyze')).data;

export const listIdentities = async (cursor?: string, q?: string): Promise<Page<Identity>> =>
  (
    await http.get<api.PageIdentity>('/identities', {
      params: query({ cursor, q, limit: 48 }),
    })
  ).data;

export const createIdentity = async (name: string): Promise<Identity> =>
  (
    await http.post<api.Identity>('/identities', {
      name,
    } satisfies api.IdentityCreate)
  ).data;

export const updateIdentity = async (id: string, body: api.IdentityUpdate): Promise<Identity> =>
  (await http.patch<api.Identity>(`/identities/${id}`, body)).data;

/** One request per `perRequest` ids; answers how many people were deleted. */
export const deleteIdentities = (ids: string[], perRequest: number): Promise<number> =>
  inBatches(ids, perRequest, async (run) => {
    const body = { ids: run } satisfies api.DeleteIds;
    return (await http.post<api.Count>('/identities/bulk-delete', body)).data.count;
  });

export const mergeIdentities = async (targetId: string, sourceIds: string[]): Promise<void> => {
  await http.post(`/identities/${targetId}/merge`, {
    source_ids: sourceIds,
  } satisfies api.IdentityMerge);
};

export const appearances = (id: string): Promise<Appearance[]> =>
  allPages(
    async (cursor) =>
      (
        await http.get<api.PageAppearance>(`/identities/${id}/appearances`, {
          params: query({ cursor, limit: 100 }),
        })
      ).data
  );
