<!-- Play, move, zoom and the spectrogram toggle. Every waveform action here has a key. -->
<script lang="ts">
  import { rangeFill } from '#lib/actions/rangeFill.js';
  import { formatTimestamp } from '#lib/format.js';
  import type { Player } from '#lib/workbench/player.svelte.js';
  import Icon from '../ui/Icon.svelte';

  let {
    player,
    spectrogram,
    onspectrogram,
  }: { player: Player; spectrogram: boolean; onspectrogram: () => void } = $props();
  let zoom = $state(0);
</script>

<div class="flex flex-wrap items-center gap-2" role="group" aria-label="Playback">
  <button
    type="button"
    class="btn btn-icon"
    aria-label="Back 5 seconds"
    disabled={!player.ready}
    onclick={() => player.seek(player.time - 5)}
  >
    <Icon name="skip-back" />
  </button>
  <button
    type="button"
    class="btn btn-icon"
    aria-label={player.playing ? 'Pause' : 'Play'}
    disabled={!player.ready}
    onclick={() => player.playPause()}
  >
    <Icon name={player.playing ? 'pause' : 'play'} />
  </button>
  <button
    type="button"
    class="btn btn-icon"
    aria-label="Forward 5 seconds"
    disabled={!player.ready}
    onclick={() => player.seek(player.time + 5)}
  >
    <Icon name="skip-forward" />
  </button>
  <span class="text-control tabular-nums" data-testid="playhead">
    {formatTimestamp(player.time)}
    <span class="text-fg-3">/ {formatTimestamp(player.duration)}</span>
  </span>
  <span class="grow"></span>
  <button
    type="button"
    class="btn"
    aria-pressed={spectrogram}
    disabled={!player.ready}
    onclick={onspectrogram}
  >
    <Icon name="audio-waveform" /> Spectrogram
  </button>
  <label class="flex items-center gap-2 text-meta text-fg-2">
    <Icon name="zoom-in" size={14} />
    <span class="sr-only">Zoom</span>
    <input
      type="range"
      class="range w-32"
      min="0"
      max="400"
      step="5"
      bind:value={zoom}
      {@attach rangeFill(zoom)}
      disabled={!player.ready}
      oninput={() => player.zoom(zoom)}
    />
  </label>
</div>
