import {
  fetchSettings,
  saveSettings as apiSave,
  type ApiAppSettings,
} from "$lib/api/settings";

const STORAGE_KEY = "openaudio-settings";

// ---- Frontend interfaces (camelCase for Svelte bindings) ----

export interface AnalysisModelSettings {
  diarization: {
    enabled: boolean;
    minSpeakers: number;
    maxSpeakers: number;
  };
  eventDetection: {
    enabled: boolean;
    model: "yamnet" | "beats" | "ast";
    confidenceThreshold: number;
  };
  separation: {
    enabled: boolean;
    model: "sam_audio";
    samModelSize: "small" | "base" | "large";
    chunkDuration: number;
  };
  enhancement: {
    enabled: boolean;
    noiseReduction: number;
  };
  emotionDetection: {
    enabled: boolean;
    useDiarization: boolean;
  };
  vad: {
    enabled: boolean;
    threshold: number;
  };
}

export interface AudioProcessingSettings {
  sampleRate: number;
  channels: number;
  chunkDuration: number;
}

export interface ExportSettings {
  format: "wav" | "mp3" | "flac" | "ogg";
  sampleRate: number;
  bitDepth: 16 | 24 | 32;
}

export interface GpuSettings {
  useFp16: boolean;
  useBf16: boolean;
  gpuMemoryFraction: number;
}

export interface AnalysisToggles {
  enableBpm: boolean;
  enableKey: boolean;
  enableLoudness: boolean;
}

export interface AppSettings {
  analysisModels: AnalysisModelSettings;
  audioProcessing: AudioProcessingSettings;
  export: ExportSettings;
  gpu: GpuSettings;
  analysisToggles: AnalysisToggles;
}

// ---- Defaults ----

const defaults: AppSettings = {
  analysisModels: {
    diarization: { enabled: true, minSpeakers: 1, maxSpeakers: 10 },
    eventDetection: {
      enabled: true,
      model: "yamnet",
      confidenceThreshold: 0.5,
    },
    separation: {
      enabled: true,
      model: "sam_audio",
      samModelSize: "base",
      chunkDuration: 25,
    },
    enhancement: { enabled: false, noiseReduction: 0.5 },
    emotionDetection: { enabled: false, useDiarization: true },
    vad: { enabled: false, threshold: 0.5 },
  },
  audioProcessing: {
    sampleRate: 16000,
    channels: 1,
    chunkDuration: 30,
  },
  export: {
    format: "wav",
    sampleRate: 44100,
    bitDepth: 16,
  },
  gpu: {
    useFp16: true,
    useBf16: false,
    gpuMemoryFraction: 0.9,
  },
  analysisToggles: {
    enableBpm: true,
    enableKey: true,
    enableLoudness: true,
  },
};

// ---- Mapping: API (snake_case) <-> Store (camelCase) ----

