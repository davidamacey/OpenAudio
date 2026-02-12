<script lang="ts">
  import { playbackStore } from "$lib/stores/playback.svelte";
  import { formatTimestamp } from "$lib/utils/time";
  import type { SpeakerData, SpeakerSegment } from "$lib/types/collection";
  import type { AudioFile } from "$lib/types/collection";

  interface Props {
    speakers: SpeakerData[];
    files: AudioFile[];
    duration: number;
    pixelsPerSecond?: number;
    height?: number;
    onsegmentclick?: (segment: SpeakerSegment) => void;
  }

  let {
    speakers,
    files,
    duration,
    pixelsPerSecond = 100,
    height = 32,
    onsegmentclick,
  }: Props = $props();

  let containerElement: HTMLDivElement;
  let hoveredSegment = $state<SpeakerSegment | null>(null);
  let tooltipPosition = $state({ x: 0, y: 0 });

  const containerWidth = $derived(duration * pixelsPerSecond);
  const currentTime = $derived(playbackStore.currentTime);

  function getSegmentStyle(
    segment: SpeakerSegment,
    speaker: SpeakerData,
  ): string {
    const left = segment.start * pixelsPerSecond;
    const width = (segment.end - segment.start) * pixelsPerSecond;
    return `left: ${left}px; width: ${width}px; background-color: ${speaker.color}`;
  }

  function getFileLabel(fileId: string): string {
    const file = files.find((f) => f.id === fileId);
    return file?.originalFilename || "Unknown";
  }

  function handleSegmentMouseEnter(event: MouseEvent, segment: SpeakerSegment) {
    hoveredSegment = segment;
    updateTooltipPosition(event);
  }

  function handleSegmentMouseMove(event: MouseEvent) {
    updateTooltipPosition(event);
  }

  function handleSegmentMouseLeave() {
    hoveredSegment = null;
  }

  function updateTooltipPosition(event: MouseEvent) {
    const rect = containerElement.getBoundingClientRect();
    tooltipPosition = {
      x: event.clientX - rect.left,
      y: event.clientY - rect.top,
    };
  }

  function handleSegmentClick(segment: SpeakerSegment) {
    playbackStore.seek(segment.start);
    onsegmentclick?.(segment);
  }

  function getSpeakerForSegment(
    segment: SpeakerSegment,
  ): SpeakerData | undefined {
    return speakers.find((s) => s.speakerId === segment.speakerId);
  }
</script>

<div
  bind:this={containerElement}
  class="relative bg-gray-800/50 rounded-lg overflow-hidden"
  style="width: {containerWidth}px; height: {speakers.length * height + 24}px"
>
  <!-- Track labels -->
  <div
    class="absolute left-0 top-0 bottom-0 w-32 bg-gray-800 border-r border-gray-700 z-10"
  >
    {#each speakers as speaker, index}
      <div
        class="flex items-center h-8 px-3 border-b border-gray-700/50"
        style="background-color: {speaker.color}10"
      >
        <div
          class="w-2 h-2 rounded-full mr-2"
          style="background-color: {speaker.color}"
        ></div>
        <span class="text-xs font-medium text-white truncate"
          >{speaker.label}</span
        >
      </div>
    {/each}
  </div>

  <!-- Timeline content -->
  <div class="ml-32 relative" style="height: {speakers.length * height}px">
    {#each speakers as speaker, speakerIndex}
      <div
        class="absolute left-0 right-0 border-b border-gray-700/30"
        style="top: {speakerIndex * height}px; height: {height}px"
      >
        {#each speaker.segments as segment}
          <button
            type="button"
            class="speaker-segment rounded cursor-pointer transition-all hover:opacity-100 hover:scale-y-110"
            style="{getSegmentStyle(segment, speaker)}; height: {height -
              8}px; top: 4px"
            onmouseenter={(e) => handleSegmentMouseEnter(e, segment)}
            onmousemove={handleSegmentMouseMove}
            onmouseleave={handleSegmentMouseLeave}
            onclick={() => handleSegmentClick(segment)}
            title="{speaker.label}: {formatTimestamp(
              segment.start,
            )} - {formatTimestamp(segment.end)}"
          >
          </button>
        {/each}
      </div>
    {/each}

    <!-- Playhead -->
    <div
      class="absolute top-0 bottom-0 w-0.5 bg-amber-500 pointer-events-none z-20"
      style="left: {currentTime * pixelsPerSecond}px"
    ></div>
  </div>

  <!-- Tooltip -->
  {#if hoveredSegment}
    {@const speaker = getSpeakerForSegment(hoveredSegment)}
    <div
      class="absolute px-2 py-1 bg-gray-900 border border-gray-700 rounded shadow-lg text-xs pointer-events-none z-30"
      style="left: {tooltipPosition.x + 10}px; top: {tooltipPosition.y - 40}px"
    >
      <div class="font-medium text-white">{speaker?.label || "Unknown"}</div>
      <div class="text-gray-400">
        {formatTimestamp(hoveredSegment.start)} - {formatTimestamp(
          hoveredSegment.end,
        )}
      </div>
      <div class="text-gray-500 text-[10px]">
        Track: {getFileLabel(hoveredSegment.fileId)}
      </div>
    </div>
  {/if}
</div>
