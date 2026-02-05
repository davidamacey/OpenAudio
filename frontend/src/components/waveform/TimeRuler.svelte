<script lang="ts">
  import { generateTimeMarkers } from "$lib/utils/waveform";
  import { playbackStore } from "$lib/stores/playback";

  interface Props {
    duration: number;
    pixelsPerSecond?: number;
    height?: number;
    offset?: number;
  }

  let {
    duration,
    pixelsPerSecond = 100,
    height = 24,
    offset = 0,
  }: Props = $props();

  let containerElement: HTMLDivElement;
  let containerWidth = $state(0);

  const markers = $derived(
    containerWidth > 0 ? generateTimeMarkers(duration, containerWidth, 60) : [],
  );

  const playheadPosition = $derived(
    (playbackStore.currentTime - offset) * pixelsPerSecond,
  );

  $effect(() => {
    if (!containerElement) return;

    const observer = new ResizeObserver((entries) => {
      containerWidth = entries[0].contentRect.width;
    });

    observer.observe(containerElement);

    return () => observer.disconnect();
  });

  function handleClick(event: MouseEvent) {
    const rect = containerElement.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const time = x / pixelsPerSecond + offset;
    playbackStore.seek(Math.max(0, Math.min(time, duration)));
  }
</script>

<div
  bind:this={containerElement}
  class="relative bg-gray-800 border-b border-gray-700 cursor-pointer select-none"
  style="height: {height}px"
  onclick={handleClick}
  onkeydown={(e) =>
    e.key === "Enter" && handleClick(e as unknown as MouseEvent)}
  role="slider"
  tabindex="0"
  aria-label="Time ruler"
  aria-valuenow={playbackStore.currentTime}
  aria-valuemin={0}
  aria-valuemax={duration}
>
  <!-- Time Markers -->
  {#each markers as marker}
    {@const x = (marker.time - offset) * pixelsPerSecond}
    {#if x >= 0 && x <= containerWidth}
      <div
        class="absolute top-0 flex flex-col items-center"
        style="left: {x}px"
      >
        <div
          class="w-px {marker.primary ? 'h-3 bg-gray-500' : 'h-2 bg-gray-600'}"
        ></div>
        {#if marker.primary}
          <span class="text-[10px] text-gray-400 mt-0.5">{marker.label}</span>
        {/if}
      </div>
    {/if}
  {/each}

  <!-- Playhead -->
  {#if playheadPosition >= 0 && playheadPosition <= containerWidth}
    <div
      class="absolute top-0 w-0.5 bg-amber-500 pointer-events-none z-10"
      style="left: {playheadPosition}px; height: {height}px"
    >
      <div
        class="absolute -top-0 left-1/2 -translate-x-1/2 w-3 h-3 bg-amber-500 rotate-45 transform origin-center"
      ></div>
    </div>
  {/if}
</div>
