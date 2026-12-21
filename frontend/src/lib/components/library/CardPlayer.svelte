<!--
  A play button and seek bar for a card. Lighter than the waveform player: nothing is decoded until
  it plays, so a page of cards stays quick.
-->
<script lang="ts">
  import { rangeFill } from '#lib/actions/rangeFill.js';
  import { formatTime } from '#lib/format.js';
  import Icon from '../ui/Icon.svelte';

  let { src, label, seconds = 0 }: { src: string; label: string; seconds?: number } = $props();

  let paused = $state(true);
  let time = $state(0);
  let duration = $state(0);
  // The server's length until the browser has its own.
  const length = $derived(Number.isFinite(duration) && duration > 0 ? duration : seconds);
</script>

<div class="flex items-center gap-2">
  <audio
    {src}
    preload="metadata"
    aria-label="Audio: {label}"
    bind:paused
    bind:currentTime={time}
    bind:duration
  ></audio>
  <button
    type="button"
    class="btn-sm btn-icon"
    aria-label="{paused ? 'Play' : 'Pause'} {label}"
    onclick={() => (paused = !paused)}
  >
    <Icon name={paused ? 'play' : 'pause'} />
  </button>
  <input
    type="range"
    class="range min-w-0 flex-1"
    min="0"
    max={length}
    step="0.01"
    defaultValue={0}
    bind:value={time}
    {@attach rangeFill(time)}
    aria-label="Position in {label}"
    aria-valuetext="{formatTime(time)} of {formatTime(length)}"
  />
  <span class="text-meta text-fg-3 tabular-nums">{formatTime(time)}</span>
</div>
