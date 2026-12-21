import { http, query } from './client';
import type { Collection, Job, Page } from './models';

export const listCollections = async (cursor?: string): Promise<Page<Collection>> =>
  (await http.get('/collections', { params: query({ cursor, limit: 100 }) })).data;

export const getCollection = async (id: string): Promise<Collection> =>
  (await http.get(`/collections/${id}`)).data;

export const createCollection = async (body: {
  name: string;
  description: string | null;
}): Promise<Collection> => (await http.post('/collections', body)).data;

export const updateCollection = async (
  id: string,
  body: { name: string; description: string | null }
): Promise<Collection> => (await http.patch(`/collections/${id}`, body)).data;

export const deleteCollection = async (id: string): Promise<void> => {
  await http.delete(`/collections/${id}`);
};

export const addToCollection = async (id: string, ids: string[]): Promise<void> => {
  await http.post(`/collections/${id}/recordings`, { ids });
};

export const removeFromCollection = async (id: string, ids: string[]): Promise<void> => {
  await http.delete(`/collections/${id}/recordings`, { data: { ids } });
};

export const clusterCollection = async (id: string, threshold: number): Promise<Job> =>
  (await http.post(`/collections/${id}/cluster`, { threshold })).data;

export type AlignMethod = 'correlation' | 'transient' | 'timestamp';

export const alignCollection = async (id: string, method: AlignMethod): Promise<Job> =>
  (await http.post(`/collections/${id}/align`, { method })).data;
