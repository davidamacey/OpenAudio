<script lang="ts">
  import AnalysisRow from "./AnalysisRow.svelte";
  import TimelineRowLabel from "./TimelineRowLabel.svelte";
  import type { AnalysisResultRow } from "$lib/types/analysis";
  import { timelineStore } from "$lib/stores/timeline.svelte";
  import { buildTimelineRows } from "$lib/utils/timeline";
  import type { TimelineData } from "$lib/utils/timeline";
  import type { SpeakerData, AudioEvent } from "$lib/types/collection";

  interface VadSegmentInput {
    id: string;
    fileId: string;
    startTime: number;
    endTime: number;
    confidence: number;
    isSpeech: boolean;
  }

  interface EmotionSegmentInput {
    id: string;
    fileId: string;
    startTime: number;
    endTime: number;
    emotion: string;
    confidence: number;
    scores?: Record<string, number>;
  }

  interface Props {
    speakers: SpeakerData[];
    events: AudioEvent[];
    timelineData?: TimelineData;
    pixelsPerSecond: number;
    duration: number;
    vadSegments?: VadSegmentInput[];
    emotionSegments?: EmotionSegmentInput[];
  }

  let {
    speakers,
    events,
    timelineData,
    pixelsPerSecond,
    duration,
    vadSegments,
    emotionSegments,
  }: Props = $props();

  const rows = $derived(
    buildTimelineRows({
      speakers,
      events,
      timelineData,
      vadSegments,
      emotionSegments,
    }),
  );

  const visibleRows = $derived(
    rows.filter((r) => !timelineStore.isHidden(r.type)),
  );

  function getRowColor(row: AnalysisResultRow): string {
    switch (row.type) {
      case "vad":
        return "#22C55E";
      case "speakers":
        return "#60A5FA";
      case "events":
        return "#F59E0B";
      case "emotion":
        return "#EC4899";
      case "clap":
        return "#A855F7";
      case "separation":
        return "#14B8A6";
      default:
        return "#6B7280";
    }
  }
</script>

{#if visibleRows.length > 0}
  <div class="divide-y divide-gray-800/50">
    {#each visibleRows as row (row.type)}
      {@const isCollapsed = timelineStore.isCollapsed(row.type)}

      <!-- Main row -->
      <div class="flex items-stretch hover:bg-gray-800/30 transition-colors">
        <TimelineRowLabel
          label={row.label}
          model={row.model}
          color={getRowColor(row)}
          collapsed={isCollapsed}
          hasSubRows={!!row.subRows && row.subRows.length > 0}
          ontoggle={() => timelineStore.toggleCollapse(row.type)}
          onhide={() => timelineStore.hideRow(row.type)}
        />
        <div class="flex-1 min-w-0">
          <AnalysisRow
            segments={row.segments}
            {pixelsPerSecond}
            {duration}
          />
        </div>
      </div>

      <!-- Sub-rows (e.g., individual speakers) -->
      {#if !isCollapsed && row.subRows}
        {#each row.subRows as subRow, i (subRow.label)}
          <div
            class="flex items-stretch hover:bg-gray-800/20 transition-colors"
          >
            <TimelineRowLabel
              label={subRow.label}
              color={subRow.segments[0]?.color}
              collapsed={false}
              hasSubRows={false}
            />
            <div class="flex-1 min-w-0">
              <AnalysisRow
                segments={subRow.segments}
                {pixelsPerSecond}
                {duration}
                height={24}
              />
            </div>
          </div>
        {/each}
      {/if}
    {/each}
  </div>
{/if}

<!-- Show hidden rows indicator -->
{#if timelineStore.hiddenRows.size > 0}
  <div class="flex items-center gap-2 px-4 py-1.5 bg-gray-800/20 border-t border-gray-800/50">
    <span class="text-[10px] text-gray-500">
      {timelineStore.hiddenRows.size} hidden
    </span>
    <button
      type="button"
      class="text-[10px] text-primary-400 hover:text-primary-300 transition-colors"
      onclick={() => timelineStore.showAll()}
    >
      Show All
    </button>
  </div>
{/if}