function mapApiToStore(api: ApiAppSettings): AppSettings {
  return {
    analysisModels: {
      diarization: {
        enabled: api.analysis_models.diarization.enabled,
        minSpeakers: api.analysis_models.diarization.min_speakers,
        maxSpeakers: api.analysis_models.diarization.max_speakers,
      },
      eventDetection: {
        enabled: api.analysis_models.event_detection.enabled,
        model: api.analysis_models.event_detection.model as
          | "yamnet"
          | "beats"
          | "ast",
        confidenceThreshold:
          api.analysis_models.event_detection.confidence_threshold,
      },
      separation: {
        enabled: api.analysis_models.separation.enabled,
        model: api.analysis_models.separation.model as "sam_audio",
        samModelSize: api.analysis_models.separation.sam_model_size as
          | "small"
          | "base"
          | "large",
        chunkDuration: api.analysis_models.separation.chunk_duration,
      },
      enhancement: {
        enabled: api.analysis_models.enhancement.enabled,
        noiseReduction: api.analysis_models.enhancement.noise_reduction,
      },
      emotionDetection: {
        enabled: api.analysis_models.emotion_detection.enabled,
        useDiarization: api.analysis_models.emotion_detection.use_diarization,
      },
      vad: {
        enabled: api.analysis_models.vad.enabled,
        threshold: api.analysis_models.vad.threshold,
      },
    },
    audioProcessing: {
      sampleRate: api.audio_processing.sample_rate,
      channels: api.audio_processing.channels,
      chunkDuration: api.audio_processing.chunk_duration,
    },
    export: {
      format: api.export.format as "wav" | "mp3" | "flac" | "ogg",
      sampleRate: api.export.sample_rate,
      bitDepth: api.export.bit_depth as 16 | 24 | 32,
    },
    gpu: {
      useFp16: api.gpu.use_fp16,
      useBf16: api.gpu.use_bf16,
      gpuMemoryFraction: api.gpu.gpu_memory_fraction,
    },
    analysisToggles: {
      enableBpm: api.analysis_toggles.enable_bpm,
      enableKey: api.analysis_toggles.enable_key,
      enableLoudness: api.analysis_toggles.enable_loudness,
    },
  };
}

function mapStoreToApi(s: AppSettings): ApiAppSettings {
  return {
    analysis_models: {
      diarization: {
        enabled: s.analysisModels.diarization.enabled,
        min_speakers: s.analysisModels.diarization.minSpeakers,
        max_speakers: s.analysisModels.diarization.maxSpeakers,
      },
      event_detection: {
        enabled: s.analysisModels.eventDetection.enabled,
        model: s.analysisModels.eventDetection.model,
        confidence_threshold:
          s.analysisModels.eventDetection.confidenceThreshold,
      },
      separation: {
        enabled: s.analysisModels.separation.enabled,
        model: s.analysisModels.separation.model,
        sam_model_size: s.analysisModels.separation.samModelSize,
        chunk_duration: s.analysisModels.separation.chunkDuration,
      },
      enhancement: {
        enabled: s.analysisModels.enhancement.enabled,
        noise_reduction: s.analysisModels.enhancement.noiseReduction,
      },
      emotion_detection: {
        enabled: s.analysisModels.emotionDetection.enabled,
        use_diarization: s.analysisModels.emotionDetection.useDiarization,
      },
      vad: {
        enabled: s.analysisModels.vad.enabled,
        threshold: s.analysisModels.vad.threshold,
      },
    },
    audio_processing: {
      sample_rate: s.audioProcessing.sampleRate,
      channels: s.audioProcessing.channels,
      chunk_duration: s.audioProcessing.chunkDuration,
    },
    export: {
      format: s.export.format,
      sample_rate: s.export.sampleRate,
      bit_depth: s.export.bitDepth,
    },
    gpu: {
      use_fp16: s.gpu.useFp16,
      use_bf16: s.gpu.useBf16,
      gpu_memory_fraction: s.gpu.gpuMemoryFraction,
    },
    analysis_toggles: {
      enable_bpm: s.analysisToggles.enableBpm,
      enable_key: s.analysisToggles.enableKey,
      enable_loudness: s.analysisToggles.enableLoudness,
    },
  };
}

// ---- localStorage helpers (fast cache while API loads) ----

