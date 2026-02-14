<script lang="ts">
  import { ChevronDown, ChevronRight, Mic, Calendar } from "lucide-svelte";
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

  // Group rows into Speech (vad, speakers, emotion) and Events
  const SPEECH_TYPES = new Set(["vad", "speakers", "emotion"]);
  const speechRows = $derived(visibleRows.filter((r) => SPEECH_TYPES.has(r.type)));
  const eventRows = $derived(visibleRows.filter((r) => !SPEECH_TYPES.has(r.type)));

  // Key rows to show when group is collapsed (preview)
  const speakersPreviewRow = $derived(speechRows.find((r) => r.type === "speakers"));
  const yamnetPreviewRow = $derived.by(() => {
    for (const row of eventRows) {
      if (row.subRows) {
        const yamnet = row.subRows.find((sr) => sr.model === "yamnet");
        if (yamnet) return yamnet;
      }
      if (row.model === "yamnet") return row;
    }
    return eventRows[0]?.subRows?.[0] ?? null;
  });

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
      case "separation":
        return "#14B8A6";
      default:
        return "#6B7280";
    }
  }
</script>

{#if visibleRows.length > 0}
  <div class="divide-y divide-gray-800/50">

    <!-- Speech Group -->
    {#if speechRows.length > 0}
      <div class="flex items-stretch hover:bg-blue-900/10 transition-colors">
        <!-- Label portion (sticky left, fixed width) -->
        <div
          class="flex-shrink-0 w-48 px-3 py-1.5 bg-blue-900/10 flex items-center gap-2 cursor-pointer sticky left-0 z-10"
          onclick={() => timelineStore.toggleGroupCollapse('_timeline_speech')}
          role="button"
          tabindex="0"
          onkeydown={(e) => e.key === 'Enter' && timelineStore.toggleGroupCollapse('_timeline_speech')}
        >
          <span class="text-blue-400">
            {#if timelineStore.isGroupCollapsed('_timeline_speech')}
              <ChevronRight class="w-3.5 h-3.5" />
            {:else}
              <ChevronDown class="w-3.5 h-3.5" />
            {/if}
          </span>
          <Mic class="w-3.5 h-3.5 text-blue-400" />
          <span class="text-[11px] font-semibold text-blue-300 uppercase tracking-wider">Speech</span>
          <span class="text-[10px] text-gray-500">({speechRows.reduce((n, r) => n + r.segments.length + (r.subRows?.reduce((s, sr) => s + sr.segments.length, 0) ?? 0), 0)})</span>
        </div>
        <!-- Inline preview when collapsed: speakers analysis row -->
        {#if timelineStore.isGroupCollapsed('_timeline_speech') && speakersPreviewRow}
          <div class="flex-1 min-w-0">
            <AnalysisRow
              segments={speakersPreviewRow.segments}
              {pixelsPerSecond}
              {duration}
              height={24}
              showLabels
            />
          </div>
        {:else if timelineStore.isGroupCollapsed('_timeline_speech')}
          <div class="flex-1"></div>
        {:else}
          <div class="flex-1"></div>
        {/if}
      </div>

      {#if !timelineStore.isGroupCollapsed('_timeline_speech')}
        {#each speechRows as row (row.type)}
          {@const isCollapsed = timelineStore.isCollapsed(row.type)}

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
                showLabels={row.type === "speakers"}
              />
            </div>
          </div>

          {#if !isCollapsed && row.subRows}
            {#each row.subRows as subRow (subRow.label)}
              <div class="flex items-stretch hover:bg-gray-800/20 transition-colors">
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
      {/if}
    {/if}

    <!-- Events Group -->
    {#if eventRows.length > 0}
      <div class="flex items-stretch hover:bg-amber-900/10 transition-colors">
        <!-- Label portion (sticky left, fixed width) -->
        <div
          class="flex-shrink-0 w-48 px-3 py-1.5 bg-amber-900/10 flex items-center gap-2 cursor-pointer sticky left-0 z-10"
          onclick={() => timelineStore.toggleGroupCollapse('_timeline_events')}
          role="button"
          tabindex="0"
          onkeydown={(e) => e.key === 'Enter' && timelineStore.toggleGroupCollapse('_timeline_events')}
        >
          <span class="text-amber-400">
            {#if timelineStore.isGroupCollapsed('_timeline_events')}
              <ChevronRight class="w-3.5 h-3.5" />
            {:else}
              <ChevronDown class="w-3.5 h-3.5" />
            {/if}
          </span>
          <Calendar class="w-3.5 h-3.5 text-amber-400" />
          <span class="text-[11px] font-semibold text-amber-300 uppercase tracking-wider">Events</span>
          <span class="text-[10px] text-gray-500">({eventRows.reduce((n, r) => n + r.segments.length + (r.subRows?.reduce((s, sr) => s + sr.segments.length, 0) ?? 0), 0)})</span>
        </div>
        <!-- Inline preview when collapsed: YAMNet analysis row -->
        {#if timelineStore.isGroupCollapsed('_timeline_events') && yamnetPreviewRow}
          <div class="flex-1 min-w-0">
            <AnalysisRow
              segments={yamnetPreviewRow.segments}
              {pixelsPerSecond}
              {duration}
              height={24}
              showLabels
            />
          </div>
        {:else}
          <div class="flex-1"></div>
        {/if}
      </div>

      {#if !timelineStore.isGroupCollapsed('_timeline_events')}
        {#each eventRows as row (row.type)}
          {#if row.subRows && row.subRows.length > 0 && row.segments.length === 0}
            <!-- Skip redundant parent row; render model subRows directly -->
            {#each row.subRows as subRow (subRow.label)}
              <div class="flex items-stretch hover:bg-gray-800/20 transition-colors">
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
                    showLabels
                  />
                </div>
              </div>
            {/each}
          {:else}
            {@const isCollapsed = timelineStore.isCollapsed(row.type)}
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

            {#if !isCollapsed && row.subRows}
              {#each row.subRows as subRow (subRow.label)}
                <div class="flex items-stretch hover:bg-gray-800/20 transition-colors">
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
                      showLabels
                    />
                  </div>
                </div>
              {/each}
            {/if}
          {/if}
        {/each}
      {/if}
    {/if}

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
