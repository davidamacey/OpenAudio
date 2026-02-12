<script lang="ts">
  import { Edit2, Trash2, GitMerge, MoreVertical, Play, ChevronDown, ChevronRight } from "lucide-svelte";
  import SpeakerBadge from "./SpeakerBadge.svelte";
  import { formatDuration } from "$lib/utils/time";
  import { playbackStore } from "$lib/stores/playback.svelte";
  import type { SpeakerData } from "$lib/types/collection";
  import type { Speaker } from "$lib/types/speaker";

  interface Props {
    speakers: SpeakerData[];
    selectedSpeakerId?: string | null;
    onselect?: (speakerId: string) => void;
    onedit?: (speakerId: string) => void;
    onmerge?: (speakerId: string) => void;
    ondelete?: (speakerId: string) => void;
  }

  let {
    speakers,
    selectedSpeakerId = null,
    onselect,
    onedit,
    onmerge,
    ondelete,
  }: Props = $props();

  let openMenuId = $state<string | null>(null);
  let expandedSpeakerId = $state<string | null>(null);

  function getSpeaker(data: SpeakerData): Speaker {
    return {
      id: data.speakerId,
      label: data.label,
      color: data.color,
    };
  }

  function getTotalDuration(speaker: SpeakerData): number {
    return speaker.segments.reduce(
      (sum, seg) => sum + (seg.end - seg.start),
      0,
    );
  }

  function getSegmentCount(speaker: SpeakerData): number {
    return speaker.segments.length;
  }

  function getSortedSegments(speaker: SpeakerData) {
    return [...speaker.segments].sort((a, b) => a.start - b.start);
  }

  function toggleMenu(speakerId: string) {
    openMenuId = openMenuId === speakerId ? null : speakerId;
  }

  function handleEdit(speakerId: string) {
    openMenuId = null;
    onedit?.(speakerId);
  }

  function handleMerge(speakerId: string) {
    openMenuId = null;
    onmerge?.(speakerId);
  }

  function handleDelete(speakerId: string) {
    openMenuId = null;
    ondelete?.(speakerId);
  }
</script>

<div class="space-y-1">
  {#each speakers as speaker (speaker.speakerId)}
    {@const isSelected = selectedSpeakerId === speaker.speakerId}
    {@const totalDuration = getTotalDuration(speaker)}
    {@const segmentCount = getSegmentCount(speaker)}

    <div>
      <div
        class="group flex items-center gap-3 p-3 rounded-lg transition-colors cursor-pointer
               {isSelected ? 'bg-gray-700' : 'hover:bg-gray-800'}"
        onclick={() => {
          expandedSpeakerId = expandedSpeakerId === speaker.speakerId ? null : speaker.speakerId;
          onselect?.(speaker.speakerId);
        }}
        onkeydown={(e) => e.key === "Enter" && onselect?.(speaker.speakerId)}
        role="button"
        tabindex="0"
      >
        <!-- Expand chevron -->
        <div class="flex-shrink-0 text-gray-500">
          {#if expandedSpeakerId === speaker.speakerId}
            <ChevronDown class="w-3.5 h-3.5" />
          {:else}
            <ChevronRight class="w-3.5 h-3.5" />
          {/if}
        </div>

        <!-- Speaker Badge -->
        <SpeakerBadge speaker={getSpeaker(speaker)} size="md" />

        <!-- Stats -->
        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-3 text-xs text-gray-400">
            <span>{formatDuration(totalDuration)}</span>
            <span class="text-gray-600">|</span>
            <span>{segmentCount} segment{segmentCount === 1 ? "" : "s"}</span>
          </div>
        </div>

        <!-- Actions Menu -->
        <div class="relative">
          <button
            type="button"
            class="p-1.5 rounded opacity-0 group-hover:opacity-100 hover:bg-gray-600 text-gray-400 hover:text-white transition-all"
            onclick={(e) => {
              e.stopPropagation();
              toggleMenu(speaker.speakerId);
            }}
            aria-label="Speaker options"
          >
            <MoreVertical class="w-4 h-4" />
          </button>

          {#if openMenuId === speaker.speakerId}
            <div
              class="absolute right-0 top-full mt-1 w-40 py-1 bg-gray-800 border border-gray-700 rounded-lg shadow-xl z-20"
            >
              {#if onedit}
                <button
                  type="button"
                  class="flex items-center gap-2 w-full px-3 py-2 text-sm text-gray-300 hover:bg-gray-700 hover:text-white"
                  onclick={() => handleEdit(speaker.speakerId)}
                >
                  <Edit2 class="w-4 h-4" />
                  Rename
                </button>
              {/if}

              {#if onmerge}
                <button
                  type="button"
                  class="flex items-center gap-2 w-full px-3 py-2 text-sm text-gray-300 hover:bg-gray-700 hover:text-white"
                  onclick={() => handleMerge(speaker.speakerId)}
                >
                  <GitMerge class="w-4 h-4" />
                  Merge with...
                </button>
              {/if}

              {#if ondelete}
                <button
                  type="button"
                  class="flex items-center gap-2 w-full px-3 py-2 text-sm text-red-400 hover:bg-gray-700 hover:text-red-300"
                  onclick={() => handleDelete(speaker.speakerId)}
                >
                  <Trash2 class="w-4 h-4" />
                  Delete
                </button>
              {/if}
            </div>
          {/if}
        </div>
      </div>

      <!-- Expandable segment timestamps -->
      {#if expandedSpeakerId === speaker.speakerId && speaker.segments.length > 0}
        <div class="ml-10 mb-2 space-y-0.5">
          {#each getSortedSegments(speaker) as seg}
            <button
              type="button"
              class="w-full flex items-center gap-2 px-2 py-1 rounded text-left hover:bg-gray-800/60 transition-colors group/seg"
              onclick={() => playbackStore.seek(seg.start)}
            >
              <Play class="w-3 h-3 text-gray-600 group-hover/seg:text-amber-400 flex-shrink-0 transition-colors" />
              <span class="text-xs font-mono text-gray-400">
                {formatDuration(seg.start)} - {formatDuration(seg.end)}
              </span>
              <span class="text-[10px] text-gray-600 ml-auto">
                {formatDuration(seg.end - seg.start)}
              </span>
            </button>
          {/each}
        </div>
      {/if}
    </div>
  {/each}

  {#if speakers.length === 0}
    <div class="py-8 text-center text-gray-500">
      <p>No speakers detected</p>
      <p class="text-sm mt-1">Run speaker diarization to identify speakers</p>
    </div>
  {/if}
</div>

<svelte:window onclick={() => (openMenuId = null)} />
