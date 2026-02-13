<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import WaveSurfer from "wavesurfer.js";
  import RegionsPlugin from "wavesurfer.js/dist/plugins/regions";
  import {
    Volume2,
    VolumeX,
    Headphones,
    ChevronDown,
    ChevronRight,
    MoreHorizontal,
    Wand2,
    Sparkles,
    Scissors as SplitIcon,
    Download,
  } from "lucide-svelte";
  import TrackAnalysisPanel from "./TrackAnalysisPanel.svelte";
  import { playbackStore } from "$lib/stores/playback.svelte";
  import { selectionStore } from "$lib/stores/selection.svelte";
  import type {
    AudioFile,
    TrackAlignment,
    SpeakerData,
    AudioEvent,
    VadSegmentData,
    EmotionSegmentData,
  } from "$lib/types/collection";
  import { getFileStreamUrl } from "$lib/api/files";

  interface Props {
    file: AudioFile;
    alignment: TrackAlignment;
    color?: string;
    height?: number;
    pixelsPerSecond?: number;
    isPrimaryTrack?: boolean;
    expanded?: boolean;
    selectedForExport?: boolean;
    onalignmentchange?: (alignment: Partial<TrackAlignment>) => void;
    onexpandtoggle?: () => void;
    onexportselect?: () => void;
    onactionmenu?: (action: string, fileId: string) => void;
    fileSpeakers?: SpeakerData[];
    fileEvents?: AudioEvent[];
    fileVad?: VadSegmentData[];
    fileEmotions?: EmotionSegmentData[];
    speakerSegments?: Array<{
      id: string;
      start: number;
      end: number;
      speakerLabel: string;
      color: string;
    }>;
    vadSegments?: Array<{
      id: string;
      start: number;
      end: number;
      isSpeech: boolean;
    }>;
    emotionSegments?: Array<{
      id: string;
      start: number;
      end: number;
      emotion: string;
      confidence: number;
    }>;
    soundEvents?: Array<{
      id: string;
      start: number;
      end: number;
      label: string;
      confidence: number;
    }>;
  }

  let {
    file,
    alignment,
    color = "#3b82f6",
    height = 80,
    pixelsPerSecond = 100,
    isPrimaryTrack = false,
    expanded = false,
    selectedForExport = false,
    onalignmentchange,
    onexpandtoggle,
    onexportselect,
    onactionmenu,
    fileSpeakers,
    fileEvents,
    fileVad,
    fileEmotions,
    speakerSegments,
    vadSegments,
    emotionSegments,
    soundEvents,
  }: Props = $props();

  let containerElement: HTMLDivElement;
  let wavesurfer: WaveSurfer | null = null;
  let isReady = $state(false);
  let loadError = $state<string | null>(null);
  let isLoading = $state(true);
  let retryCount = $state(0);
  let regions: RegionsPlugin | null = $state(null);
  let localVolume = $state(1);
  let actionMenuOpen = $state(false);

  $effect(() => {
    localVolume = alignment.gain;
  });

  const isMuted = $derived(alignment.muted);
  const isSolo = $derived(alignment.solo);
  const effectiveVolume = $derived(isMuted ? 0 : localVolume);
  const MAX_RETRIES = 3;

  const hasSpeakerData = $derived(
    (speakerSegments && speakerSegments.length > 0) ||
      (fileSpeakers && fileSpeakers.length > 0),
  );

  const hasAnalysisData = $derived(
    (fileSpeakers && fileSpeakers.length > 0) ||
      (fileEvents && fileEvents.length > 0) ||
      (fileVad && fileVad.length > 0) ||
      (fileEmotions && fileEmotions.length > 0),
  );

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
      interact: true,
      fillParent: false,
      hideScrollbar: true,
      minPxPerSec: pixelsPerSecond,
    });

    regions = wavesurfer.registerPlugin(RegionsPlugin.create());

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

    wavesurfer.on("seeking", (time) => {
      playbackStore.seek(time);
    });

    wavesurfer.on("click", (relativeX) => {
      const time = relativeX * wavesurfer!.getDuration();
      playbackStore.seek(time);
    });

    const unsubscribe = playbackStore.subscribe((state) => {
      if (!wavesurfer || !isReady) return;

      if (state.isPlaying && !wavesurfer.isPlaying()) {
        wavesurfer.play();
      } else if (!state.isPlaying && wavesurfer.isPlaying()) {
        wavesurfer.pause();
      }

      const currentTime = wavesurfer.getCurrentTime();
      if (Math.abs(currentTime - state.currentTime) > 0.05) {
        wavesurfer.seekTo(state.currentTime / wavesurfer.getDuration());
      }
    });

    return () => {
      unsubscribe();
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

  // Render speaker regions on waveform with increased opacity
  $effect(() => {
    if (regions && isReady && speakerSegments) {
      // Clear existing speaker regions
      for (const r of regions.getRegions()) {
        if (r.id?.startsWith("speaker-")) r.remove();
      }
      for (const seg of speakerSegments) {
        regions.addRegion({
          id: `speaker-${seg.id}`,
          start: seg.start,
          end: seg.end,
          color: (seg.color || "#3b82f6") + "55",
          content: seg.speakerLabel,
          drag: false,
          resize: false,
        });
      }
    }
  });

  // Render VAD as background tint
  $effect(() => {
    if (regions && isReady && vadSegments) {
      for (const r of regions.getRegions()) {
        if (r.id?.startsWith("vad-")) r.remove();
      }
      for (const seg of vadSegments) {
        regions.addRegion({
          id: `vad-${seg.id}`,
          start: seg.start,
          end: seg.end,
          color: seg.isSpeech
            ? "rgba(34, 197, 94, 0.08)"
            : "rgba(107, 114, 128, 0.08)",
          drag: false,
          resize: false,
        });
      }
    }
  });

  // Render event markers
  $effect(() => {
    if (regions && isReady && soundEvents) {
      for (const r of regions.getRegions()) {
        if (r.id?.startsWith("event-")) r.remove();
      }
      for (const evt of soundEvents) {
        regions.addRegion({
          id: `event-${evt.id}`,
          start: evt.start,
          end: evt.end,
          color: "rgba(249, 115, 22, 0.20)",
          content: evt.label,
          drag: false,
          resize: false,
        });
      }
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
  class="timeline-track bg-gray-800/30 rounded-lg overflow-hidden border-l-[3px] transition-all duration-150 {playbackStore.isPlaying ? 'ring-1 ring-primary-500/20' : ''}"
  style="border-left-color: {color}"
>
  <div class="flex items-center">
    <!-- Track Controls -->
    <div
      class="flex-shrink-0 w-48 px-3 py-1 border-r border-gray-700 bg-gray-800/80 flex flex-col justify-center sticky left-0 z-10 overflow-hidden"
      style="height: {height}px"
    >
      <div class="flex items-center gap-1 mb-1">
        <!-- Expand Chevron -->
        {#if hasAnalysisData}
          <button
            type="button"
            class="p-0.5 rounded hover:bg-gray-700 text-gray-500 hover:text-white transition-colors flex-shrink-0"
            onclick={onexpandtoggle}
            title={expanded ? "Collapse analysis" : "Expand analysis"}
          >
            {#if expanded}
              <ChevronDown class="w-3 h-3" />
            {:else}
              <ChevronRight class="w-3 h-3" />
            {/if}
          </button>
        {/if}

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
        <div class="relative ml-auto">
          <button
            type="button"
            class="p-0.5 rounded hover:bg-gray-700 text-gray-500 hover:text-white transition-colors"
            onclick={(e) => {
              e.stopPropagation();
              actionMenuOpen = !actionMenuOpen;
            }}
            title="Track actions"
          >
            <MoreHorizontal class="w-3.5 h-3.5" />
          </button>

          {#if actionMenuOpen}
            <div
              class="absolute right-0 top-full mt-1 w-44 py-1 bg-gray-800 border border-gray-700 rounded-lg shadow-xl z-30"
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
        </div>
      </div>
    </div>

    <!-- Waveform Area -->
    <div class="flex-1 relative">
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

      <!-- Speaker Color Strip (6px solid bar below waveform) -->
      {#if hasSpeakerData && speakerSegments && speakerSegments.length > 0}
        <div
          class="relative bg-gray-800"
          style="height: 6px; padding-left: {Math.max(0, (alignment.offset || 0) * pixelsPerSecond)}px"
        >
          {#each speakerSegments as seg (seg.id)}
            <div
              class="absolute top-0 bottom-0"
              style="left: {seg.start * pixelsPerSecond}px; width: {Math.max((seg.end - seg.start) * pixelsPerSecond, 1)}px; background-color: {seg.color || '#3b82f6'}"
            ></div>
          {/each}
        </div>
      {/if}
    </div>
  </div>

  <!-- Expanded Analysis Panel -->
  {#if expanded && hasAnalysisData}
    <div
      class="transition-all duration-150 ease-out"
      style="max-height: {expanded ? '100px' : '0px'}; opacity: {expanded ? 1 : 0}"
    >
      <TrackAnalysisPanel
        fileSpeakers={fileSpeakers ?? []}
        fileEvents={fileEvents ?? []}
        fileVad={fileVad ?? []}
        fileEmotions={fileEmotions ?? []}
        {pixelsPerSecond}
        duration={file.duration}
        alignmentOffset={alignment.offset || 0}
      />
    </div>
  {/if}
</div>

<!-- Close action menu on outside click -->
<svelte:window
  onclick={() => {
    actionMenuOpen = false;
  }}
/>
