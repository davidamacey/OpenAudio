<!--
  Waveforms of the same moment. Only one is heard at a time; switching keeps the position and, when
  playing, keeps playing without a gap. Every file is streamed.
-->
<script lang="ts">
  import WaveSurfer from 'wavesurfer.js';
  import { untrack } from 'svelte';
  import { SvelteMap } from 'svelte/reactivity';
  import { rangeFill } from '#lib/actions/rangeFill.js';
  import type { Peaks, Recording } from '#lib/api/models.js';
  import { audioUrl, getPeaks } from '#lib/api/recordings.js';
  import { formatTime } from '#lib/format.js';
  import { Comparison, levelOf, turnDown, volumeOf } from '#lib/workbench/compare.js';
  import Icon from '../ui/Icon.svelte';
  import Segmented from '../ui/Segmented.svelte';

  interface Source {
    recording: Recording;
    label: string;
    /** Where the compared stretch starts in this recording, in seconds. */
    offset?: number;
  }

  let {
    sources,
    level = false,
  }: {
    /** The original first, then what was made from it; the first of those is heard first. */
    sources: Source[];
    /** Start with all of them turned to the same loudness. */
    level?: boolean;
  } = $props();

  const COLORS = ['--color-fg-2', '--color-success', '--color-accent'];

  let active = $state(untrack(() => sources[1].recording.id));
  const comparison = new Comparison(untrack(() => active));
  const players = new SvelteMap<string, WaveSurfer>();
  const levels = new SvelteMap<string, Peaks>();
  let failed = $state(false);
  let playing = $state(false);
  let time = $state(0);
  let length = $state(0);
  let same = $state(untrack(() => level));

  const ready = $derived(sources.every((s) => players.has(s.recording.id)));
  const offsetOf = (s: Source) => s.offset ?? 0;
  // Known only when every waveform is: one alone says nothing about the others.
  const down = $derived(
    same && sources.every((s) => levels.has(s.recording.id)) && length
      ? turnDown(
          Object.fromEntries(
            sources.map((s) => [
              s.recording.id,
              levelOf(levels.get(s.recording.id)!, offsetOf(s), length),
            ])
          )
        )
      : {}
  );
  const turned = $derived(
    sources
      .map((s) => [s.label, Math.round(down[s.recording.id] ?? 0)] as const)
      .filter(([, by]) => by > 0)
      .map(([label, by]) => `${label} by ${by} dB`)
      .join(', ')
  );

  $effect(() => {
    for (const id of players.keys()) comparison.setVolume(id, volumeOf(down[id] ?? 0));
  });

  function choose(id: string) {
    comparison.choose(id);
    active = id;
  }

  function seek(to: number) {
    comparison.seek(to);
    time = comparison.time;
  }

  function waveform(source: Source, index: number) {
    const { id } = source.recording;
    return (node: HTMLElement) =>
      untrack(() => {
        let gone = false;
        let ws: WaveSurfer | undefined;
        const color = (name: string) => getComputedStyle(node).getPropertyValue(name);
        void getPeaks(id)
          .catch(() => undefined)
          .then((peaks) => {
            if (gone) return;
            if (peaks) levels.set(id, peaks);
            const player = (ws = WaveSurfer.create({
              container: node,
              url: audioUrl(id),
              peaks: peaks?.peaks,
              duration: peaks?.duration_s,
              height: 56,
              normalize: true,
              waveColor: color('--color-field-line'),
              progressColor: color(COLORS[index % COLORS.length]),
              cursorColor: color('--color-fg-1'),
            }));
            player.on('ready', () => {
              comparison.add(id, player, offsetOf(source));
              players.set(id, player);
              length = comparison.length;
            });
            player.on('error', () => (failed = true));
            player.on('play', () => active === id && (playing = true));
            player.on('pause', () => active === id && (playing = false));
            player.on('finish', () => comparison.pause());
            player.on('timeupdate', () => {
              if (active !== id) return;
              comparison.tick();
              time = comparison.time;
            });
            // A click on a waveform listens to it from there.
            player.on('interaction', (t) => {
              if (!ready) return;
              choose(id);
              seek(t - offsetOf(source));
            });
          });
        return () => {
          gone = true;
          comparison.remove(id);
          players.delete(id);
          ws?.destroy();
        };
      });
  }
</script>

<div class="space-y-2" data-testid="ab-compare">
  <div class="flex flex-wrap items-center gap-2">
    <button
      type="button"
      class="btn btn-icon"
      aria-label={playing ? 'Pause the comparison' : 'Play the comparison'}
      disabled={!ready}
      onclick={() => comparison.playPause()}
    >
      <Icon name={playing ? 'pause' : 'play'} />
    </button>
    <Segmented
      label="Listen to"
      options={sources.map((s) => ({ value: s.recording.id, label: s.label, disabled: !ready }))}
      value={active}
      onchange={choose}
    />
  </div>
  <div class="flex items-center gap-2">
    <input
      class="range"
      type="range"
      min="0"
      max={length || 1}
      step="0.1"
      value={time}
      disabled={!ready}
      aria-label="Position in the comparison"
      aria-valuetext="{formatTime(time)} of {formatTime(length)}"
      oninput={(e) => seek(e.currentTarget.valueAsNumber)}
      {@attach rangeFill(time)}
    />
    <span class="shrink-0 text-meta text-fg-3 tabular-nums">
      {formatTime(time)} / {formatTime(length)}
    </span>
  </div>
  {#if failed}
    <p class="text-meta text-danger-text" role="alert">
      One of these could not be loaded, so they cannot be compared. Reload the page to try again.
    </p>
  {/if}
  {#each sources as source, index (source.recording.id)}
    {const on = $derived(active === source.recording.id)}
    <div
      class="rounded-control border p-1 {on ? 'border-accent-line bg-surface-2' : 'border-line'}"
    >
      <p class="px-1 text-caption {on ? 'text-fg-1' : 'text-fg-3'}">
        {source.label}{on ? ', you hear this one' : ''}
      </p>
      <div
        aria-label="Waveform of {source.label}"
        role="group"
        {@attach waveform(source, index)}
      ></div>
    </div>
  {/each}
  <label class="flex items-center gap-2 text-body">
    <input type="checkbox" bind:checked={same} />
    Play all at about the same loudness
  </label>
  {#if same && ready}
    <p class="text-meta text-fg-3">
      {turned ? `Turned down here: ${turned}. ` : 'They are about as loud as each other. '}The files
      are not changed.
    </p>
  {/if}
</div>
