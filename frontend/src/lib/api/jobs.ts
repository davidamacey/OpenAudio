import type * as api from './types';
import { http, query } from './client';
import type { ExportRequest, Job, JobKind, JobStatus, Page } from './models';

export interface JobFilters {
  status?: JobStatus | '';
  recording?: string;
  kind?: JobKind | '';
  cursor?: string;
  limit?: number;
}

export const listJobs = async (filters: JobFilters = {}): Promise<Page<Job>> =>
  (await http.get<api.PageJob>('/jobs', { params: query(filters) })).data;

export const getJob = async (id: string): Promise<Job> =>
  (await http.get<api.Job>(`/jobs/${id}`)).data;

export const cancelJob = async (id: string): Promise<Job> =>
  (await http.post<api.Job>(`/jobs/${id}/cancel`)).data;

export const retryJob = async (id: string): Promise<Job> =>
  (await http.post<api.Job>(`/jobs/${id}/retry`)).data;

export const createExport = async (body: ExportRequest): Promise<Job> =>
  (await http.post<api.Job>('/exports', body)).data;
