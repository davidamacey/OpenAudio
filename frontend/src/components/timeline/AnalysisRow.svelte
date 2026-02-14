<script lang="ts">
  import type { TimelineSegment } from "$lib/types/analysis";
  import { playbackStore } from "$lib/stores/playback.svelte";

  interface Props {
    segments: TimelineSegment[];
    pixelsPerSecond: number;
    duration: number;
    height?: number;
    showLabels?: boolean;
  }

  let { segments, pixelsPerSecond, duration, height = 28, showLabels = false }: Props = $props();

  const totalWidth = $derived(duration * pixelsPerSecond);
  const currentTime = $derived(playbackStore.currentTime);

  let hoveredSegment = $state<TimelineSegment | null>(null);
  let tooltipX = $state(0);
  let tooltipY = $state(0);

  function handleMouseEnter(seg: TimelineSegment, event: MouseEvent) {
    hoveredSegment = seg;
    tooltipX = event.clientX;
    tooltipY = event.clientY;
  }

  function handleMouseLeave() {
    hoveredSegment = null;
  }

  function handleSegmentClick(seg: TimelineSegment) {
    playbackStore.seek(seg.start);
  }

  function handleBackgroundClick(event: MouseEvent) {
    const target = event.currentTarget as HTMLElement;
    const rect = target.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const time = x / pixelsPerSecond;
    playbackStore.seek(Math.max(0, Math.min(time, duration)));
  }
</script>

<!-- svelte-ignore a11y_click_events_have_key_events -->
<!-- svelte-ignore a11y_no_static_element_interactions -->
<div
  class="relative bg-gray-900/50 cursor-pointer"
  style="width: {totalWidth}px; height: {height}px"
  onclick={handleBackgroundClick}
>
  <!-- Segments -->
  {#each segments as seg (seg.id)}
    {@const left = seg.start * pixelsPerSecond}
    {@const width = Math.max((seg.end - seg.start) * pixelsPerSecond, 2)}
    <button
      type="button"
      class="absolute top-1 bottom-1 rounded-sm hover:opacity-100 transition-opacity cursor-pointer overflow-hidden flex items-center"
      style="left: {left}px; width: {width}px; background-color: {seg.color}; opacity: 0.65"
      title="{seg.label} ({seg.start.toFixed(1)}s - {seg.end.toFixed(1)}s)"
      onmouseenter={(e) => handleMouseEnter(seg, e)}
      onmouseleave={handleMouseLeave}
      onclick={() => handleSegmentClick(seg)}
    >
      {#if showLabels && width > 24}
        <span class="text-[8px] text-white/95 pl-1.5 pr-0.5 truncate leading-none">{seg.label}</span>
      {/if}
    </button>
  {/each}

  <!-- Playhead -->
  <div
    class="absolute top-0 bottom-0 w-px bg-white/60 pointer-events-none z-10"
    style="left: {currentTime * pixelsPerSecond}px"
  ></div>
</div>

<!-- Tooltip -->
{#if hoveredSegment}
  <div
    class="fixed z-50 px-2 py-1 rounded bg-gray-800 border border-gray-700 text-xs text-white shadow-lg pointer-events-none"
    style="left: {tooltipX + 12}px; top: {tooltipY - 30}px"
  >
    <span class="font-medium">{hoveredSegment.label}</span>
    {#if hoveredSegment.confidence != null}
      <span class="text-gray-400 ml-1"
        >{(hoveredSegment.confidence * 100).toFixed(0)}%</span
      >
    {/if}
    <span class="text-gray-500 ml-1">
      {hoveredSegment.start.toFixed(1)}s - {hoveredSegment.end.toFixed(1)}s
    </span>
  </div>
{/if}
