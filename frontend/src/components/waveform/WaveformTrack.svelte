<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import WaveSurfer from "wavesurfer.js";

  function portal(node: HTMLElement) {
    document.body.appendChild(node);
    return { destroy() { node.remove(); } };
  }
  import {
    Volume2,
    VolumeX,
    Headphones,
    MoreHorizontal,
    Wand2,
    Sparkles,
    Scissors as SplitIcon,
    Download,
  } from "lucide-svelte";
  import { playbackStore } from "$lib/stores/playback.svelte";
  import { selectionStore } from "$lib/stores/selection.svelte";
  import type {
    AudioFile,
    TrackAlignment,
  } from "$lib/types/collection";
  import { getFileStreamUrl } from "$lib/api/files";

  interface Props {
    file: AudioFile;
    alignment: TrackAlignment;
    color?: string;
    height?: number;
    pixelsPerSecond?: number;
    isPrimaryTrack?: boolean;
    selectedForExport?: boolean;
    onalignmentchange?: (alignment: Partial<TrackAlignment>) => void;
    onexportselect?: () => void;
    onactionmenu?: (action: string, fileId: string) => void;
  }

  let {
    file,
    alignment,
    color = "#3b82f6",
    height = 80,
    pixelsPerSecond = 100,
    isPrimaryTrack = false,
    selectedForExport = false,
    onalignmentchange,
    onexportselect,
    onactionmenu,
  }: Props = $props();

  let containerElement: HTMLDivElement;
  let wavesurfer: WaveSurfer | null = null;
  let isReady = $state(false);
  let loadError = $state<string | null>(null);
  let isLoading = $state(true);
  let retryCount = $state(0);
  let localVolume = $state(1);
  let actionMenuOpen = $state(false);
  let menuButtonEl: HTMLButtonElement;
  let menuPosition = $state({ top: 0, left: 0 });

  $effect(() => {
    localVolume = alignment.gain;
  });

  const isMuted = $derived(alignment.muted);
  const isSolo = $derived(alignment.solo);
  const effectiveVolume = $derived(isMuted ? 0 : localVolume);
  const MAX_RETRIES = 3;

  async function loadAudio() {
    if (!wavesurfer) return;
    isLoading = true;
    loadError = null;

    try {
      if (file.url) {
        wavesurfer.load(file.url);
      } else {
        const streamUrl = await getFileStreamUrl(file.id);
        wavesurfer.load(streamUrl);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to load audio";
      console.error("Failed to load audio stream URL:", err);
      loadError = msg;
      isLoading = false;
    }
  }

  function retryLoad() {
    if (retryCount < MAX_RETRIES) {
      retryCount++;
      loadError = null;
      loadAudio();
    }
  }

  onMount(() => {
    if (!containerElement) return;

    wavesurfer = WaveSurfer.create({
      container: containerElement,
      waveColor: color + "80",
      progressColor: color,
      cursorColor: "#f59e0b",
      cursorWidth: 2,
      height,
      barWidth: 2,
      barGap: 1,
      barRadius: 2,
      normalize: true,
      interact: false,
      fillParent: false,
      hideScrollbar: true,
      minPxPerSec: pixelsPerSecond,
    });

    // Load audio
    loadAudio();

    wavesurfer.on("ready", () => {
      isReady = true;
      isLoading = false;
      loadError = null;
      playbackStore.setDuration(wavesurfer!.getDuration());
    });

    wavesurfer.on("error", (err) => {
      console.error("WaveSurfer error:", err);
      isLoading = false;
      loadError = typeof err === "string" ? err : "Audio decode failed";
    });

    wavesurfer.on("audioprocess", (time) => {
      if (isPrimaryTrack) {
        playbackStore.setCurrentTime(time);
      }
    });

    wavesurfer.on("finish", () => {
      if (isPrimaryTrack) {
        playbackStore.pause();
      }
    });

    // Sync playback state to WaveSurfer. Time updates are batched via
    // requestAnimationFrame so rapid seek calls (e.g. scrubbing) only
    // trigger one setTime() per frame for smooth cursor tracking.
    let rafId: number | null = null;
    let pendingTime: number | null = null;

    const unsubscribe = playbackStore.subscribe((state) => {
      if (!wavesurfer || !isReady) return;

      if (state.isPlaying && !wavesurfer.isPlaying()) {
        // Sync position immediately before starting playback so the
        // cursor doesn't lag behind the caret after scrubbing.
        if (rafId !== null) {
          cancelAnimationFrame(rafId);
          rafId = null;
        }
        pendingTime = null;
        wavesurfer.setTime(state.currentTime);
        wavesurfer.play();
      } else if (!state.isPlaying && wavesurfer.isPlaying()) {
        wavesurfer.pause();
      }

      // Batch seek updates while paused or during playback time sync
      pendingTime = state.currentTime;
      if (rafId === null) {
        rafId = requestAnimationFrame(() => {
          rafId = null;
          if (pendingTime !== null && wavesurfer) {
            const cur = wavesurfer.getCurrentTime();
            if (Math.abs(cur - pendingTime) > 0.001) {
              wavesurfer.setTime(pendingTime);
            }
          }
        });
      }
    });

    return () => {
      unsubscribe();
      if (rafId !== null) cancelAnimationFrame(rafId);
    };
  });

  onDestroy(() => {
    wavesurfer?.destroy();
  });

  $effect(() => {
    if (wavesurfer && isReady) {
      wavesurfer.setVolume(effectiveVolume);
    }
  });

  $effect(() => {
    if (wavesurfer && isReady) {
      wavesurfer.zoom(pixelsPerSecond);
    }
  });

  function toggleMute() {
    onalignmentchange?.({ muted: !isMuted });
  }

  function toggleSolo() {
    onalignmentchange?.({ solo: !isSolo });
  }

  function handleVolumeChange(event: Event) {
    const target = event.target as HTMLInputElement;
    localVolume = parseFloat(target.value);
    onalignmentchange?.({ gain: localVolume });
  }

  function handleAction(action: string) {
    actionMenuOpen = false;
    onactionmenu?.(action, file.id);
  }
</script>

<div
  class="timeline-track bg-gray-800/30 overflow-hidden transition-all duration-150 {playbackStore.isPlaying ? 'ring-1 ring-primary-500/20' : ''}"
>
  <div class="flex items-center">
    <!-- Track Controls -->
    <div
      class="flex-shrink-0 w-48 px-3 py-1 border-r border-gray-700 bg-gray-800/80 flex flex-col justify-center sticky left-0 z-10 overflow-hidden"
      style="height: {height}px"
    >
      <div class="flex items-center gap-1 mb-1">
        <p
          class="text-xs font-medium text-white truncate flex-1"
          title={file.originalFilename}
        >
          {file.originalFilename}
        </p>

        <!-- Export Checkbox -->
        <input
          type="checkbox"
          checked={selectedForExport}
          onchange={onexportselect}
          class="w-3 h-3 rounded border-gray-600 bg-gray-700 text-primary-500 focus:ring-primary-500/20 flex-shrink-0"
          title="Select for export"
        />
      </div>

      <div class="flex items-center gap-1">
        <!-- Mute Button -->
        <button
          type="button"
          class="p-0.5 rounded transition-colors {isMuted
            ? 'bg-red-500/20 text-red-400'
            : 'hover:bg-gray-700 text-gray-400 hover:text-white'}"
          onclick={toggleMute}
          title={isMuted ? "Unmute" : "Mute"}
        >
          {#if isMuted}
            <VolumeX class="w-3.5 h-3.5" />
          {:else}
            <Volume2 class="w-3.5 h-3.5" />
          {/if}
        </button>

        <!-- Solo Button -->
        <button
          type="button"
          class="p-0.5 rounded transition-colors {isSolo
            ? 'bg-yellow-500/20 text-yellow-400'
            : 'hover:bg-gray-700 text-gray-400 hover:text-white'}"
          onclick={toggleSolo}
          title={isSolo ? "Unsolo" : "Solo"}
        >
          <Headphones class="w-3.5 h-3.5" />
        </button>

        <!-- Volume Slider -->
        <input
          type="range"
          min="0"
          max="1"
          step="0.01"
          value={localVolume}
          oninput={handleVolumeChange}
          class="w-12 h-0.5 bg-gray-700 rounded-full appearance-none cursor-pointer
                 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:w-1.5 [&::-webkit-slider-thumb]:h-1.5
                 [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-white"
          disabled={isMuted}
        />

        <!-- Action Menu -->
        <div class="ml-auto">
          <button
            bind:this={menuButtonEl}
            type="button"
            class="p-0.5 rounded hover:bg-gray-700 text-gray-500 hover:text-white transition-colors"
            onclick={(e) => {
              e.stopPropagation();
              if (!actionMenuOpen && menuButtonEl) {
                const rect = menuButtonEl.getBoundingClientRect();
                menuPosition = { top: rect.bottom + 4, left: rect.right - 176 };
              }
              actionMenuOpen = !actionMenuOpen;
            }}
            title="Track actions"
          >
            <MoreHorizontal class="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>

    <!-- Waveform Area -->
    <div class="flex-1 relative overflow-hidden" style="height: {height}px">
      <!-- Waveform -->
      <div
        class="relative"
        style="height: {height}px; padding-left: {Math.max(0, (alignment.offset || 0) * pixelsPerSecond)}px"
      >
        {#if loadError}
          <div
            class="absolute inset-0 flex items-center justify-center z-10 bg-gray-800/80"
          >
            <div class="text-center">
              <p class="text-red-400 text-sm mb-2">{loadError}</p>
              {#if retryCount < MAX_RETRIES}
                <button
                  type="button"
                  class="px-3 py-1 text-xs bg-gray-700 hover:bg-gray-600 text-gray-300 rounded transition-colors"
                  onclick={retryLoad}
                >
                  Retry ({MAX_RETRIES - retryCount} left)
                </button>
              {:else}
                <p class="text-gray-500 text-xs">
                  Check that the file exists and services are running
                </p>
              {/if}
            </div>
          </div>
        {:else if isLoading && !isReady}
          <div class="absolute inset-0 flex items-center justify-center z-10">
            <div class="flex items-center gap-2 text-gray-400">
              <svg class="w-4 h-4 animate-spin" viewBox="0 0 24 24" fill="none">
                <circle
                  class="opacity-25"
                  cx="12"
                  cy="12"
                  r="10"
                  stroke="currentColor"
                  stroke-width="4"
                ></circle>
                <path
                  class="opacity-75"
                  fill="currentColor"
                  d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
                ></path>
              </svg>
              <span class="text-sm">Loading waveform...</span>
            </div>
          </div>
        {/if}

        <div bind:this={containerElement} class="w-full h-full"></div>
      </div>
    </div>
  </div>
</div>

<!-- Action menu portalled to document.body to escape all overflow clipping -->
{#if actionMenuOpen}
  <div
    use:portal
    class="fixed w-44 py-1 bg-gray-800 border border-gray-700 rounded-lg shadow-xl"
    style="top: {menuPosition.top}px; left: {menuPosition.left}px; z-index: 9999"
  >
    <button
      type="button"
      class="flex items-center gap-2 w-full px-3 py-2 text-sm text-gray-300 hover:bg-gray-700 hover:text-white"
      onclick={() => handleAction("enhance")}
    >
      <Sparkles class="w-4 h-4" />
      Enhance
    </button>
    <button
      type="button"
      class="flex items-center gap-2 w-full px-3 py-2 text-sm text-gray-300 hover:bg-gray-700 hover:text-white"
      onclick={() => handleAction("separate")}
    >
      <SplitIcon class="w-4 h-4" />
      Separate
    </button>
    <button
      type="button"
      class="flex items-center gap-2 w-full px-3 py-2 text-sm text-gray-300 hover:bg-gray-700 hover:text-white"
      onclick={() => handleAction("analyze")}
    >
      <Wand2 class="w-4 h-4" />
      Analyze
    </button>
    <button
      type="button"
      class="flex items-center gap-2 w-full px-3 py-2 text-sm text-gray-300 hover:bg-gray-700 hover:text-white"
      onclick={() => handleAction("export")}
    >
      <Download class="w-4 h-4" />
      Export Region
    </button>
  </div>
{/if}

<!-- Close action menu on outside click -->
<svelte:window
  onclick={() => {
    actionMenuOpen = false;
  }}
/>
