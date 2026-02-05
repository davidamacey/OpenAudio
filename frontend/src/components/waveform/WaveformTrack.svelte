<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import WaveSurfer from "wavesurfer.js";
  import { Volume2, VolumeX, Headphones } from "lucide-svelte";
  import { playbackStore } from "$lib/stores/playback";
  import { selectionStore } from "$lib/stores/selection";
  import type { AudioFile, TrackAlignment } from "$lib/types/collection";

  interface Props {
    file: AudioFile;
    alignment: TrackAlignment;
    color?: string;
    height?: number;
    pixelsPerSecond?: number;
    onalignmentchange?: (alignment: Partial<TrackAlignment>) => void;
  }

  let {
    file,
    alignment,
    color = "#3b82f6",
    height = 80,
    pixelsPerSecond = 100,
    onalignmentchange,
  }: Props = $props();

  let containerElement: HTMLDivElement;
  let wavesurfer: WaveSurfer | null = null;
  let isReady = $state(false);
  let localVolume = $state(alignment.gain);

  const isMuted = $derived(alignment.muted);
  const isSolo = $derived(alignment.solo);
  const effectiveVolume = $derived(isMuted ? 0 : localVolume);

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
      hideScrollbar: true,
      minPxPerSec: pixelsPerSecond,
    });

    wavesurfer.load(file.url);

    wavesurfer.on("ready", () => {
      isReady = true;
      playbackStore.setDuration(wavesurfer!.getDuration());
    });

    wavesurfer.on("audioprocess", (time) => {
      playbackStore.setCurrentTime(time);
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
      if (Math.abs(currentTime - state.currentTime) > 0.1) {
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
</script>

<div class="timeline-track bg-gray-800/30 rounded-lg overflow-hidden">
  <div class="flex items-center h-full">
    <!-- Track Controls -->
    <div
      class="flex-shrink-0 w-48 h-full px-3 py-2 border-r border-gray-700 bg-gray-800/50 flex flex-col justify-center"
    >
      <p
        class="text-sm font-medium text-white truncate mb-2"
        title={file.originalFilename}
      >
        {file.originalFilename}
      </p>

      <div class="flex items-center gap-2">
        <!-- Mute Button -->
        <button
          type="button"
          class="p-1.5 rounded transition-colors {isMuted
            ? 'bg-red-500/20 text-red-400'
            : 'hover:bg-gray-700 text-gray-400 hover:text-white'}"
          onclick={toggleMute}
          title={isMuted ? "Unmute" : "Mute"}
        >
          {#if isMuted}
            <VolumeX class="w-4 h-4" />
          {:else}
            <Volume2 class="w-4 h-4" />
          {/if}
        </button>

        <!-- Solo Button -->
        <button
          type="button"
          class="p-1.5 rounded transition-colors {isSolo
            ? 'bg-yellow-500/20 text-yellow-400'
            : 'hover:bg-gray-700 text-gray-400 hover:text-white'}"
          onclick={toggleSolo}
          title={isSolo ? "Unsolo" : "Solo"}
        >
          <Headphones class="w-4 h-4" />
        </button>

        <!-- Volume Slider -->
        <input
          type="range"
          min="0"
          max="1"
          step="0.01"
          value={localVolume}
          oninput={handleVolumeChange}
          class="flex-1 h-1 bg-gray-700 rounded-full appearance-none cursor-pointer
					       [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:w-3 [&::-webkit-slider-thumb]:h-3
					       [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:bg-white"
          disabled={isMuted}
        />
      </div>
    </div>

    <!-- Waveform -->
    <div class="flex-1 h-full relative" style="height: {height}px">
      {#if !isReady}
        <div class="absolute inset-0 flex items-center justify-center">
          <div class="animate-pulse text-gray-500 text-sm">
            Loading waveform...
          </div>
        </div>
      {/if}

      <div bind:this={containerElement} class="w-full h-full"></div>
    </div>
  </div>
</div>
