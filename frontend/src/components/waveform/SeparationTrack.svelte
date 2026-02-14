<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import WaveSurfer from "wavesurfer.js";
  import { Volume2, VolumeX, Headphones, X, Download, BoxSelect, Play } from "lucide-svelte";
  import { playbackStore } from "$lib/stores/playback.svelte";
  import { separationsStore } from "$lib/stores/separations.svelte";
  import { getSeparationResults } from "$lib/api/analysis";
  import { formatTimestamp } from "$lib/utils/time";
  import type { SeparationTrackState } from "$lib/types/separation";

  interface Props {
    track: SeparationTrackState;
    pixelsPerSecond?: number;
    offsetSeconds?: number;
    regionStartSeconds?: number;
    onremove?: () => void;
    onexportregion?: (taskId: string, mode: string, start: number, end: number) => void;
  }

  let {
    track,
    pixelsPerSecond = 100,
    offsetSeconds = 0,
    regionStartSeconds = 0,
    onremove,
    onexportregion,
  }: Props = $props();

  // Effective offset includes both the track alignment offset and the region start position
  const effectiveOffset = $derived(offsetSeconds + regionStartSeconds);

  let containerElement: HTMLDivElement;
  let waveformArea: HTMLDivElement;
  let wavesurfer: WaveSurfer | null = null;
  let isReady = $state(false);
  let loadError = $state<string | null>(null);
  let isLoading = $state(true);

  // Region selection state for this separation track
  let regionStart = $state<number | null>(null);
  let regionEnd = $state<number | null>(null);
  let isSelectingRegion = $state(false);
  let selectMode = $state(false);

  const hasRegion = $derived(regionStart !== null && regionEnd !== null && Math.abs(regionEnd - regionStart) > 0.01);
  const regionLeft = $derived(hasRegion ? Math.min(regionStart!, regionEnd!) * pixelsPerSecond : 0);
  const regionWidth = $derived(hasRegion ? Math.abs(regionEnd! - regionStart!) * pixelsPerSecond : 0);

  function handleWaveformMouseDown(event: MouseEvent) {
    if (!selectMode || event.button !== 0) return;
    event.stopPropagation();
    const rect = waveformArea.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const time = x / pixelsPerSecond;
    regionStart = time;
    regionEnd = time;
    isSelectingRegion = true;

    function handleMouseMove(e: MouseEvent) {
      const mx = e.clientX - rect.left;
      regionEnd = Math.max(0, mx / pixelsPerSecond);
    }

    function handleMouseUp() {
      isSelectingRegion = false;
      document.removeEventListener("mousemove", handleMouseMove);
      document.removeEventListener("mouseup", handleMouseUp);
    }

    document.addEventListener("mousemove", handleMouseMove);
    document.addEventListener("mouseup", handleMouseUp);
  }

  function clearRegion() {
    regionStart = null;
    regionEnd = null;
  }

  function exportRegion() {
    if (hasRegion && onexportregion) {
      const start = Math.min(regionStart!, regionEnd!);
      const end = Math.max(regionStart!, regionEnd!);
      onexportregion(taskId, track.activeMode, start, end);
    }
  }

  function playRegion() {
    if (hasRegion) {
      const start = Math.min(regionStart!, regionEnd!);
      playbackStore.setLoop(false);
      playbackStore.seek(start);
      playbackStore.play();
    }
  }

  const taskId = $derived(track.result.taskId);
  const activeUrl = $derived(
    track.activeMode === "extracted"
      ? track.result.streamUrls.extracted
      : track.result.streamUrls.residual,
  );
  const effectiveVolume = $derived(track.muted ? 0 : track.volume);

  function loadCurrentUrl() {
    if (!wavesurfer) return;
    isLoading = true;
    loadError = null;
    wavesurfer.load(activeUrl);
  }

  onMount(() => {
    if (!containerElement) return;

    wavesurfer = WaveSurfer.create({
      container: containerElement,
      waveColor: "#14B8A680",
      progressColor: "#14B8A6",
      cursorColor: "#f59e0b",
      cursorWidth: 2,
      height: 64,
      barWidth: 2,
      barGap: 1,
      barRadius: 2,
      normalize: true,
      interact: true,
      fillParent: false,
      hideScrollbar: true,
      minPxPerSec: pixelsPerSecond,
    });

    loadCurrentUrl();

    wavesurfer.on("ready", () => {
      isReady = true;
      isLoading = false;
      loadError = null;
      separationsStore.setReady(taskId, true);
    });

    wavesurfer.on("error", (err) => {
      console.error("SeparationTrack WaveSurfer error:", err);
      isLoading = false;
      loadError = typeof err === "string" ? err : "Audio decode failed";
    });

    // User click on this waveform → toggle play/pause (not covered by RegionSelector overlay)
    wavesurfer.on("click", (relativeX) => {
      if (selectMode) return;
      if (playbackStore.isPlaying) {
        playbackStore.pause();
        return;
      }
      const time = relativeX * wavesurfer!.getDuration();
      playbackStore.seek(time);
      playbackStore.play();
    });

    // Subscribe to playback store to follow primary track
    const unsubscribe = playbackStore.subscribe((state) => {
      if (!wavesurfer || !isReady) return;

      if (state.isPlaying && !wavesurfer.isPlaying()) {
        wavesurfer.play();
      } else if (!state.isPlaying && wavesurfer.isPlaying()) {
        wavesurfer.pause();
      }

      const duration = wavesurfer.getDuration();
      if (duration <= 0) return;
      const currentTime = wavesurfer.getCurrentTime();
      if (Math.abs(currentTime - state.currentTime) > 0.05) {
        wavesurfer.setTime(state.currentTime);
      }
    });

    return () => {
      unsubscribe();
    };
  });

  onDestroy(() => {
    wavesurfer?.destroy();
  });

  // React to volume changes
  $effect(() => {
    if (wavesurfer && isReady) {
      wavesurfer.setVolume(effectiveVolume);
    }
  });

  // React to zoom changes
  $effect(() => {
    if (wavesurfer && isReady) {
      wavesurfer.zoom(pixelsPerSecond);
    }
  });

  function handleModeSwitch(mode: "extracted" | "residual") {
    if (track.activeMode === mode) return;
    if (!wavesurfer || !isReady) {
      separationsStore.setMode(taskId, mode);
      return;
    }

    // Capture current state
    const savedTime = wavesurfer.getCurrentTime();
    const wasPlaying = wavesurfer.isPlaying();
    if (wasPlaying) wavesurfer.pause();

    separationsStore.setMode(taskId, mode);

    // Load new URL
    const newUrl =
      mode === "extracted"
        ? track.result.streamUrls.extracted
        : track.result.streamUrls.residual;

    isLoading = true;
    isReady = false;

    // Use once handler to restore position after load
    wavesurfer.once("ready", () => {
      isReady = true;
      isLoading = false;
      const duration = wavesurfer!.getDuration();
      if (duration > 0 && savedTime > 0) {
        wavesurfer!.seekTo(Math.min(savedTime / duration, 1));
      }
      if (wasPlaying) {
        wavesurfer!.play();
      }
    });

    wavesurfer.load(newUrl);
  }

  async function handleRetry() {
    // Try refreshing presigned URLs
    try {
      const results = await getSeparationResults(track.result.fileId);
      const updated = results.find((r) => r.taskId === taskId);
      if (updated) {
        separationsStore.addResult(updated);
      }
    } catch {
      // ignore
    }
    loadError = null;
    loadCurrentUrl();
  }

  function handleToggleMute() {
    separationsStore.toggleMute(taskId);
  }

  function handleToggleSolo() {
    separationsStore.toggleSolo(taskId);
  }

  function handleVolumeChange(event: Event) {
    const target = event.target as HTMLInputElement;
    separationsStore.setVolume(taskId, parseFloat(target.value));
  }
