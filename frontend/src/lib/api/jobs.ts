import { API_BASE, http, query } from './client';
import type { ExportRequest, Job, JobKind, JobStatus, Page } from './models';

export interface JobFilters {
  status?: JobStatus | '';
  recording?: string;
  kind?: JobKind | '';
  cursor?: string;
  limit?: number;
}

export const listJobs = async (filters: JobFilters = {}): Promise<Page<Job>> =>
  (await http.get('/jobs', { params: query(filters) })).data;

export const getJob = async (id: string): Promise<Job> => (await http.get(`/jobs/${id}`)).data;

export const cancelJob = async (id: string): Promise<Job> =>
  (await http.post(`/jobs/${id}/cancel`)).data;

export const retryJob = async (id: string): Promise<Job> =>
  (await http.post(`/jobs/${id}/retry`)).data;

export const createExport = async (body: ExportRequest): Promise<Job> =>
  (await http.post('/exports', body)).data;

export const outputUrl = (id: string): string => `${API_BASE}/outputs/${id}/download`;