function loadFromStorage(): AppSettings {
  if (typeof localStorage === "undefined") return structuredClone(defaults);

  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return structuredClone(defaults);
    const parsed = JSON.parse(raw);
    return {
      analysisModels: {
        diarization: {
          ...defaults.analysisModels.diarization,
          ...parsed.analysisModels?.diarization,
        },
        eventDetection: {
          ...defaults.analysisModels.eventDetection,
          ...parsed.analysisModels?.eventDetection,
        },
        separation: {
          ...defaults.analysisModels.separation,
          ...parsed.analysisModels?.separation,
        },
        enhancement: {
          ...defaults.analysisModels.enhancement,
          ...parsed.analysisModels?.enhancement,
        },
        emotionDetection: {
          ...defaults.analysisModels.emotionDetection,
          ...parsed.analysisModels?.emotionDetection,
        },
        vad: {
          ...defaults.analysisModels.vad,
          ...parsed.analysisModels?.vad,
        },
      },
      audioProcessing: {
        ...defaults.audioProcessing,
        ...parsed.audioProcessing,
      },
      export: { ...defaults.export, ...parsed.export },
      gpu: { ...defaults.gpu, ...parsed.gpu },
      analysisToggles: {
        ...defaults.analysisToggles,
        ...parsed.analysisToggles,
      },
    };
  } catch {
    return structuredClone(defaults);
  }
}

function saveToStorage(settings: AppSettings) {
  if (typeof localStorage === "undefined") return;
  localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
}

// ---- Store ----

let _debounceTimer: ReturnType<typeof setTimeout> | null = null;

function createSettingsStore() {
  let state = $state<AppSettings>(loadFromStorage());
  let loading = $state(false);
  let error = $state<string | null>(null);
  let initialized = $state(false);

  async function init() {
    if (initialized || loading) return;
    loading = true;
    try {
      const apiSettings = await fetchSettings();
      const mapped = mapApiToStore(apiSettings);
      state.analysisModels = mapped.analysisModels;
      state.audioProcessing = mapped.audioProcessing;
      state.export = mapped.export;
      state.gpu = mapped.gpu;
      state.analysisToggles = mapped.analysisToggles;
      saveToStorage(state);
      initialized = true;
      error = null;
    } catch (e: any) {
      error =
        e?.message ||
        (e instanceof Error ? e.message : "Failed to load settings");
      // Fall back to localStorage values (already loaded)
    } finally {
      loading = false;
    }
  }

  function retry() {
    initialized = false;
    error = null;
    init();
  }

  function save() {
    // Immediately persist to localStorage for instant UI feedback
    saveToStorage(state);

    // Debounce the API call (500ms)
    if (_debounceTimer) clearTimeout(_debounceTimer);
    _debounceTimer = setTimeout(async () => {
      try {
        const apiPayload = mapStoreToApi(state);
        await apiSave(apiPayload);
        error = null;
      } catch (e) {
        error = e instanceof Error ? e.message : "Failed to save settings";
      }
    }, 500);
  }

  async function resetToDefaults() {
    const fresh = structuredClone(defaults);
    state.analysisModels = fresh.analysisModels;
    state.audioProcessing = fresh.audioProcessing;
    state.export = fresh.export;
    state.gpu = fresh.gpu;
    state.analysisToggles = fresh.analysisToggles;
    saveToStorage(state);
    try {
      await apiSave(mapStoreToApi(fresh));
      error = null;
    } catch (e) {
      error = e instanceof Error ? e.message : "Failed to reset settings";
    }
  }

  return {
    get analysisModels() {
      return state.analysisModels;
    },
    set analysisModels(v: AnalysisModelSettings) {
      state.analysisModels = v;
      save();
    },
    get audioProcessing() {
      return state.audioProcessing;
    },
    set audioProcessing(v: AudioProcessingSettings) {
      state.audioProcessing = v;
      save();
    },
    get export() {
      return state.export;
    },
    set export(v: ExportSettings) {
      state.export = v;
      save();
    },
    get gpu() {
      return state.gpu;
    },
    set gpu(v: GpuSettings) {
      state.gpu = v;
      save();
    },
    get analysisToggles() {
      return state.analysisToggles;
    },
    set analysisToggles(v: AnalysisToggles) {
      state.analysisToggles = v;
      save();
    },
    get loading() {
      return loading;
    },
    get error() {
      return error;
    },
    get initialized() {
      return initialized;
    },
    init,
    retry,
    save,
    resetToDefaults,
  };
}

export const settingsStore = createSettingsStore();
