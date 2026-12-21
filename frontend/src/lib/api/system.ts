import { http } from './client';
import type { ModelInfo, Readiness, Settings, SystemInfo } from './models';

export const getHealth = async (): Promise<Readiness> =>
  (
    await http.get('/health/ready', {
      baseURL: '',
      // "Not ready" is an answer to show, not a failed request.
      validateStatus: (s) => s === 200 || s === 503,
    })
  ).data;

export const getSystem = async (): Promise<SystemInfo> => (await http.get('/system')).data;

export const listModels = async (): Promise<ModelInfo[]> => (await http.get('/models')).data;

export const getSettings = async (): Promise<Settings> => (await http.get('/settings')).data;

export const putSettings = async (body: Settings): Promise<Settings> =>
  (await http.put('/settings', body)).data;
