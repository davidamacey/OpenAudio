<script lang="ts">
  import { playbackStore } from "$lib/stores/playback.svelte";
  import EventMarker from "./EventMarker.svelte";
  import type { AudioEvent } from "$lib/types/collection";

  interface Props {
    events: AudioEvent[];
    duration: number;
    pixelsPerSecond?: number;
    height?: number;
    onEventClick?: (event: AudioEvent) => void;
  }

  let {
    events,
    duration,
    pixelsPerSecond = 100,
    height = 32,
    onEventClick,
  }: Props = $props();

  const containerWidth = $derived(duration * pixelsPerSecond);
  const currentTime = $derived(playbackStore.currentTime);

  // Model display names
  const modelNames: Record<string, string> = {
    yamnet: "YAMNet",
    beats: "BEATs",
    ast: "AST",
  };

  // Group events by model, then by event type within each model
  const eventsByModel = $derived.by(() => {
    const modelMap = new Map<string, AudioEvent[]>();
    for (const event of events) {
      const model = event.model || "unknown";
      const list = modelMap.get(model) || [];
      list.push(event);
      modelMap.set(model, list);
    }

    return Array.from(modelMap.entries()).map(([model, modelEvents]) => {
      const typeMap = new Map<string, AudioEvent[]>();
      for (const event of modelEvents) {
        const existing = typeMap.get(event.type) || [];
        existing.push(event);
        typeMap.set(event.type, existing);
      }

      return {
        model,
        displayName: modelNames[model] || model,
        types: Array.from(typeMap.entries()).map(([type, evts]) => ({
          type,
          events: evts,
        })),
        totalEvents: modelEvents.length,
      };
    });
  });

  const typeColors: Record<string, string> = {
    human: "#3b82f6",
    speech: "#3b82f6",
    music: "#8b5cf6",
    applause: "#22c55e",
    laughter: "#f59e0b",
    silence: "#6b7280",
    noise: "#ef4444",
    animal: "#14b8a6",
    other: "#9ca3af",
    default: "#9ca3af",
  };

  function getTypeColor(type: string): string {
    return typeColors[type.toLowerCase()] || typeColors.default;
  }

  function getTypeLabel(type: string): string {
    return type.charAt(0).toUpperCase() + type.slice(1);
  }
</script>

{#if events.length > 0}
  <div>
    <!-- Single "Event Detection" header -->
    <div class="flex items-center gap-2 mb-2">
      <span class="text-xs font-semibold text-gray-300 uppercase tracking-wider">
        Event Detection
      </span>
      <span class="text-[10px] text-gray-600">
        {events.length} total
      </span>
    </div>

    <!-- Model subsections -->
    <div class="space-y-2">
      {#each eventsByModel as modelGroup}
        <div>
          <!-- Model name as subtle text header -->
          <div class="flex items-center gap-1.5 mb-1 ml-1">
            <span class="text-[10px] font-medium text-gray-500 uppercase tracking-wider">
              {modelGroup.displayName}
            </span>
            <span class="text-[10px] text-gray-600">
              ({modelGroup.totalEvents})
            </span>
          </div>

          <!-- Event type rows for this model -->
          <div class="space-y-1">
            {#each modelGroup.types as group}
              <div
                class="relative bg-gray-800/30 rounded overflow-hidden"
                style="height: {height}px"
                title="{getTypeLabel(group.type)} — detected by {modelGroup.displayName}"
              >
                <!-- Type label -->
                <div
                  class="absolute left-0 top-0 bottom-0 w-24 flex items-center px-2 bg-gray-800/80 border-r border-gray-700 z-10"
                >
                  <div
                    class="w-2 h-2 rounded-full mr-2 flex-shrink-0"
                    style="background-color: {getTypeColor(group.type)}"
                  ></div>
                  <span class="text-xs text-gray-300 truncate">
                    {getTypeLabel(group.type)}
                  </span>
                  <span class="text-[10px] text-gray-600 ml-1">
                    ({group.events.length})
                  </span>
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
          </div>
        </div>
      {/each}
    </div>
  </div>
{:else}
  <div class="py-6 text-center text-gray-500 bg-gray-800/30 rounded">
    <p class="text-sm">No events detected</p>
    <p class="text-xs mt-1">Run event detection to identify audio events</p>
  </div>
{/if}
