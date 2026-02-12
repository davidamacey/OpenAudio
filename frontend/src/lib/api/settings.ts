import { get, put } from "./client";

// ---- API response types (snake_case, matching backend schema) ----

export interface ApiDiarizationSettings {
  enabled: boolean;
  min_speakers: number;
  max_speakers: number;
}

export interface ApiEventDetectionSettings {
  enabled: boolean;
  model: "yamnet" | "beats" | "ast";
  confidence_threshold: number;
}

export interface ApiEmotionDetectionSettings {
  enabled: boolean;
  use_diarization: boolean;
}

export interface ApiVadSettings {
  enabled: boolean;
  threshold: number;
}

export interface ApiSeparationSettings {
  enabled: boolean;
  model: "sam_audio" | "demucs";
  sam_model_size: "small" | "base" | "large";
  chunk_duration: number;
}

export interface ApiEnhancementSettings {
  enabled: boolean;
  noise_reduction: number;
}

export interface ApiAnalysisModelSettings {
  diarization: ApiDiarizationSettings;
  event_detection: ApiEventDetectionSettings;
  separation: ApiSeparationSettings;
  enhancement: ApiEnhancementSettings;
  emotion_detection: ApiEmotionDetectionSettings;
  vad: ApiVadSettings;
}

export interface ApiAudioProcessingSettings {
  sample_rate: number;
  channels: number;
  chunk_duration: number;
}

export interface ApiExportSettings {
  format: "wav" | "mp3" | "flac" | "ogg";
  sample_rate: number;
  bit_depth: 16 | 24 | 32;
}

export interface ApiGpuSettings {
  use_fp16: boolean;
  use_bf16: boolean;
  gpu_memory_fraction: number;
}

export interface ApiAnalysisToggles {
  enable_bpm: boolean;
  enable_key: boolean;
  enable_loudness: boolean;
}

export interface ApiAppSettings {
  analysis_models: ApiAnalysisModelSettings;
  audio_processing: ApiAudioProcessingSettings;
  export: ApiExportSettings;
  gpu: ApiGpuSettings;
  analysis_toggles: ApiAnalysisToggles;
}

export async function fetchSettings(): Promise<ApiAppSettings> {
  return get<ApiAppSettings>("/settings");
}

export async function saveSettings(
  settings: Partial<ApiAppSettings>,
): Promise<ApiAppSettings> {
  return put<ApiAppSettings>("/settings", settings);
}
