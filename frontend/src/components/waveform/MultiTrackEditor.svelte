<script lang="ts">
  import {
    Play,
    Pause,
    SkipBack,
    SkipForward,
    ZoomIn,
    ZoomOut,
    Scissors,
    ChevronsDown,
    ChevronsUp,
    MousePointer2,
    BoxSelect,
    Maximize2,
  } from "lucide-svelte";
  import WaveformTrack from "./WaveformTrack.svelte";
  import TimeRuler from "./TimeRuler.svelte";
  import RegionSelector from "./RegionSelector.svelte";
  import SyncDialog from "./SyncDialog.svelte";
  import AlignmentControls from "./AlignmentControls.svelte";
  import { playbackStore } from "$lib/stores/playback.svelte";
  import { selectionStore } from "$lib/stores/selection.svelte";
  import { timelineStore } from "$lib/stores/timeline.svelte";
  import { formatDuration } from "$lib/utils/time";
  import { clampZoom } from "$lib/utils/waveform";
  import type {
    Collection,
    TrackAlignment,
    SpeakerData,
    AudioEvent,
    VadSegmentData,
    EmotionSegmentData,
  } from "$lib/types/collection";
  import { SPEAKER_COLORS } from "$lib/types/speaker";

  interface Props {
    collection: Collection;
    pixelsPerSecond?: number;
    speakers?: SpeakerData[];
    events?: AudioEvent[];
    vadSegments?: VadSegmentData[];
    emotionSegments?: EmotionSegmentData[];
    onalignmentchange?: (
      fileId: string,
      alignment: Partial<TrackAlignment>,
    ) => void;
    onzoomchange?: (pps: number) => void;
    onscroll?: (scrollLeft: number) => void;
    onsynccomplete?: () => void;
    onactionmenu?: (action: string, fileId: string) => void;
    children?: import("svelte").Snippet;
  }

  let {
    collection,
    pixelsPerSecond: pixelsPerSecondProp = 100,
    speakers = [],
    events = [],
    vadSegments = [],
    emotionSegments = [],
    onalignmentchange,
    onzoomchange,
    onscroll,
    onsynccomplete,
    onactionmenu,
    children,
  }: Props = $props();

  let pixelsPerSecond = $state(100);
  let syncDialogOpen = $state(false);
  let trackScrollLeft = $state(0);
  let selectedExportTracks = $state<Set<string>>(new Set());
  let regionSelectMode = $state(false);

  // Sync from parent prop
  $effect(() => {
    pixelsPerSecond = pixelsPerSecondProp;
  });
  let scrollContainer: HTMLDivElement;
  let hasAutoFit = false;

  // Auto-zoom to fit the full file when first loaded
  $effect(() => {
    if (scrollContainer && maxDuration > 0 && !hasAutoFit) {
      hasAutoFit = true;
      // Run after layout so clientWidth is available
      requestAnimationFrame(() => zoomToFit());
    }
  });

  // Re-fit when container is resized (e.g. side panel collapse/expand)
  let lastContainerWidth = 0;
  $effect(() => {
    if (!scrollContainer) return;
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width ?? 0;
      if (lastContainerWidth > 0 && Math.abs(width - lastContainerWidth) > 1) {
        zoomToFit();
      }
      lastContainerWidth = width;
    });
    observer.observe(scrollContainer);
    return () => observer.disconnect();
  });

  const maxDuration = $derived(
    Math.max(
      ...collection.files.map((f) => {
        const alignment = collection.alignments.find(
          (a) => a.fileId === f.id,
        );
        return f.duration + (alignment?.offset || 0);
      }),
      0,
    ),
  );

  const isPlaying = $derived(playbackStore.isPlaying);
  const currentTime = $derived(playbackStore.currentTime);

  // Compute per-file analysis data
  function getFileSpeakers(fileId: string): SpeakerData[] {
    const allSpeakers = speakers.length > 0 ? speakers : collection.speakers;
    return allSpeakers.filter((s) =>
      s.segments.some((seg) => seg.fileId === fileId),
    );
  }

  function getFileEvents(fileId: string): AudioEvent[] {
    const allEvents = events.length > 0 ? events : collection.events;
    return allEvents.filter((e) => e.fileId === fileId);
  }

  function getFileVad(fileId: string): VadSegmentData[] {
    const allVad =
      vadSegments.length > 0 ? vadSegments : collection.vadSegments ?? [];
    return allVad.filter((v) => v.fileId === fileId);
  }

  function getFileEmotions(fileId: string): EmotionSegmentData[] {
    const allEmotions =
      emotionSegments.length > 0
        ? emotionSegments
        : collection.emotionSegments ?? [];
    return allEmotions.filter((e) => e.fileId === fileId);
  }

  // Compute track height for RegionSelector overlay
  const totalTrackHeight = $derived(collection.files.length * 80);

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
    onzoomchange?.(pixelsPerSecond);
  }

  function zoomOut() {
    pixelsPerSecond = clampZoom(pixelsPerSecond / 1.5);
    onzoomchange?.(pixelsPerSecond);
  }

  function zoomToFit() {
    if (!scrollContainer || maxDuration <= 0) return;
    // Available width = container width minus 192px track labels, minus small padding
    const availableWidth = scrollContainer.clientWidth - 192 - 16;
    if (availableWidth > 0) {
      pixelsPerSecond = clampZoom(availableWidth / maxDuration);
      onzoomchange?.(pixelsPerSecond);
    }
  }

  function clearSelection() {
    selectionStore.clear();
  }

  function playSelection() {
    if (selectionStore.hasSelection && selectionStore.start !== null && selectionStore.end !== null) {
      const start = Math.min(selectionStore.start, selectionStore.end);
      const end = Math.max(selectionStore.start, selectionStore.end);
      playbackStore.setLoopRegion(start, end);
      playbackStore.seek(start);
      playbackStore.play();
    }
  }

  function toggleRegionSelectMode() {
    regionSelectMode = !regionSelectMode;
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

  const allExpanded = $derived(
    !timelineStore.isGroupCollapsed('_timeline_speech') &&
    !timelineStore.isGroupCollapsed('_timeline_events'),
  );

  function toggleExpandAll() {
    if (allExpanded) {
      timelineStore.collapseAll(
        ["vad", "speakers", "events", "emotion"],
        ["_timeline_speech", "_timeline_events"],
      );
    } else {
      timelineStore.expandAll();
    }
  }

  function toggleExportTrack(fileId: string) {
    const next = new Set(selectedExportTracks);
    if (next.has(fileId)) {
      next.delete(fileId);
    } else {
      next.add(fileId);
    }
    selectedExportTracks = next;
    selectionStore.setTrackIds(Array.from(next));
  }

  function handleSyncComplete() {
    onsynccomplete?.();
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
  class="flex flex-col h-full bg-gray-900 border-b border-gray-800 overflow-hidden"
>
  <!-- Toolbar -->
  <div
    class="flex items-center justify-between px-4 py-2 border-b border-gray-800 bg-gray-800/50"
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
      <!-- Cursor / Region Select Mode Toggle -->
      <div class="flex items-center bg-gray-800 rounded-lg border border-gray-700">
        <button
          type="button"
          class="flex items-center gap-1 px-2.5 py-1.5 rounded-l-lg text-xs transition-colors
                 {!regionSelectMode ? 'bg-primary-600/30 text-primary-400' : 'text-gray-400 hover:text-white'}"
          onclick={() => (regionSelectMode = false)}
          title="Seek mode — click to seek &amp; play"
        >
          <MousePointer2 class="w-3.5 h-3.5" />
          Seek
        </button>
        <button
          type="button"
          class="flex items-center gap-1 px-2.5 py-1.5 rounded-r-lg text-xs transition-colors
                 {regionSelectMode ? 'bg-primary-600/30 text-primary-400' : 'text-gray-400 hover:text-white'}"
          onclick={() => (regionSelectMode = true)}
          title="Select mode — drag to select region"
        >
          <BoxSelect class="w-3.5 h-3.5" />
          Select
        </button>
      </div>

      {#if selectionStore.hasSelection}
        <div class="flex items-center gap-1">
          <button
            type="button"
            class="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-primary-600/20 text-primary-400 hover:bg-primary-600/30 transition-colors"
            onclick={playSelection}
            title="Play selected region"
          >
            <Play class="w-3.5 h-3.5" />
            <span class="text-sm">{formatDuration(selectionStore.duration)}</span>
          </button>
          <button
            type="button"
            class="p-1.5 rounded-lg text-gray-500 hover:text-white hover:bg-gray-700 transition-colors"
            onclick={clearSelection}
            title="Clear selection"
          >
            <Scissors class="w-3.5 h-3.5" />
          </button>
        </div>
      {/if}

      <!-- Expand/Collapse Toggle -->
      <button
        type="button"
        class="flex items-center gap-1 px-2 py-1.5 rounded-lg text-xs
               bg-gray-700/50 hover:bg-gray-600 text-gray-400 hover:text-white transition-colors"
        onclick={toggleExpandAll}
        title={allExpanded ? "Collapse all" : "Expand all"}
      >
        {#if allExpanded}
          <ChevronsUp class="w-3.5 h-3.5" />
          Collapse
        {:else}
          <ChevronsDown class="w-3.5 h-3.5" />
          Expand
        {/if}
      </button>


      {#if collection.files.length > 1}
        <button
          type="button"
          class="flex items-center gap-1 px-3 py-1.5 rounded-lg text-sm
                 bg-gray-700 hover:bg-gray-600 text-gray-300 hover:text-white transition-colors"
          onclick={() => (syncDialogOpen = true)}
          title="Sync tracks"
        >
          Sync Tracks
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

        <button
          type="button"
          class="p-1.5 rounded-lg hover:bg-gray-700 text-gray-400 hover:text-white transition-colors"
          onclick={zoomToFit}
          title="Zoom to fit"
        >
          <Maximize2 class="w-4 h-4" />
        </button>
      </div>
    </div>
  </div>

  <!-- Time Ruler (scroll-synced with tracks) -->
  <TimeRuler
    duration={maxDuration}
    {pixelsPerSecond}
    scrollLeft={trackScrollLeft}
  />

  <!-- Tracks Container -->
  <div
    bind:this={scrollContainer}
    class="flex-1 overflow-auto"
    onscroll={() => {
      trackScrollLeft = scrollContainer?.scrollLeft ?? 0;
      onscroll?.(trackScrollLeft);
    }}
  >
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
          height={totalTrackHeight}
          {regionSelectMode}
        />
      </div>

      <!-- Tracks -->
      <div class="divide-y divide-gray-800/50">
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
            isPrimaryTrack={index === 0}
            selectedForExport={selectedExportTracks.has(file.id)}
            onexportselect={() => toggleExportTrack(file.id)}
            onactionmenu={onactionmenu}
            onalignmentchange={(changes: Partial<TrackAlignment>) =>
              handleAlignmentChange(file.id, changes)}
          />
        {/each}
      </div>

      <!-- Analysis rows rendered here share the same scroll container for perfect alignment -->
      {#if children}
        {@render children()}
      {/if}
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
      {#if selectedExportTracks.size > 0}
        <span class="text-primary-400"
          >{selectedExportTracks.size} selected for export</span
        >
      {/if}
    </div>
    <div>
      <span>Space: play/pause | Arrows: seek | {regionSelectMode ? 'Drag to select region' : 'Click to seek & play'}</span>
    </div>
  </div>
</div>

<SyncDialog
  bind:open={syncDialogOpen}
  collectionId={collection.id ?? ""}
  oncomplete={handleSyncComplete}
/>
