<!-- One stretch of another recording: hear it here, or open it at that moment. -->
<script lang="ts">
  import { formatTime } from '#lib/format.js';
  import { excerptPlayer } from '#lib/stores/excerpt.svelte.js';
  import Icon from '../ui/Icon.svelte';

  let {
    recordingId,
    name,
    start,
    end,
  }: { recordingId: string; name: string; start: number; end: number } = $props();

  const range = $derived({ start, end });
  const playing = $derived(excerptPlayer.is(recordingId, range));
  const times = $derived(`${formatTime(start)} to ${formatTime(end)}`);
</script>

<span class="inline-flex items-center gap-1" data-testid="range-chip">
  <button
    type="button"
    class="btn-sm btn-icon"
    aria-label="{playing ? 'Stop' : 'Play'} {name}, {times}"
    aria-pressed={playing}
    onclick={() => excerptPlayer.toggle(recordingId, range)}
  >
    <Icon name={playing ? 'pause' : 'play'} size={14} />
  </button>
  <a
    class="btn-sm tabular-nums"
    href="/r/{recordingId}?t={start}"
    aria-label="Open {name} at {formatTime(start)}"
  >
    {times}
  </a>
</span>
