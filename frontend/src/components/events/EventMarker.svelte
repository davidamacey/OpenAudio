<script lang="ts">
  import { playbackStore } from "$lib/stores/playback.svelte";
  import { formatTimestamp } from "$lib/utils/time";
  import type { AudioEvent } from "$lib/types/collection";

  interface Props {
    event: AudioEvent;
    pixelsPerSecond?: number;
    height?: number;
    color?: string;
    onclick?: (event: AudioEvent) => void;
  }

  let {
    event,
    pixelsPerSecond = 100,
    height = 24,
    color = "#f59e0b",
    onclick,
  }: Props = $props();

  let isHovered = $state(false);

  const left = $derived(event.start * pixelsPerSecond);
  const width = $derived((event.end - event.start) * pixelsPerSecond);
  const isPoint = $derived(width < 4);

  function handleClick() {
    playbackStore.seek(event.start);
    onclick?.(event);
  }

  function getEventIcon(type: string): string {
    const icons: Record<string, string> = {
      speech: "?",
      music: "?",
      applause: "?",
      laughter: "?",
      silence: "?",
      noise: "?",
      door: "?",
      footsteps: "?",
      typing: "?",
      phone: "?",
      default: "?",
    };
    return icons[type.toLowerCase()] || icons.default;
  }
</script>

<button
  type="button"
  class="event-marker group transition-all {isPoint ? 'w-1' : ''}"
  style="left: {left}px; {isPoint
    ? ''
    : `width: ${Math.max(width, 4)}px;`} background-color: {color}40"
  onclick={handleClick}
  onmouseenter={() => (isHovered = true)}
  onmouseleave={() => (isHovered = false)}
  title="{event.label}: {formatTimestamp(event.start)} - {formatTimestamp(
    event.end,
  )}"
>
  <!-- Marker line -->
  <div
    class="absolute top-0 w-0.5 transition-all {isHovered
      ? 'opacity-100'
      : 'opacity-60'}"
    style="background-color: {color}; height: {height}px"
  ></div>

  <!-- Event region (if not a point) -->
  {#if !isPoint}
    <div
      class="absolute top-0 h-full opacity-30 transition-opacity group-hover:opacity-50"
      style="background-color: {color}; width: {width}px"
    ></div>
  {/if}

  <!-- Label (on hover) -->
  {#if isHovered}
    <div
      class="absolute bottom-full left-0 mb-1 px-2 py-1 bg-gray-900 border border-gray-700 rounded shadow-lg text-xs whitespace-nowrap z-30"
    >
      <div class="flex items-center gap-1">
        <span>{getEventIcon(event.type)}</span>
        <span class="font-medium text-white">{event.label}</span>
      </div>
      <div class="text-gray-400">
        {formatTimestamp(event.start)}
        {#if event.end !== event.start}
          - {formatTimestamp(event.end)}
        {/if}
      </div>
      {#if event.confidence < 1}
        <div class="text-gray-500 text-[10px]">
          Confidence: {Math.round(event.confidence * 100)}%
        </div>
      {/if}
      {#if event.model}
        <div class="text-gray-500 text-[10px]">
          Model: {event.model}
        </div>
      {/if}
    </div>
  {/if}
</button>
