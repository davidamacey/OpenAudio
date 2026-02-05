<script lang="ts">
  import { playbackStore } from "$lib/stores/playback";
  import EventMarker from "./EventMarker.svelte";
  import type { AudioEvent } from "$lib/types/collection";

  interface Props {
    events: AudioEvent[];
    duration: number;
    pixelsPerSecond?: number;
    height?: number;
    groupByType?: boolean;
    onEventClick?: (event: AudioEvent) => void;
  }

  let {
    events,
    duration,
    pixelsPerSecond = 100,
    height = 32,
    groupByType = true,
    onEventClick,
  }: Props = $props();

  const containerWidth = $derived(duration * pixelsPerSecond);
  const currentTime = $derived(playbackStore.currentTime);

  const eventTypes = $derived(() => {
    if (!groupByType) return [{ type: "all", events }];

    const typeMap = new Map<string, AudioEvent[]>();
    events.forEach((event) => {
      const existing = typeMap.get(event.type) || [];
      existing.push(event);
      typeMap.set(event.type, existing);
    });

    return Array.from(typeMap.entries()).map(([type, events]) => ({
      type,
      events,
    }));
  });

  const typeColors: Record<string, string> = {
    speech: "#3b82f6",
    music: "#8b5cf6",
    applause: "#22c55e",
    laughter: "#f59e0b",
    silence: "#6b7280",
    noise: "#ef4444",
    door: "#14b8a6",
    footsteps: "#f97316",
    typing: "#06b6d4",
    phone: "#ec4899",
    default: "#9ca3af",
  };

  function getTypeColor(type: string): string {
    return typeColors[type.toLowerCase()] || typeColors.default;
  }

  function getTypeLabel(type: string): string {
    return type.charAt(0).toUpperCase() + type.slice(1);
  }
</script>

<div class="space-y-1">
  {#if groupByType}
    {#each eventTypes() as group}
      <div
        class="relative bg-gray-800/30 rounded overflow-hidden"
        style="height: {height}px"
      >
        <!-- Type label -->
        <div
          class="absolute left-0 top-0 bottom-0 w-24 flex items-center px-2 bg-gray-800/80 border-r border-gray-700 z-10"
        >
          <div
            class="w-2 h-2 rounded-full mr-2"
            style="background-color: {getTypeColor(group.type)}"
          ></div>
          <span class="text-xs text-gray-300 truncate"
            >{getTypeLabel(group.type)}</span
          >
        </div>

        <!-- Events container -->
        <div class="ml-24 relative h-full" style="width: {containerWidth}px">
          {#each group.events as event (event.id)}
            <EventMarker
              {event}
              {pixelsPerSecond}
              {height}
              color={getTypeColor(event.type)}
              onclick={onEventClick}
            />
          {/each}

          <!-- Playhead -->
          <div
            class="absolute top-0 bottom-0 w-0.5 bg-amber-500 pointer-events-none z-20"
            style="left: {currentTime * pixelsPerSecond}px"
          ></div>
        </div>
      </div>
    {/each}
  {:else}
    <div
      class="relative bg-gray-800/30 rounded overflow-hidden"
      style="height: {height}px"
    >
      <div class="relative h-full" style="width: {containerWidth}px">
        {#each events as event (event.id)}
          <EventMarker
            {event}
            {pixelsPerSecond}
            {height}
            color={getTypeColor(event.type)}
            onclick={onEventClick}
          />
        {/each}

        <!-- Playhead -->
        <div
          class="absolute top-0 bottom-0 w-0.5 bg-amber-500 pointer-events-none z-20"
          style="left: {currentTime * pixelsPerSecond}px"
        ></div>
      </div>
    </div>
  {/if}

  {#if events.length === 0}
    <div class="py-6 text-center text-gray-500 bg-gray-800/30 rounded">
      <p class="text-sm">No events detected</p>
      <p class="text-xs mt-1">Run event detection to identify audio events</p>
    </div>
  {/if}
</div>

<!-- Legend -->
{#if events.length > 0 && groupByType}
  <div class="flex flex-wrap gap-3 mt-3 pt-3 border-t border-gray-800">
    {#each Object.entries(typeColors).filter(([type]) => type !== "default") as [type, color]}
      {@const count = events.filter(
        (e) => e.type.toLowerCase() === type,
      ).length}
      {#if count > 0}
        <div class="flex items-center gap-1.5 text-xs text-gray-400">
          <div
            class="w-2 h-2 rounded-full"
            style="background-color: {color}"
          ></div>
          <span>{getTypeLabel(type)}</span>
          <span class="text-gray-600">({count})</span>
        </div>
      {/if}
    {/each}
  </div>
{/if}
