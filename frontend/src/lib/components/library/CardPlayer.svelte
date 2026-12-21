<!--
  A play button and seek bar for a card. Lighter than the waveform player: nothing is decoded until
  it plays, so a page of cards stays quick.
-->
<script lang="ts">
  import { rangeFill } from '#lib/actions/rangeFill.js';
  import { formatTime } from '#lib/format.js';
  import Icon from '../ui/Icon.svelte';

  let { src, label }: { src: string; label: string } = $props();

  let paused = $state(true);
  let time = $state(0);
  let duration = $state(0);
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
    max={duration || 0}
    step="0.01"
    bind:value={time}
    {@attach rangeFill(time)}
    aria-label="Position in {label}"
    aria-valuetext="{formatTime(time)} of {formatTime(duration || 0)}"
  />
  <span class="text-meta text-fg-3 tabular-nums">{formatTime(time)}</span>
</div>
