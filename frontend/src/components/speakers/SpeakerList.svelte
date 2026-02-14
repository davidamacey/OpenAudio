<script lang="ts">
  import { Edit2, Trash2, GitMerge, MoreVertical, Play, ChevronDown, ChevronRight, FileAudio, Link } from "lucide-svelte";
  import SpeakerBadge from "./SpeakerBadge.svelte";
  import SpeakerLabelEditor from "$components/timeline/SpeakerLabelEditor.svelte";
  import { formatDuration } from "$lib/utils/time";
  import { playbackStore } from "$lib/stores/playback.svelte";

  // Svelte action to portal an element to document.body (escapes all overflow containers)
  function portal(node: HTMLElement) {
    document.body.appendChild(node);
    return {
      destroy() {
        node.remove();
      },
    };
  }
  import type { SpeakerData, AudioFile } from "$lib/types/collection";
  import type { Speaker } from "$lib/types/speaker";
  import { SPEAKER_COLORS } from "$lib/types/speaker";

  interface Props {
    speakers: SpeakerData[];
    files?: AudioFile[];
    selectedSpeakerId?: string | null;
    onselect?: (speakerId: string) => void;
    onedit?: (speakerId: string) => void;
    onrename?: (speakerId: string, newName: string) => void;
    onmerge?: (speakerId: string) => void;
    onmergegroup?: (speakerIds: string[]) => void;
    ondelete?: (speakerId: string) => void;
  }

  let {
    speakers,
    files = [],
    selectedSpeakerId = null,
    onselect,
    onedit,
    onrename,
    onmerge,
    onmergegroup,
    ondelete,
  }: Props = $props();

  let openMenuId = $state<string | null>(null);
  let expandedSpeakerId = $state<string | null>(null);
  let menuButtonEls = $state<Map<string, HTMLButtonElement>>(new Map());
  let menuPosition = $state({ top: 0, left: 0 });

  // Group speakers by clusterId when available
  interface ClusterGroup {
    clusterId: number;
    color: string;
    speakers: SpeakerData[];
  }

  const clusteredGroups = $derived.by(() => {
    const groups: ClusterGroup[] = [];
    const ungrouped: SpeakerData[] = [];

    const clusterMap = new Map<number, SpeakerData[]>();
    for (const s of speakers) {
      if (s.clusterId != null) {
        const existing = clusterMap.get(s.clusterId) ?? [];
        existing.push(s);
        clusterMap.set(s.clusterId, existing);
      } else {
        ungrouped.push(s);
      }
    }

    for (const [clusterId, members] of clusterMap) {
      if (members.length > 1) {
        groups.push({
          clusterId,
          color: SPEAKER_COLORS[clusterId % SPEAKER_COLORS.length],
          speakers: members,
        });
      } else {
        ungrouped.push(...members);
      }
    }

    return { groups, ungrouped };
  });

  const hasClusters = $derived(clusteredGroups.groups.length > 0);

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

  function getFileNames(speaker: SpeakerData): string[] {
    const fileIds = new Set(speaker.segments.map((s) => s.fileId));
    return Array.from(fileIds).map((fid) => {
      const file = files.find((f) => f.id === fid);
      return file?.filename ?? fid.slice(0, 8);
    });
  }

  function toggleMenu(speakerId: string, buttonEl?: HTMLButtonElement) {
    if (openMenuId === speakerId) {
      openMenuId = null;
    } else {
      if (buttonEl) {
        const rect = buttonEl.getBoundingClientRect();
        menuPosition = { top: rect.bottom + 4, left: rect.right - 160 };
      }
      openMenuId = speakerId;
    }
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

  function handleMergeGroup(group: ClusterGroup) {
    onmergegroup?.(group.speakers.map((s) => s.speakerId));
  }
</script>

<div class="space-y-1">
  <!-- Clustered speaker groups -->
  {#if hasClusters}
    {#each clusteredGroups.groups as group (group.clusterId)}
      <div
        class="rounded-lg border-l-[3px] mb-3"
        style="border-left-color: {group.color}"
      >
        <div class="flex items-center justify-between px-3 py-1.5 bg-gray-800/40 rounded-t-lg">
          <div class="flex items-center gap-2">
            <Link class="w-3 h-3 text-gray-500" />
            <span class="text-[10px] font-medium text-gray-400 uppercase tracking-wider">
              Matched Speaker Group
            </span>
            <span class="text-[10px] text-gray-600">
              ({group.speakers.length} sources)
            </span>
          </div>
          {#if onmergegroup}
            <button
              type="button"
              class="flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-medium
                     bg-primary-600/20 text-primary-400 hover:bg-primary-600/30 transition-colors"
              onclick={() => handleMergeGroup(group)}
            >
              <GitMerge class="w-3 h-3" />
              Merge All
            </button>
          {/if}
        </div>

        {#each group.speakers as speaker (speaker.speakerId)}
          {@const isSelected = selectedSpeakerId === speaker.speakerId}
          {@const totalDuration = getTotalDuration(speaker)}
          {@const segmentCount = getSegmentCount(speaker)}
          {@const speakerFiles = getFileNames(speaker)}

          <div>
            <div
              class="group flex items-center gap-3 p-3 transition-colors cursor-pointer
                     {isSelected ? 'bg-gray-700' : 'hover:bg-gray-800'}"
              onclick={() => {
                expandedSpeakerId = expandedSpeakerId === speaker.speakerId ? null : speaker.speakerId;
                onselect?.(speaker.speakerId);
              }}
              onkeydown={(e) => e.key === "Enter" && onselect?.(speaker.speakerId)}
              role="button"
              tabindex="0"
            >
              <div class="flex-shrink-0 text-gray-500">
                {#if expandedSpeakerId === speaker.speakerId}
                  <ChevronDown class="w-3.5 h-3.5" />
                {:else}
                  <ChevronRight class="w-3.5 h-3.5" />
                {/if}
              </div>

              <!-- Speaker color dot + inline editable name -->
              <div
                class="inline-flex items-center px-2 rounded-full h-8 text-sm gap-2"
                style="background-color: {speaker.color}20; color: {speaker.color}"
              >
                <span
                  class="rounded-full w-3 h-3 flex-shrink-0"
                  style="background-color: {speaker.color}"
                ></span>
                {#if onrename}
                  <!-- svelte-ignore a11y_click_events_have_key_events -->
                  <!-- svelte-ignore a11y_no_static_element_interactions -->
                  <span onclick={(e) => e.stopPropagation()}>
                    <SpeakerLabelEditor
                      speakerId={speaker.speakerId}
                      currentLabel={speaker.label}
                      onsave={onrename}
                    />
                  </span>
                {:else}
                  <span class="font-medium truncate max-w-24">{speaker.label}</span>
                {/if}
              </div>

              <div class="flex-1 min-w-0">
                <div class="flex items-center gap-3 text-xs text-gray-400">
                  <span>{formatDuration(totalDuration)}</span>
                  <span class="text-gray-600">|</span>
                  <span>{segmentCount} seg{segmentCount === 1 ? "" : "s"}</span>
                </div>
                {#if speakerFiles.length > 0}
                  <div class="flex flex-wrap gap-1 mt-1">
                    {#each speakerFiles as filename}
                      <span class="inline-flex items-center gap-0.5 px-1 py-0.5 bg-gray-700/50 rounded text-[9px] text-gray-500">
                        <FileAudio class="w-2.5 h-2.5" />
                        {filename}
                      </span>
                    {/each}
                  </div>
                {/if}
              </div>

              <div>
                <button
                  type="button"
                  class="p-1.5 rounded opacity-0 group-hover:opacity-100 hover:bg-gray-600 text-gray-400 hover:text-white transition-all"
                  onclick={(e) => {
                    e.stopPropagation();
                    toggleMenu(speaker.speakerId, e.currentTarget as HTMLButtonElement);
                  }}
                  aria-label="Speaker options"
                >
                  <MoreVertical class="w-4 h-4" />
                </button>
              </div>
            </div>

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
      </div>
    {/each}
  {/if}

  <!-- Ungrouped speakers -->
  {#each clusteredGroups.ungrouped as speaker (speaker.speakerId)}
    {@const isSelected = selectedSpeakerId === speaker.speakerId}
    {@const totalDuration = getTotalDuration(speaker)}
    {@const segmentCount = getSegmentCount(speaker)}
    {@const speakerFiles = files.length > 1 ? getFileNames(speaker) : []}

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

        <!-- Speaker color dot + inline editable name -->
        <div
          class="inline-flex items-center px-2 rounded-full h-8 text-sm gap-2"
          style="background-color: {speaker.color}20; color: {speaker.color}"
        >
          <span
            class="rounded-full w-3 h-3 flex-shrink-0"
            style="background-color: {speaker.color}"
          ></span>
          {#if onrename}
            <!-- svelte-ignore a11y_click_events_have_key_events -->
            <!-- svelte-ignore a11y_no_static_element_interactions -->
            <span onclick={(e) => e.stopPropagation()}>
              <SpeakerLabelEditor
                speakerId={speaker.speakerId}
                currentLabel={speaker.label}
                onsave={onrename}
              />
            </span>
          {:else}
            <span class="font-medium truncate max-w-24">{speaker.label}</span>
          {/if}
        </div>

        <!-- Stats -->
        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-3 text-xs text-gray-400">
            <span>{formatDuration(totalDuration)}</span>
            <span class="text-gray-600">|</span>
            <span>{segmentCount} segment{segmentCount === 1 ? "" : "s"}</span>
          </div>
          {#if speakerFiles.length > 0}
            <div class="flex flex-wrap gap-1 mt-1">
              {#each speakerFiles as filename}
                <span class="inline-flex items-center gap-0.5 px-1 py-0.5 bg-gray-700/50 rounded text-[9px] text-gray-500">
                  <FileAudio class="w-2.5 h-2.5" />
                  {filename}
                </span>
              {/each}
            </div>
          {/if}
        </div>

        <!-- Actions Menu -->
        <div>
          <button
            type="button"
            class="p-1.5 rounded opacity-0 group-hover:opacity-100 hover:bg-gray-600 text-gray-400 hover:text-white transition-all"
            onclick={(e) => {
              e.stopPropagation();
              toggleMenu(speaker.speakerId, e.currentTarget as HTMLButtonElement);
            }}
            aria-label="Speaker options"
          >
            <MoreVertical class="w-4 h-4" />
          </button>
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

<!-- Speaker action menu portalled to document.body to escape overflow clipping -->
{#if openMenuId}
  <div
    use:portal
    class="fixed w-40 py-1 bg-gray-800 border border-gray-700 rounded-lg shadow-xl"
    style="top: {menuPosition.top}px; left: {menuPosition.left}px; z-index: 9999"
  >
    {#if onedit}
      <button
        type="button"
        class="flex items-center gap-2 w-full px-3 py-2 text-sm text-gray-300 hover:bg-gray-700 hover:text-white"
        onclick={() => handleEdit(openMenuId!)}
      >
        <Edit2 class="w-4 h-4" />
        Rename
      </button>
    {/if}
    {#if onmerge}
      <button
        type="button"
        class="flex items-center gap-2 w-full px-3 py-2 text-sm text-gray-300 hover:bg-gray-700 hover:text-white"
        onclick={() => handleMerge(openMenuId!)}
      >
        <GitMerge class="w-4 h-4" />
        Merge with...
      </button>
    {/if}
    {#if ondelete}
      <button
        type="button"
        class="flex items-center gap-2 w-full px-3 py-2 text-sm text-red-400 hover:bg-gray-700 hover:text-red-300"
        onclick={() => handleDelete(openMenuId!)}
      >
        <Trash2 class="w-4 h-4" />
        Delete
      </button>
    {/if}
  </div>
{/if}

<svelte:window onclick={() => (openMenuId = null)} />
