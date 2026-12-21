<!-- One recording that matched, with the stretches that did. -->
<script lang="ts">
  import type { SearchItem } from '#lib/api/models.js';
  import { formatTime } from '#lib/format.js';
  import RangeChip from './RangeChip.svelte';

  let { item }: { item: SearchItem } = $props();
</script>

<article class="surface flex flex-col gap-2 p-3" data-testid="search-result">
  <div class="flex items-start gap-2">
    <h2 class="min-w-0 flex-1 text-title font-semibold">
      <a
        class="block truncate hover:text-accent"
        href="/r/{item.recording.id}?t={item.ranges[0]?.start_s ?? 0}"
        title={item.recording.name}
      >
        {item.recording.name}
      </a>
    </h2>
    <span class="chip tabular-nums" title="How close the sound is; higher is closer">
      {item.score.toFixed(2)}
    </span>
  </div>
  {#if item.recording.duration_s != null}
    <p class="text-meta text-fg-3">{formatTime(item.recording.duration_s)} long</p>
  {/if}
  <div class="flex flex-wrap gap-2">
    {#each item.ranges as range (range.start_s)}
      <RangeChip
        recordingId={item.recording.id}
        name={item.recording.name}
        start={range.start_s}
        end={range.end_s}
      />
    {/each}
  </div>
</article>
