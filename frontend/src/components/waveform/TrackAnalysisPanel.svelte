<script lang="ts">
  import type {
    AudioEvent,
    VadSegmentData,
    EmotionSegmentData,
  } from "$lib/types/collection";
  import { playbackStore } from "$lib/stores/playback.svelte";

  interface Props {
    fileEvents: AudioEvent[];
    fileVad: VadSegmentData[];
    fileEmotions: EmotionSegmentData[];
    pixelsPerSecond: number;
    duration: number;
    alignmentOffset?: number;
  }

  let {
    fileEvents,
    fileVad,
    fileEmotions,
    pixelsPerSecond,
    duration,
    alignmentOffset = 0,
  }: Props = $props();

  const EMOTION_COLORS: Record<string, string> = {
    happy: "#22c55e",
    joy: "#22c55e",
    sad: "#3b82f6",
    sadness: "#3b82f6",
    angry: "#ef4444",
    anger: "#ef4444",
    neutral: "#6b7280",
    fear: "#a855f7",
    surprise: "#f59e0b",
    disgust: "#84cc16",
    contempt: "#f97316",
  };

  const ROW_HEIGHT = 20;

  let hasEvents = $derived(fileEvents.length > 0);
  let hasVad = $derived(fileVad.length > 0);
  let hasEmotions = $derived(fileEmotions.length > 0);

  let visibleRowCount = $derived(
    (hasEvents ? 1 : 0) +
      (hasVad ? 1 : 0) +
      (hasEmotions ? 1 : 0),
  );

  let totalWidth = $derived(duration * pixelsPerSecond);

  function segmentLeft(start: number): number {
    return (start + alignmentOffset) * pixelsPerSecond;
  }

  function segmentWidth(start: number, end: number): number {
    return Math.max(1, (end - start) * pixelsPerSecond);
  }

  function seekTo(time: number) {
    playbackStore.seek(time + alignmentOffset);
  }

  function getEmotionColor(emotion: string): string {
    const key = emotion.toLowerCase();
    return EMOTION_COLORS[key] ?? "#6b7280";
  }
</script>

{#if visibleRowCount > 0}
  <div
    class="flex bg-gray-900/40"
    style:height="{visibleRowCount * ROW_HEIGHT}px"
  >
    <!-- Labels column -->
    <div class="flex w-[192px] min-w-[192px] flex-col">
      {#if hasEvents}
        <div
          class="flex items-center px-2 text-[10px] font-medium uppercase tracking-wider text-gray-500"
          style:height="{ROW_HEIGHT}px"
        >
          Events
        </div>
      {/if}
      {#if hasEmotions}
        <div
          class="flex items-center px-2 text-[10px] font-medium uppercase tracking-wider text-gray-500"
          style:height="{ROW_HEIGHT}px"
        >
          Emotion
        </div>
      {/if}
      {#if hasVad}
        <div
          class="flex items-center px-2 text-[10px] font-medium uppercase tracking-wider text-gray-500"
          style:height="{ROW_HEIGHT}px"
        >
          VAD
        </div>
      {/if}
    </div>

    <!-- Segments area -->
    <div class="relative min-w-0 flex-1 overflow-hidden">
      <div class="relative" style:width="{totalWidth}px" style:height="{visibleRowCount * ROW_HEIGHT}px">
        <!-- Event segments -->
        {#if hasEvents}
          {@const rowTop = 0}
          {#each fileEvents as evt (evt.id)}
            <button
              class="absolute flex cursor-pointer items-center overflow-hidden rounded-sm border-0 px-0.5"
              style:left="{segmentLeft(evt.start)}px"
              style:width="{segmentWidth(evt.start, evt.end)}px"
              style:top="{rowTop}px"
              style:height="{ROW_HEIGHT - 2}px"
              style:background-color="#f97316"
              style:opacity="0.65"
              title="{evt.label}: {evt.start.toFixed(1)}s - {evt.end.toFixed(1)}s ({(evt.confidence * 100).toFixed(0)}%)"
              onclick={() => seekTo(evt.start)}
            >
              {#if segmentWidth(evt.start, evt.end) > 30}
                <span class="truncate text-[9px] font-medium leading-none text-white">
                  {evt.label}
                </span>
              {/if}
            </button>
          {/each}
        {/if}

        <!-- Emotion segments -->
        {#if hasEmotions}
          {@const rowTop = (hasEvents ? 1 : 0) * ROW_HEIGHT}
          {#each fileEmotions as emo (emo.id)}
            <button
              class="absolute flex cursor-pointer items-center overflow-hidden rounded-sm border-0 px-0.5"
              style:left="{segmentLeft(emo.startTime)}px"
              style:width="{segmentWidth(emo.startTime, emo.endTime)}px"
              style:top="{rowTop}px"
              style:height="{ROW_HEIGHT - 2}px"
              style:background-color="{getEmotionColor(emo.emotion)}"
              style:opacity="0.65"
              title="{emo.emotion}: {emo.startTime.toFixed(1)}s - {emo.endTime.toFixed(1)}s ({(emo.confidence * 100).toFixed(0)}%)"
              onclick={() => seekTo(emo.startTime)}
            >
              {#if segmentWidth(emo.startTime, emo.endTime) > 30}
                <span class="truncate text-[9px] font-medium leading-none text-white">
                  {emo.emotion}
                </span>
              {/if}
            </button>
          {/each}
        {/if}

        <!-- VAD segments -->
        {#if hasVad}
          {@const rowTop = ((hasEvents ? 1 : 0) + (hasEmotions ? 1 : 0)) * ROW_HEIGHT}
          {#each fileVad as vad (vad.id)}
            <button
              class="absolute flex cursor-pointer items-center overflow-hidden rounded-sm border-0"
              style:left="{segmentLeft(vad.startTime)}px"
              style:width="{segmentWidth(vad.startTime, vad.endTime)}px"
              style:top="{rowTop}px"
              style:height="{ROW_HEIGHT - 2}px"
              style:background-color="{vad.isSpeech ? '#22c55e' : '#374151'}"
              style:opacity="{vad.isSpeech ? '0.65' : '0.4'}"
              title="{vad.isSpeech ? 'Speech' : 'Silence'}: {vad.startTime.toFixed(1)}s - {vad.endTime.toFixed(1)}s"
              onclick={() => seekTo(vad.startTime)}
            >
            </button>
          {/each}
        {/if}
      </div>
    </div>
  </div>
{/if}
