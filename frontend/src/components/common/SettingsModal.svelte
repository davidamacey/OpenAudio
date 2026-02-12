<script lang="ts">
  import Modal from "./Modal.svelte";
  import Button from "./Button.svelte";
  import { settingsStore } from "$lib/stores/settings.svelte";
  import {
    Cpu,
    AudioLines,
    Download,
    Gauge,
    Loader2,
    Users,
    Calendar,
    Scissors,
    Heart,
    Activity,
    Sparkles,
  } from "lucide-svelte";

  interface Props {
    open: boolean;
  }

  let { open = $bindable(false) }: Props = $props();

  type TabId = "speech" | "events" | "separation" | "audio" | "export" | "gpu";

  let activeTab = $state<TabId>("speech");

  const tabs: { id: TabId; label: string; icon: typeof Cpu }[] = [
    { id: "speech", label: "Speech Analysis", icon: Users },
    { id: "events", label: "Event Detection", icon: Calendar },
    { id: "separation", label: "Separation & Enhancement", icon: Scissors },
    { id: "audio", label: "Audio Processing", icon: Cpu },
    { id: "export", label: "Export Defaults", icon: Download },
    { id: "gpu", label: "GPU / Performance", icon: Gauge },
  ];

  // Fetch settings from API when the modal opens
  $effect(() => {
    if (open) {
      settingsStore.init();
    }
  });

  function handleReset() {
    settingsStore.resetToDefaults();
  }

  function handleChange() {
    settingsStore.save();
  }
</script>