</script>

<div
  class="timeline-track bg-gray-800/20 rounded-lg overflow-hidden group/track"
>
  <div class="flex items-center h-full">
    <!-- Track Controls -->
    <div
      class="flex-shrink-0 w-48 h-full px-3 py-1 border-r border-gray-700 bg-gray-800 flex flex-col justify-center sticky left-0 z-10 overflow-hidden"
    >
      <div class="flex items-center gap-1.5 mb-1">
        <span
          class="text-xs font-medium text-teal-400 truncate flex-1"
          title={track.result.textPrompt}
        >
          {track.result.textPrompt || "Separation"}
        </span>
        <button
          type="button"
          class="p-0.5 rounded text-gray-600 hover:text-red-400 hover:bg-red-500/10 transition-colors opacity-0 group-hover/track:opacity-100"
          onclick={onremove}
          title="Remove separation track"
        >
          <X class="w-3 h-3" />
        </button>
      </div>

      <!-- Extracted/Residual Toggle -->
      <div class="flex rounded overflow-hidden border border-gray-600 mb-1.5">
        <button
          type="button"
          class="flex-1 text-[10px] px-1.5 py-0.5 transition-colors {track.activeMode ===
          'extracted'
            ? 'bg-teal-600 text-white'
            : 'bg-gray-700 text-gray-400 hover:text-white'}"
          onclick={() => handleModeSwitch("extracted")}
        >
          Extracted
        </button>
        <button
          type="button"
          class="flex-1 text-[10px] px-1.5 py-0.5 transition-colors {track.activeMode ===
          'residual'
            ? 'bg-gray-500 text-white'
            : 'bg-gray-700 text-gray-400 hover:text-white'}"
          onclick={() => handleModeSwitch("residual")}
        >
          Residual
        </button>
      </div>

      <div class="flex items-center gap-1">
        <!-- Mute Button -->
        <button
          type="button"
          class="p-0.5 rounded transition-colors {track.muted
            ? 'bg-red-500/20 text-red-400'
            : 'hover:bg-gray-700 text-gray-400 hover:text-white'}"
          onclick={handleToggleMute}
          title={track.muted ? "Unmute" : "Mute"}
        >
          {#if track.muted}
            <VolumeX class="w-3.5 h-3.5" />
          {:else}
            <Volume2 class="w-3.5 h-3.5" />
          {/if}
        </button>

        <!-- Solo Button -->
        <button
          type="button"
          class="p-0.5 rounded transition-colors {track.solo
            ? 'bg-yellow-500/20 text-yellow-400'
            : 'hover:bg-gray-700 text-gray-400 hover:text-white'}"
          onclick={handleToggleSolo}
          title={track.solo ? "Unsolo" : "Solo"}
        >
          <Headphones class="w-3.5 h-3.5" />
        </button>

        <!-- Volume Slider -->
        <input
          type="range"
          min="0"
          max="1"
          step="0.01"
          value={track.volume}
          oninput={handleVolumeChange}
          class="w-12 h-0.5 bg-gray-700 rounded-full appearance-none cursor-pointer
                 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:w-1.5 [&::-webkit-slider-thumb]:h-1.5
                 [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-teal-400"
          disabled={track.muted}
        />
      </div>
    </div>

    <!-- Waveform -->
    <div
      bind:this={waveformArea}
      class="flex-1 h-full relative {selectMode ? 'cursor-crosshair' : 'cursor-pointer'}"
      style="height: 64px; padding-left: {effectiveOffset * pixelsPerSecond}px"
      onmousedown={handleWaveformMouseDown}
      role="application"
      aria-label="Separation track waveform"
    >
      {#if loadError}
        <div
          class="absolute inset-0 flex items-center justify-center z-10 bg-gray-800/80"
        >
          <div class="text-center">
            <p class="text-red-400 text-xs mb-1">{loadError}</p>
            <button
              type="button"
              class="px-2 py-0.5 text-[10px] bg-gray-700 hover:bg-gray-600 text-gray-300 rounded transition-colors"
              onclick={handleRetry}
            >
              Retry
            </button>
          </div>
        </div>
      {:else if isLoading && !isReady}
        <div class="absolute inset-0 flex items-center justify-center z-10">
          <div class="flex items-center gap-2 text-gray-400">
            <svg class="w-3 h-3 animate-spin" viewBox="0 0 24 24" fill="none">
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
            <span class="text-xs">Loading...</span>
          </div>
        </div>
      {/if}

      <div bind:this={containerElement} class="w-full h-full relative z-0"></div>

      <!-- Region selection overlay -->
      {#if hasRegion}
        <div
          class="absolute top-0 bottom-0 z-10 bg-teal-500/20 border-x-2 border-teal-400 pointer-events-none"
          style="left: {regionLeft}px; width: {regionWidth}px"
        >
          <!-- svelte-ignore a11y_no_static_element_interactions -->
          <div
            class="absolute top-0.5 left-1/2 -translate-x-1/2 z-20 px-1.5 py-0.5 bg-gray-900/90 rounded text-[10px] text-white whitespace-nowrap pointer-events-auto flex items-center gap-1.5 cursor-default"
            onmousedown={(e) => e.stopPropagation()}
            onclick={(e) => e.stopPropagation()}
          >
            <span>{formatTimestamp(Math.min(regionStart!, regionEnd!))} - {formatTimestamp(Math.max(regionStart!, regionEnd!))}</span>
            <button
              type="button"
              class="text-teal-400 hover:text-white transition-colors"
              onclick={playRegion}
              title="Play region"
            >
              <Play class="w-3 h-3" />
            </button>
            {#if onexportregion}
              <button
                type="button"
                class="text-teal-400 hover:text-white transition-colors"
                onclick={exportRegion}
                title="Export region"
              >
                <Download class="w-3 h-3" />
              </button>
            {/if}
            <button
              type="button"
              class="text-gray-500 hover:text-white transition-colors"
              onclick={clearRegion}
              title="Clear selection"
            >
              <X class="w-3 h-3" />
            </button>
          </div>
        </div>
      {/if}
    </div>
  </div>

  <!-- Select mode toggle bar -->
  <div class="flex items-center gap-2 px-3 py-1 bg-gray-800/50 border-t border-gray-700/30">
    <button
      type="button"
      class="flex items-center gap-1 px-2 py-0.5 rounded text-[10px] transition-colors
             {selectMode ? 'bg-teal-600/30 text-teal-400' : 'bg-gray-700/50 text-gray-500 hover:text-white'}"
      onclick={() => (selectMode = !selectMode)}
      title={selectMode ? "Switch to seek mode" : "Switch to region select mode"}
    >
      <BoxSelect class="w-3 h-3" />
      {selectMode ? "Selecting" : "Select Region"}
    </button>
    {#if hasRegion}
      <span class="text-[10px] text-gray-500">
        {formatTimestamp(Math.abs(regionEnd! - regionStart!))} selected
      </span>
    {/if}
  </div>
</div>
