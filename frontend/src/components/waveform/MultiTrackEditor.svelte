<script lang="ts">
  import {
    Play,
    Pause,
    SkipBack,
    SkipForward,
    ZoomIn,
    ZoomOut,
    Scissors,
  } from "lucide-svelte";
  import WaveformTrack from "./WaveformTrack.svelte";
  import TimeRuler from "./TimeRuler.svelte";
  import RegionSelector from "./RegionSelector.svelte";
  import { playbackStore } from "$lib/stores/playback";
  import { selectionStore } from "$lib/stores/selection";
  import { formatDuration } from "$lib/utils/time";
  import { clampZoom } from "$lib/utils/waveform";
  import type { Collection, TrackAlignment } from "$lib/types/collection";
  import { SPEAKER_COLORS } from "$lib/types/speaker";

  interface Props {
    collection: Collection;
    onalignmentchange?: (
      fileId: string,
      alignment: Partial<TrackAlignment>,
    ) => void;
  }

  let { collection, onalignmentchange }: Props = $props();

  let pixelsPerSecond = $state(100);
  let scrollContainer: HTMLDivElement;

  const maxDuration = $derived(
    Math.max(
      ...collection.files.map((f) => {
        const alignment = collection.alignments.find((a) => a.fileId === f.id);
        return f.duration + (alignment?.offset || 0);
      }),
      0,
    ),
  );

  const isPlaying = $derived(playbackStore.isPlaying);
  const currentTime = $derived(playbackStore.currentTime);

  function togglePlayback() {
    playbackStore.togglePlay();
  }

  function skipBackward() {
    playbackStore.seekRelative(-5);
  }

  function skipForward() {
    playbackStore.seekRelative(5);
  }

  function zoomIn() {
    pixelsPerSecond = clampZoom(pixelsPerSecond * 1.5);
  }

  function zoomOut() {
    pixelsPerSecond = clampZoom(pixelsPerSecond / 1.5);
  }

  function clearSelection() {
    selectionStore.clear();
  }

  function getTrackColor(index: number): string {
    return SPEAKER_COLORS[index % SPEAKER_COLORS.length];
  }

  function handleAlignmentChange(
    fileId: string,
    changes: Partial<TrackAlignment>,
  ) {
    onalignmentchange?.(fileId, changes);
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (event.target instanceof HTMLInputElement) return;

    switch (event.code) {
      case "Space":
        event.preventDefault();
        togglePlayback();
        break;
      case "ArrowLeft":
        event.preventDefault();
        playbackStore.seekRelative(event.shiftKey ? -1 : -0.1);
        break;
      case "ArrowRight":
        event.preventDefault();
        playbackStore.seekRelative(event.shiftKey ? 1 : 0.1);
        break;
      case "Home":
        event.preventDefault();
        playbackStore.seek(0);
        break;
      case "End":
        event.preventDefault();
        playbackStore.seek(maxDuration);
        break;
      case "Escape":
        event.preventDefault();
        clearSelection();
        break;
    }
  }
</script>

<svelte:window onkeydown={handleKeyDown} />

<div
  class="flex flex-col h-full bg-gray-900 rounded-xl border border-gray-800 overflow-hidden"
>
  <!-- Toolbar -->
  <div
    class="flex items-center justify-between px-4 py-3 border-b border-gray-800 bg-gray-800/50"
  >
    <!-- Playback Controls -->
    <div class="flex items-center gap-2">
      <button
        type="button"
        class="p-2 rounded-lg hover:bg-gray-700 text-gray-400 hover:text-white transition-colors"
        onclick={skipBackward}
        title="Skip backward 5s"
      >
        <SkipBack class="w-5 h-5" />
      </button>

      <button
        type="button"
        class="p-3 rounded-full bg-primary-600 hover:bg-primary-700 text-white transition-colors"
        onclick={togglePlayback}
        title={isPlaying ? "Pause" : "Play"}
      >
        {#if isPlaying}
          <Pause class="w-5 h-5" />
        {:else}
          <Play class="w-5 h-5 ml-0.5" />
        {/if}
      </button>

      <button
        type="button"
        class="p-2 rounded-lg hover:bg-gray-700 text-gray-400 hover:text-white transition-colors"
        onclick={skipForward}
        title="Skip forward 5s"
      >
        <SkipForward class="w-5 h-5" />
      </button>

      <!-- Time Display -->
      <div
        class="ml-4 px-3 py-1 bg-gray-800 rounded text-sm font-mono text-white"
      >
        {formatDuration(currentTime)} / {formatDuration(maxDuration)}
      </div>
    </div>

    <!-- View Controls -->
    <div class="flex items-center gap-2">
      {#if selectionStore.hasSelection}
        <button
          type="button"
          class="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-primary-600/20 text-primary-400 hover:bg-primary-600/30 transition-colors"
          onclick={clearSelection}
          title="Clear selection"
        >
          <Scissors class="w-4 h-4" />
          <span class="text-sm"
            >Selection: {formatDuration(selectionStore.duration)}</span
          >
        </button>
      {/if}

      <div class="flex items-center gap-1 border-l border-gray-700 pl-3 ml-2">
        <button
          type="button"
          class="p-2 rounded-lg hover:bg-gray-700 text-gray-400 hover:text-white transition-colors"
          onclick={zoomOut}
          title="Zoom out"
        >
          <ZoomOut class="w-5 h-5" />
        </button>

        <span class="text-xs text-gray-500 w-12 text-center">
          {Math.round(pixelsPerSecond)}px/s
        </span>

        <button
          type="button"
          class="p-2 rounded-lg hover:bg-gray-700 text-gray-400 hover:text-white transition-colors"
          onclick={zoomIn}
          title="Zoom in"
        >
          <ZoomIn class="w-5 h-5" />
        </button>
      </div>
    </div>
  </div>

  <!-- Time Ruler -->
  <TimeRuler duration={maxDuration} {pixelsPerSecond} />

  <!-- Tracks Container -->
  <div bind:this={scrollContainer} class="flex-1 overflow-auto">
    <div
      class="relative"
      style="min-width: {maxDuration * pixelsPerSecond + 200}px"
    >
      <!-- Region Selector Overlay -->
      <div
        class="absolute left-48 right-0 top-0 bottom-0 pointer-events-none z-10"
      >
        <RegionSelector
          duration={maxDuration}
          {pixelsPerSecond}
          height={collection.files.length * 96}
        />
      </div>

      <!-- Tracks -->
      <div class="space-y-1 p-2">
        {#each collection.files as file, index (file.id)}
          {@const alignment = collection.alignments.find(
            (a) => a.fileId === file.id,
          ) || {
            fileId: file.id,
            offset: 0,
            gain: 1,
            muted: false,
            solo: false,
          }}

          <WaveformTrack
            {file}
            {alignment}
            color={getTrackColor(index)}
            {pixelsPerSecond}
            onalignmentchange={(changes) =>
              handleAlignmentChange(file.id, changes)}
          />
        {/each}
      </div>
    </div>
  </div>

  <!-- Status Bar -->
  <div
    class="flex items-center justify-between px-4 py-2 border-t border-gray-800 bg-gray-800/50 text-xs text-gray-400"
  >
    <div class="flex items-center gap-4">
      <span
        >{collection.files.length} track{collection.files.length === 1
          ? ""
          : "s"}</span
      >
      <span>Duration: {formatDuration(maxDuration)}</span>
    </div>
    <div>
      <span>Press Space to play/pause | Arrow keys to seek</span>
    </div>
  </div>
</div>
