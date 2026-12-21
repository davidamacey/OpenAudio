<!-- The picked range and what can be done with it. -->
<script lang="ts">
  import { formatTimestamp } from '#lib/format.js';
  import type { Player } from '#lib/workbench/player.svelte.js';
  import Icon from '../ui/Icon.svelte';
  import Kbd from '../ui/Kbd.svelte';

  let {
    player,
    onlabel,
    onextract,
    onredact,
    onexport,
    onsimilar,
  }: {
    player: Player;
    onlabel: () => void;
    onextract: () => void;
    onredact: () => void;
    onexport: () => void;
    onsimilar: () => void;
  } = $props();
</script>

<div
  class="flex min-h-12 flex-wrap items-center gap-2 rounded-control border px-2 py-1.5 {player.region
    ? 'border-accent-line bg-accent-soft'
    : 'border-line'}"
  role="group"
  aria-label="Selected range"
>
  {#if player.region}
    <div class="flex w-full items-center justify-between gap-2">
      <span class="px-1 text-control tabular-nums" data-testid="range">
        {formatTimestamp(player.region.start)} to {formatTimestamp(player.region.end)}
      </span>
      <button
        type="button"
        class="btn-sm btn-ghost btn-icon"
        aria-label="Clear the range"
        onclick={() => (player.region = null)}
      >
        <Icon name="x" size={14} />
      </button>
    </div>
    <button
      type="button"
      class="btn-sm"
      onclick={() => player.region && player.playRange(player.region)}
    >
      <Icon name="play" size={14} /> Play
    </button>
    <button type="button" class="btn-sm btn-primary" onclick={onlabel}>
      <Icon name="tag" size={14} /> Add label <Kbd combo="l" />
    </button>
    <button type="button" class="btn-sm" onclick={onextract}>
      <Icon name="audio-lines" size={14} /> Extract
    </button>
    <button type="button" class="btn-sm" onclick={onredact}>
      <Icon name="volume-x" size={14} /> Mute or bleep
    </button>
    <button type="button" class="btn-sm" onclick={onsimilar}>
      <Icon name="search" size={14} /> Find similar
    </button>
    <button type="button" class="btn-sm" onclick={onexport}>
      <Icon name="download" size={14} /> Export
    </button>
  {:else}
    <p class="px-1 text-meta text-fg-3">
      Drag on the waveform or a lane to pick a range, or press <Kbd combo="[" /> and <Kbd
        combo="]"
      />
      at the playhead.
    </p>
  {/if}
</div>
