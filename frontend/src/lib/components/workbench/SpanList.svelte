<!-- The places where the sound is: add one from the waveform or by its times, play it, take it out. -->
<script lang="ts">
  import { announce } from '#lib/announce.svelte.js';
  import { formatTimestamp } from '#lib/format.js';
  import type { Player } from '#lib/workbench/player.svelte.js';
  import type { Region } from '#lib/workbench/region.js';
  import { addSpan, readRange } from '#lib/workbench/spans.js';
  import Icon from '../ui/Icon.svelte';
  import RangeFields from './RangeFields.svelte';

  let { spans = $bindable(), player }: { spans: Region[]; player: Player } = $props();
  const uid = $props.id();

  let from = $state('');
  let to = $state('');
  let problem = $state('');
  let heading = $state<HTMLElement>();

  const words = (r: Region) => `${formatTimestamp(r.start)} to ${formatTimestamp(r.end)}`;

  function add(span: Region | string): boolean {
    if (typeof span === 'string') {
      problem = span;
      return false;
    }
    ({ spans, problem } = addSpan(spans, span));
    if (!problem) announce(`Marked ${words(span)}`);
    return !problem;
  }

  function addPicked() {
    // It is a place now, and no longer a range to do something else with.
    if (player.region && add(player.region)) player.region = null;
  }

  function addTyped() {
    if (add(readRange(from, to, player.duration))) from = to = '';
  }

  function remove(span: Region) {
    spans = spans.filter((s) => s !== span);
    announce(`Removed ${words(span)}`);
    // The button that had the focus is gone.
    heading?.focus();
  }
</script>

<div class="space-y-2" role="group" aria-labelledby="{uid}-name" data-testid="spans">
  <p bind:this={heading} id="{uid}-name" tabindex="-1" class="label">
    The sound is here (optional, helps)
  </p>
  {#if spans.length}
    <ul class="space-y-1">
      {#each spans as span (span.start)}
        <li class="flex items-center gap-1 rounded-control border border-line px-2 py-1">
          <span class="grow text-body tabular-nums">{words(span)}</span>
          <button
            type="button"
            class="btn-sm btn-ghost btn-icon"
            aria-label="Play {words(span)}"
            aria-disabled={!player.ready}
            onclick={() => player.playRange(span)}
          >
            <Icon name="play" size={14} />
          </button>
          <button
            type="button"
            class="btn-sm btn-ghost btn-icon"
            aria-label="Remove {words(span)}"
            onclick={() => remove(span)}
          >
            <Icon name="x" size={14} />
          </button>
        </li>
      {/each}
    </ul>
  {/if}
  {#if player.region}
    <button type="button" class="btn-sm" onclick={addPicked}>
      <Icon name="crosshair" size={14} /> Mark {words(player.region)}
    </button>
  {:else}
    <p class="text-meta text-fg-3">
      Drag over the sound on the waveform and mark it, or type its times.
    </p>
  {/if}
  <!-- Enter here adds the place; it does not start the extraction. -->
  <div
    class="flex items-end gap-2"
    role="presentation"
    onkeydown={(e) => {
      if (e.key !== 'Enter' || !(e.target instanceof HTMLInputElement)) return;
      e.preventDefault();
      addTyped();
    }}
  >
    <RangeFields
      bind:from
      bind:to
      name="the sound"
      describedby={problem ? `${uid}-problem` : undefined}
    />
    <button type="button" class="btn mb-1" onclick={addTyped}>
      <Icon name="plus" /> Mark
    </button>
  </div>
  {#if problem}
    <p id="{uid}-problem" class="text-meta text-danger-text" role="alert">{problem}</p>
  {/if}
</div>
