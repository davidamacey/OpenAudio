import type * as api from './types';
import { http } from './client';
import type { Limits, ModelInfo, Readiness, Settings, SoundTools, SystemInfo } from './models';

export const getHealth = async (): Promise<Readiness> =>
  (
    await http.get<api.Readiness>('/health/ready', {
      baseURL: '',
      // "Not ready" is an answer to show, not a failed request.
      validateStatus: (s) => s === 200 || s === 503,
    })
  ).data;

export const getSystem = async (): Promise<SystemInfo> =>
  (await http.get<api.SystemInfo>('/system')).data;

export const listModels = async (): Promise<ModelInfo[]> =>
  (await http.get<api.ModelInfo[]>('/models')).data;

/** Whether the audio engine can clean and separate now, and why not. */
export const getSoundTools = async (): Promise<SoundTools> =>
  (await http.get<api.SoundTools>('/sound-tools')).data;

export const getLimits = async (): Promise<Limits> => (await http.get<api.Limits>('/limits')).data;

export const getSettings = async (): Promise<Settings> =>
  (await http.get<api.AnalysisSettings>('/settings')).data;

export const putSettings = async (body: Settings): Promise<Settings> =>
  (await http.put<api.AnalysisSettings>('/settings', body)).data;
