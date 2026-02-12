<script lang="ts">
  import { generateTimeMarkers } from "$lib/utils/waveform";
  import { playbackStore } from "$lib/stores/playback.svelte";

  interface Props {
    duration: number;
    pixelsPerSecond?: number;
    height?: number;
    offset?: number;
    scrollLeft?: number;
  }

  let {
    duration,
    pixelsPerSecond = 100,
    height = 24,
    offset = 0,
    scrollLeft = 0,
  }: Props = $props();

  let containerElement: HTMLDivElement;
  let containerWidth = $state(0);

  // Generate markers for the full duration using the actual zoom level
  const markers = $derived(
    duration > 0 && pixelsPerSecond > 0
      ? generateTimeMarkers(duration, pixelsPerSecond, 60)
      : [],
  );

  // Playhead position adjusted for scroll
  const playheadPosition = $derived(
    (playbackStore.currentTime - offset) * pixelsPerSecond - scrollLeft,
  );

  $effect(() => {
    if (!containerElement) return;

    const observer = new ResizeObserver((entries) => {
      containerWidth = entries[0].contentRect.width;
    });

    observer.observe(containerElement);

    return () => observer.disconnect();
  });

  let isScrubbing = $state(false);
  let wasPlayingBeforeScrub = false;

  function positionToTime(clientX: number): number {
    const rect = containerElement.getBoundingClientRect();
    const x = clientX - rect.left;
    const time = (x + scrollLeft) / pixelsPerSecond + offset;
    return Math.max(0, Math.min(time, duration));
  }

  function handleClick(event: MouseEvent) {
    // Click is handled by mousedown/up flow; only fire if not a drag
  }

  function handleMouseDown(event: MouseEvent) {
    if (event.button !== 0) return;
    isScrubbing = true;
    wasPlayingBeforeScrub = playbackStore.isPlaying;
    if (wasPlayingBeforeScrub) {
      playbackStore.pause();
    }
    playbackStore.seek(positionToTime(event.clientX));

    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);
  }

  function handleMouseMove(event: MouseEvent) {
    if (!isScrubbing) return;
    playbackStore.seek(positionToTime(event.clientX));
  }

  function handleMouseUp() {
    if (!isScrubbing) return;
    isScrubbing = false;
    if (wasPlayingBeforeScrub) {
      playbackStore.play();
    }
    window.removeEventListener("mousemove", handleMouseMove);
    window.removeEventListener("mouseup", handleMouseUp);
  }
</script>

<div
  class="flex bg-gray-800 border-b border-gray-700"
  style="height: {height}px"
>
  <!-- Spacer to align with track labels -->
  <div class="w-48 flex-shrink-0 border-r border-gray-700/30"></div>

  <div
    bind:this={containerElement}
    class="relative flex-1 cursor-pointer select-none overflow-hidden"
    style="height: {height}px"
    onmousedown={handleMouseDown}
    onkeydown={(e) => {
      if (e.key === "ArrowLeft") playbackStore.seekRelative(-0.1);
      if (e.key === "ArrowRight") playbackStore.seekRelative(0.1);
    }}
    role="slider"
    tabindex="0"
    aria-label="Time ruler"
    aria-valuenow={playbackStore.currentTime}
    aria-valuemin={0}
    aria-valuemax={duration}
  >
    <!-- Time Markers -->
    {#each markers as marker}
      {@const x = (marker.time - offset) * pixelsPerSecond - scrollLeft}
      {#if x >= -50 && x <= containerWidth + 50}
        <div
          class="absolute top-0 flex flex-col items-center"
          style="left: {x}px"
        >
          <div
            class="w-px {marker.primary ? 'h-3 bg-gray-500' : 'h-2 bg-gray-600'}"
          ></div>
          {#if marker.primary}
            <span class="text-[10px] text-gray-400 mt-0.5 whitespace-nowrap">{marker.label}</span>
          {/if}
        </div>
      {/if}
    {/each}

    <!-- Playhead -->
    {#if playheadPosition >= -2 && playheadPosition <= containerWidth + 2}
      <div
        class="absolute top-0 w-0.5 bg-amber-500 z-10"
        style="left: {playheadPosition}px; height: {height}px"
      >
        <div
          class="absolute -top-0.5 left-1/2 -translate-x-1/2 w-3.5 h-3.5 bg-amber-500 rounded-sm cursor-grab active:cursor-grabbing"
          style="clip-path: polygon(50% 100%, 0% 0%, 100% 0%)"
          onmousedown={handleMouseDown}
        ></div>
      </div>
    {/if}
  </div>
</div>