<Modal bind:open title="Settings" size="full">
  {#if settingsStore.loading}
    <div class="flex items-center justify-center min-h-[400px] text-gray-400">
      <Loader2 class="w-6 h-6 animate-spin mr-2" />
      <span>Loading settings...</span>
    </div>
  {:else}
    {#if settingsStore.error}
      <div class="mb-4 px-3 py-2 rounded-lg bg-red-900/30 border border-red-700/50 text-red-300 text-sm flex items-center justify-between">
        <span>{settingsStore.error}</span>
        <button
          type="button"
          class="ml-3 px-2 py-1 text-xs bg-red-800/50 hover:bg-red-700/50 rounded transition-colors"
          onclick={() => settingsStore.retry()}
        >
          Retry
        </button>
      </div>
    {/if}

    <div class="flex gap-6 min-h-[500px]">
      <!-- Sidebar Navigation (macOS-style) -->
      <nav class="w-56 flex-shrink-0 border-r border-gray-800 pr-6">
        <div class="space-y-1">
          {#each tabs as tab}
            {@const Icon = tab.icon}
            <button
              type="button"
              class="w-full flex items-center gap-3 px-4 py-2.5 rounded-lg text-sm font-medium transition-all
                     {activeTab === tab.id
                ? 'bg-primary-600/20 text-primary-300 border border-primary-500/30'
                : 'text-gray-300 hover:bg-gray-800 hover:text-white'}"
              onclick={() => (activeTab = tab.id)}
            >
              <Icon class="w-5 h-5" />
              <span class="text-left">{tab.label}</span>
            </button>
          {/each}
        </div>
      </nav>

      <!-- Content Area -->
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <div class="flex-1 min-w-0 pl-2" onchange={handleChange} oninput={handleChange}>
        {#if activeTab === "speech"}
          <div class="space-y-6">
            <div class="mb-6">
              <h2 class="text-lg font-semibold text-white mb-1">Speech Analysis</h2>
              <p class="text-sm text-gray-400">PyAnnote v4, Emotion2Vec+, Silero VAD</p>
            </div>

            <!-- Diarization -->
            <fieldset>
              <div class="flex items-center justify-between mb-3">
                <div>
                  <legend class="text-sm font-medium text-white">Speaker Diarization</legend>
                  <p class="text-xs text-gray-500 mt-0.5">PyAnnote v4 + WeSpeaker</p>
                </div>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input
                    type="checkbox"
                    class="sr-only peer"
                    bind:checked={settingsStore.analysisModels.diarization.enabled}
                  />
                  <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
                </label>
              </div>
              <div class="grid grid-cols-2 gap-4">
                <div>
                  <label class="block text-xs text-gray-400 mb-1" for="minSpeakers">Min Speakers</label>
                  <input
                    id="minSpeakers"
                    type="number"
                    min="1"
                    max="20"
                    class="input text-sm"
                    bind:value={settingsStore.analysisModels.diarization.minSpeakers}
                  />
                </div>
                <div>
                  <label class="block text-xs text-gray-400 mb-1" for="maxSpeakers">Max Speakers</label>
                  <input
                    id="maxSpeakers"
                    type="number"
                    min="1"
                    max="20"
                    class="input text-sm"
                    bind:value={settingsStore.analysisModels.diarization.maxSpeakers}
                  />
                </div>
              </div>
            </fieldset>

            <!-- Emotion Detection -->
            <fieldset>
              <div class="flex items-center justify-between mb-3">
                <div>
                  <legend class="text-sm font-medium text-white">Emotion Detection</legend>
                  <p class="text-xs text-gray-500 mt-0.5">Emotion2Vec+ Large (~1 GB VRAM)</p>
                </div>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input
                    type="checkbox"
                    class="sr-only peer"
                    bind:checked={settingsStore.analysisModels.emotionDetection.enabled}
                  />
                  <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
                </label>
              </div>
              <div class="flex items-center justify-between">
                <span class="text-sm text-gray-300">Use diarization segments</span>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input
                    type="checkbox"
                    class="sr-only peer"
                    bind:checked={settingsStore.analysisModels.emotionDetection.useDiarization}
                  />
                  <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
                </label>
              </div>
            </fieldset>

            <!-- VAD -->
            <fieldset>
              <div class="flex items-center justify-between mb-3">
                <div>
                  <legend class="text-sm font-medium text-white">Voice Activity Detection</legend>
                  <p class="text-xs text-gray-500 mt-0.5">Silero VAD v6 (CPU-only)</p>
                </div>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input
                    type="checkbox"
                    class="sr-only peer"
                    bind:checked={settingsStore.analysisModels.vad.enabled}
                  />
                  <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
                </label>
              </div>
              <div>
                <label class="block text-xs text-gray-400 mb-1" for="vadThreshold">Threshold: {settingsStore.analysisModels.vad.threshold.toFixed(2)}</label>
                <input
                  id="vadThreshold"
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  class="w-full accent-primary-500"
                  bind:value={settingsStore.analysisModels.vad.threshold}
                />
              </div>
            </fieldset>
          </div>
        {:else if activeTab === "events"}
          <div class="space-y-6">
            <div class="mb-6">
              <h2 class="text-lg font-semibold text-white mb-1">Event Detection & Audio Classification</h2>
              <p class="text-sm text-gray-400">YAMNet, BEATs, AST, Essentia</p>
            </div>

            <!-- Event Detection -->
            <fieldset>
              <div class="flex items-center justify-between mb-3">
                <div>
                  <legend class="text-sm font-medium text-white">Sound Event Detection</legend>
                  <p class="text-xs text-gray-500 mt-0.5">527-class audio event classification</p>
                </div>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input
                    type="checkbox"
                    class="sr-only peer"
                    bind:checked={settingsStore.analysisModels.eventDetection.enabled}
                  />
                  <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
                </label>
              </div>
              <div class="space-y-4">
                <div>
                  <label class="block text-xs text-gray-400 mb-1" for="eventModel">Detection Model</label>
                  <select
                    id="eventModel"
                    class="input text-sm"
                    bind:value={settingsStore.analysisModels.eventDetection.model}
                  >
                    <option value="yamnet">YAMNet (&lt;1 GB VRAM)</option>
                    <option value="beats">BEATs (~400 MB VRAM)</option>
                    <option value="ast">AST (~1 GB VRAM)</option>
                  </select>
                </div>
                <div>
                  <label class="block text-xs text-gray-400 mb-1" for="confidence">Confidence Threshold: {settingsStore.analysisModels.eventDetection.confidenceThreshold.toFixed(2)}</label>
                  <input
                    id="confidence"
                    type="range"
                    min="0"
                    max="1"
                    step="0.05"
                    class="w-full accent-primary-500"
                    bind:value={settingsStore.analysisModels.eventDetection.confidenceThreshold}
                  />
                </div>
              </div>
            </fieldset>

            <!-- Analysis Toggles -->
            <fieldset>
              <legend class="text-sm font-medium text-white mb-3">Audio Features</legend>
              <p class="text-xs text-gray-500 mb-4">Extract musical and audio characteristics.</p>
              <div class="space-y-3">
                <div class="flex items-center justify-between">
                  <span class="text-sm text-gray-300">BPM Detection</span>
                  <label class="relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      class="sr-only peer"
                      bind:checked={settingsStore.analysisToggles.enableBpm}
                    />
                    <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
                  </label>
                </div>
                <div class="flex items-center justify-between">
                  <span class="text-sm text-gray-300">Key Detection</span>
                  <label class="relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      class="sr-only peer"
                      bind:checked={settingsStore.analysisToggles.enableKey}
                    />
                    <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
                  </label>
                </div>
                <div class="flex items-center justify-between">
                  <span class="text-sm text-gray-300">Loudness Analysis</span>
                  <label class="relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      class="sr-only peer"
                      bind:checked={settingsStore.analysisToggles.enableLoudness}
                    />
                    <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
                  </label>
                </div>
              </div>
            </fieldset>
          </div>
        {:else if activeTab === "separation"}
          <div class="space-y-6">
            <div class="mb-6">
              <h2 class="text-lg font-semibold text-white mb-1">Separation & Enhancement</h2>
              <p class="text-sm text-gray-400">SAM Audio, Demucs, DeepFilterNet</p>
            </div>

            <!-- Separation -->
            <fieldset>
              <div class="flex items-center justify-between mb-3">
                <div>
                  <legend class="text-sm font-medium text-white">Source Separation</legend>
                  <p class="text-xs text-gray-500 mt-0.5">Text-guided or stem-based separation</p>
                </div>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input
                    type="checkbox"
                    class="sr-only peer"
                    bind:checked={settingsStore.analysisModels.separation.enabled}
                  />
                  <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
                </label>
              </div>
              <div class="space-y-4">
                <div>
                  <label class="block text-xs text-gray-400 mb-1" for="sepModel">Model</label>
                  <select
                    id="sepModel"
                    class="input text-sm"
                    bind:value={settingsStore.analysisModels.separation.model}
                  >
                    <option value="sam_audio">SAM Audio (recommended)</option>
                    <option value="demucs">Demucs</option>
                  </select>
                </div>
                <div>
                  <label class="block text-xs text-gray-400 mb-1" for="samModelSize">SAM Model Size</label>
                  <select
                    id="samModelSize"
                    class="input text-sm"
                    bind:value={settingsStore.analysisModels.separation.samModelSize}
                  >
                    <option value="small">Small (~3.5 GB VRAM)</option>
                    <option value="base">Base (~5 GB VRAM)</option>
                    <option value="large">Large (~8 GB VRAM)</option>
                  </select>
                </div>
                <div>
                  <label class="block text-xs text-gray-400 mb-1" for="sepChunkDuration">Chunk Duration (seconds)</label>
                  <p class="text-xs text-gray-500 mb-1">Longer chunks use more VRAM but may produce better results.</p>
                  <input
                    id="sepChunkDuration"
                    type="number"
                    min="5"
                    max="120"
                    step="5"
                    class="input text-sm"
                    bind:value={settingsStore.analysisModels.separation.chunkDuration}
                  />
                </div>
              </div>
            </fieldset>

            <!-- Enhancement -->
            <fieldset>
              <div class="flex items-center justify-between mb-3">
                <div>
                  <legend class="text-sm font-medium text-white">Noise Reduction</legend>
                  <p class="text-xs text-gray-500 mt-0.5">DeepFilterNet v3</p>
                </div>
                <label class="relative inline-flex items-center cursor-pointer">
                  <input
                    type="checkbox"
                    class="sr-only peer"
                    bind:checked={settingsStore.analysisModels.enhancement.enabled}
                  />
                  <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
                </label>
              </div>
              <div>
                <label class="block text-xs text-gray-400 mb-1" for="noiseReduction">Noise Reduction: {settingsStore.analysisModels.enhancement.noiseReduction.toFixed(2)}</label>
                <input
                  id="noiseReduction"
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  class="w-full accent-primary-500"
                  bind:value={settingsStore.analysisModels.enhancement.noiseReduction}
                />
              </div>
            </fieldset>
          </div>
        {:else if activeTab === "audio"}
          <div class="space-y-6">
            <div class="mb-6">
              <h2 class="text-lg font-semibold text-white mb-1">Audio Processing</h2>
              <p class="text-sm text-gray-400">Configure default audio processing parameters.</p>
            </div>

            <div>
              <label class="block text-sm font-medium text-white mb-1" for="procSampleRate">Sample Rate (Hz)</label>
              <select id="procSampleRate" class="input text-sm" bind:value={settingsStore.audioProcessing.sampleRate}>
                <option value={8000}>8000</option>
                <option value={16000}>16000</option>
                <option value={22050}>22050</option>
                <option value={44100}>44100</option>
                <option value={48000}>48000</option>
              </select>
            </div>

            <div>
              <label class="block text-sm font-medium text-white mb-1" for="procChannels">Channels</label>
              <select id="procChannels" class="input text-sm" bind:value={settingsStore.audioProcessing.channels}>
                <option value={1}>Mono</option>
                <option value={2}>Stereo</option>
              </select>
            </div>

            <div>
              <label class="block text-sm font-medium text-white mb-1" for="chunkDuration">Chunk Duration (seconds)</label>
              <p class="text-xs text-gray-400 mb-2">Duration of audio chunks for processing. Larger values use more memory.</p>
              <input
                id="chunkDuration"
                type="number"
                min="5"
                max="120"
                step="5"
                class="input text-sm"
                bind:value={settingsStore.audioProcessing.chunkDuration}
              />
            </div>
          </div>
        {:else if activeTab === "export"}
          <div class="space-y-6">
            <div class="mb-6">
              <h2 class="text-lg font-semibold text-white mb-1">Export Defaults</h2>
              <p class="text-sm text-gray-400">Default settings for exporting audio files.</p>
            </div>

            <div>
              <label class="block text-sm font-medium text-white mb-1" for="exportFormat">Format</label>
              <select id="exportFormat" class="input text-sm" bind:value={settingsStore.export.format}>
                <option value="wav">WAV (lossless)</option>
                <option value="flac">FLAC (lossless compressed)</option>
                <option value="mp3">MP3</option>
                <option value="ogg">OGG Vorbis</option>
              </select>
            </div>

            <div>
              <label class="block text-sm font-medium text-white mb-1" for="exportSampleRate">Sample Rate (Hz)</label>
              <select id="exportSampleRate" class="input text-sm" bind:value={settingsStore.export.sampleRate}>
                <option value={16000}>16000</option>
                <option value={22050}>22050</option>
                <option value={44100}>44100</option>
                <option value={48000}>48000</option>
              </select>
            </div>

            <div>
              <label class="block text-sm font-medium text-white mb-1" for="exportBitDepth">Bit Depth</label>
              <select id="exportBitDepth" class="input text-sm" bind:value={settingsStore.export.bitDepth}>
                <option value={16}>16-bit</option>
                <option value={24}>24-bit</option>
                <option value={32}>32-bit</option>
              </select>
            </div>
          </div>
        {:else if activeTab === "gpu"}
          <div class="space-y-6">
            <div class="mb-6">
              <h2 class="text-lg font-semibold text-white mb-1">GPU & Performance</h2>
              <p class="text-sm text-gray-400">Configure GPU memory usage and precision settings.</p>
            </div>

            <div class="flex items-center justify-between">
              <div>
                <p class="text-sm font-medium text-white">Use FP16 (Half Precision)</p>
                <p class="text-xs text-gray-400 mt-1">Reduces VRAM usage. Recommended for most GPUs.</p>
              </div>
              <label class="relative inline-flex items-center cursor-pointer">
                <input
                  type="checkbox"
                  class="sr-only peer"
                  bind:checked={settingsStore.gpu.useFp16}
                />
                <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
              </label>
            </div>

            <div class="flex items-center justify-between">
              <div>
                <p class="text-sm font-medium text-white">Use BF16 (BFloat16)</p>
                <p class="text-xs text-gray-400 mt-1">Better precision than FP16. Requires Ampere+ GPU.</p>
              </div>
              <label class="relative inline-flex items-center cursor-pointer">
                <input
                  type="checkbox"
                  class="sr-only peer"
                  bind:checked={settingsStore.gpu.useBf16}
                />
                <div class="w-9 h-5 bg-gray-600 peer-focus:ring-2 peer-focus:ring-primary-500 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary-600"></div>
              </label>
            </div>

            <div>
              <label class="block text-sm font-medium text-white mb-1" for="gpuMem">GPU Memory Fraction: {settingsStore.gpu.gpuMemoryFraction.toFixed(2)}</label>
              <p class="text-xs text-gray-400 mb-2">Maximum fraction of GPU memory to use. Lower values leave room for other applications.</p>
              <input
                id="gpuMem"
                type="range"
                min="0.3"
                max="1"
                step="0.05"
                class="w-full accent-primary-500"
                bind:value={settingsStore.gpu.gpuMemoryFraction}
              />
            </div>
          </div>
        {/if}
      </div>
    </div>
  {/if}

  {#snippet footer()}
    <Button variant="ghost" onclick={handleReset}>
      Reset to Defaults
    </Button>
    <Button onclick={() => (open = false)}>
      Done
    </Button>
  {/snippet}
</Modal>
