import type * as api from './types';
import { http, query } from './client';
import { allPages } from './paging';
import type { AlignMethod, Collection, Job, Page } from './models';

export const listCollections = async (cursor?: string): Promise<Page<Collection>> =>
  (
    await http.get<api.PageCollection>('/collections', {
      params: query({ cursor, limit: 100 }),
    })
  ).data;

/** Every collection, for the filters that offer them all. */
export const allCollections = (): Promise<Collection[]> => allPages(listCollections);

export const getCollection = async (id: string): Promise<Collection> =>
  (await http.get<api.Collection>(`/collections/${id}`)).data;

export const createCollection = async (body: api.CollectionCreate): Promise<Collection> =>
  (await http.post<api.Collection>('/collections', body)).data;

export const updateCollection = async (
  id: string,
  body: api.CollectionUpdate
): Promise<Collection> => (await http.patch<api.Collection>(`/collections/${id}`, body)).data;

export const deleteCollection = async (id: string): Promise<void> => {
  await http.delete(`/collections/${id}`);
};

export const addToCollection = async (id: string, ids: string[]): Promise<void> => {
  await http.post(`/collections/${id}/recordings`, { ids } satisfies api.IdList);
};

export const removeFromCollection = async (id: string, ids: string[]): Promise<void> => {
  await http.delete(`/collections/${id}/recordings`, { data: { ids } satisfies api.IdList });
};

export const clusterCollection = async (id: string, threshold: number): Promise<Job> =>
  (
    await http.post<api.Job>(`/collections/${id}/cluster`, {
      threshold,
    } satisfies api.ClusterRequest)
  ).data;

export const alignCollection = async (id: string, method: AlignMethod): Promise<Job> =>
  (await http.post<api.Job>(`/collections/${id}/align`, { method } satisfies api.AlignRequest))
    .data;
