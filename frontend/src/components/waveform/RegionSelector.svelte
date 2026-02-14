<script lang="ts">
  import { selectionStore } from "$lib/stores/selection.svelte";
  import { playbackStore } from "$lib/stores/playback.svelte";
  import { formatTimestamp } from "$lib/utils/time";

  interface Props {
    duration: number;
    pixelsPerSecond?: number;
    height?: number;
    offset?: number;
    regionSelectMode?: boolean;
  }

  let {
    duration,
    pixelsPerSecond = 100,
    height = 100,
    offset = 0,
    regionSelectMode = false,
  }: Props = $props();

  let containerElement: HTMLDivElement;

  const hasSelection = $derived(selectionStore.hasSelection);
  const selectionStart = $derived(selectionStore.start);
  const selectionEnd = $derived(selectionStore.end);

  const startX = $derived(
    selectionStart !== null ? (selectionStart - offset) * pixelsPerSecond : 0,
  );

  const endX = $derived(
    selectionEnd !== null ? (selectionEnd - offset) * pixelsPerSecond : 0,
  );

  const selectionWidth = $derived(Math.abs(endX - startX));
  const selectionLeft = $derived(Math.min(startX, endX));

  function handleMouseDown(event: MouseEvent) {
    if (event.button !== 0) return;

    const rect = containerElement.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const time = x / pixelsPerSecond + offset;

    if (regionSelectMode) {
      // Region selection mode: drag to create a selection region
      selectionStore.startSelection(time);

      function handleMouseMove(e: MouseEvent) {
        const moveX = e.clientX - rect.left;
        const moveTime = moveX / pixelsPerSecond + offset;
        selectionStore.updateSelection(Math.max(0, Math.min(moveTime, duration)));
      }

      function handleMouseUp() {
        selectionStore.endSelection();
        document.removeEventListener("mousemove", handleMouseMove);
        document.removeEventListener("mouseup", handleMouseUp);
      }

      document.addEventListener("mousemove", handleMouseMove);
      document.addEventListener("mouseup", handleMouseUp);
    } else {
      // Seek mode: click toggles play/pause; drag to scrub
      const wasPlaying = playbackStore.isPlaying;
      if (wasPlaying) {
        playbackStore.pause();
      }

      const seekTime = Math.max(0, Math.min(time, duration));

      let hasDragged = false;

      function handleMouseMove(e: MouseEvent) {
        hasDragged = true;
        const moveX = e.clientX - rect.left;
        const moveTime = moveX / pixelsPerSecond + offset;
        // During scrub, pause and just update position
        if (playbackStore.isPlaying) playbackStore.pause();
        playbackStore.seek(Math.max(0, Math.min(moveTime, duration)));
      }

      function handleMouseUp() {
        if (hasDragged) {
          // After scrub, resume play from final position
          playbackStore.play();
        } else if (!wasPlaying) {
          // Simple click while paused: seek and play
          playbackStore.seek(seekTime);
          if (seekTime < duration - 0.05) {
            playbackStore.play();
          }
        }
        // If wasPlaying && !hasDragged: already paused above, stay paused
        document.removeEventListener("mousemove", handleMouseMove);
        document.removeEventListener("mouseup", handleMouseUp);
      }

      document.addEventListener("mousemove", handleMouseMove);
      document.addEventListener("mouseup", handleMouseUp);
    }
  }

  function handleResizeStart(edge: "start" | "end", event: MouseEvent) {
    event.stopPropagation();

    const rect = containerElement.getBoundingClientRect();

    function handleMouseMove(e: MouseEvent) {
      const x = e.clientX - rect.left;
      const time = Math.max(
        0,
        Math.min(x / pixelsPerSecond + offset, duration),
      );

      if (edge === "start" && selectionEnd !== null) {
        if (time < selectionEnd) {
          selectionStore.setSelection(
            time,
            selectionEnd,
            selectionStore.trackIds,
          );
        }
      } else if (edge === "end" && selectionStart !== null) {
        if (time > selectionStart) {
          selectionStore.setSelection(
            selectionStart,
            time,
            selectionStore.trackIds,
          );
        }
      }
    }

    function handleMouseUp() {
      document.removeEventListener("mousemove", handleMouseMove);
      document.removeEventListener("mouseup", handleMouseUp);
    }

    document.addEventListener("mousemove", handleMouseMove);
    document.addEventListener("mouseup", handleMouseUp);
  }
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<div
  bind:this={containerElement}
  class="absolute inset-0 {regionSelectMode ? 'cursor-crosshair' : 'cursor-pointer'}"
  style:pointer-events="auto"
  style="height: {height}px"
  onmousedown={handleMouseDown}
  role="application"
  aria-label="Waveform interaction area — {regionSelectMode ? 'drag to select region' : 'click to seek and play'}"
>
  {#if hasSelection && selectionWidth > 0}
    <!-- Selection region -->
    <div
      class="absolute top-0 bottom-0 bg-primary-500/20 border-x-2 border-primary-500"
      style="left: {selectionLeft}px; width: {selectionWidth}px"
    >
      <!-- Start handle -->
      <div
        class="absolute left-0 top-0 bottom-0 w-2 cursor-ew-resize hover:bg-primary-500/50 -translate-x-1/2"
        onmousedown={(e) => handleResizeStart("start", e)}
        role="slider"
        tabindex="0"
        aria-label="Selection start"
        aria-valuenow={selectionStart ?? 0}
      ></div>

      <!-- End handle -->
      <div
        class="absolute right-0 top-0 bottom-0 w-2 cursor-ew-resize hover:bg-primary-500/50 translate-x-1/2"
        onmousedown={(e) => handleResizeStart("end", e)}
        role="slider"
        tabindex="0"
        aria-label="Selection end"
        aria-valuenow={selectionEnd ?? 0}
      ></div>

      <!-- Selection info -->
      <div
        class="absolute top-1 left-1/2 -translate-x-1/2 px-2 py-0.5 bg-gray-900/90 rounded text-xs text-white whitespace-nowrap"
      >
        {#if selectionStart !== null && selectionEnd !== null}
          {formatTimestamp(Math.min(selectionStart, selectionEnd))} - {formatTimestamp(
            Math.max(selectionStart, selectionEnd),
          )}
        {/if}
      </div>
    </div>
  {/if}
</div>
