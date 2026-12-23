<!--
  A spectrogram of the picked range, else of the shown window, with the voice tracks on top. A second
  wavesurfer draws it from `/excerpt`, with its official Spectrogram plugin.
  https://wavesurfer.xyz/docs/classes/plugins_spectrogram.SpectrogramPlugin
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import WaveSurfer from 'wavesurfer.js';
  import SpectrogramPlugin from 'wavesurfer.js/plugins/spectrogram';
  import { errorText } from '#lib/api/client.js';
  import type { Measure } from '#lib/api/models.js';
  import { excerptUrl, getMeasure } from '#lib/api/recordings.js';
  import { formatTimestamp } from '#lib/format.js';
  import { limitsStore } from '#lib/stores/limits.svelte.js';
  import { TRACKS } from '#lib/voice.js';
  import {
    FREQUENCY_TICKS,
    hzToY,
    MAX_HZ,
    spectrogramRange,
    type Scale,
  } from '#lib/workbench/measure.js';
  import type { Player } from '#lib/workbench/player.svelte.js';
  import { MIN_REGION_S, toMs, type Region } from '#lib/workbench/region.js';
  import ErrorState from '../ui/ErrorState.svelte';
  import Segmented from '../ui/Segmented.svelte';
  import PitchOverlay from './PitchOverlay.svelte';

  let { player, recordingId }: { player: Player; recordingId: string } = $props();

  const HEIGHT = 240;
  const { max_excerpt_s: maxExcerptS, max_measure_s: maxMeasureS } = limitsStore.current;
  /** Waits for a drag, scroll or zoom to settle before fetching. */
  const SETTLE_MS = 350;

  let scale = $state<Scale>('mel');
  let shown = $state.raw<Region | null>(null);
  let drawn = $state(false);
  let failed = $state('');
  let attempt = $state(0);
  let measurement = $state.raw<Measure | null>(null);
  let measureProblem = $state('');

  // True only while playback has run past the picture, so it moves on without refetching all along.
  const outside = $derived(
    !player.region && !!shown && (player.time < shown.start || player.time > shown.end)
  );

  $effect(() => {
    const region = player.region;
    const view = player.view;
    if (!player.ready) return;
    void outside;
    const timer = setTimeout(
      () => {
        const next = spectrogramRange(region, view, player.time, maxExcerptS);
        const range = { start: toMs(next.start), end: toMs(next.end) };
        if (range.end - range.start < MIN_REGION_S) return;
        if (range.start !== shown?.start || range.end !== shown?.end) shown = range;
      },
      untrack(() => (shown ? SETTLE_MS : 0))
    );
    return () => clearTimeout(timer);
  });

  const span = $derived(shown ? shown.end - shown.start : 0);
  const measurable = $derived(!!shown && span <= maxMeasureS);
  const head = $derived(shown && span ? (player.time - shown.start) / span : -1);

  $effect(() => {
    const range = shown;
    measurement = null;
    measureProblem = '';
    if (!range || !measurable) return;
    let stale = false;
    getMeasure(recordingId, range).then(
      (result) => !stale && (measurement = result),
      (err) => !stale && (measureProblem = errorText(err))
    );
    return () => (stale = true);
  });

  function picture(url: string, frequencyScale: Scale) {
    return (node: HTMLElement) =>
      untrack(() => {
        drawn = false;
        failed = '';
        const plugin = SpectrogramPlugin.create({
          height: HEIGHT,
          scale: frequencyScale,
          frequencyMin: 0,
          frequencyMax: MAX_HZ,
          fftSamples: 1024,
          colorMap: 'roseus',
          useWebWorker: true,
        });
        const ws = WaveSurfer.create({
          container: node,
          url,
          // Only the spectrogram is drawn here; the waveform is above.
          height: 0,
          // Twice the top frequency shown.
          sampleRate: MAX_HZ * 2,
          interact: false,
          hideScrollbar: true,
          cursorWidth: 0,
          plugins: [plugin],
        });
        plugin.on('ready', () => (drawn = true));
        plugin.on('error', (err) => (failed = err.message));
        ws.on('error', (err) => (failed = err.message));
        return () => ws.destroy();
      });
  }

  const tickLabel = (hz: number) => (hz >= 1000 ? `${hz / 1000} kHz` : `${hz} Hz`);
  /** Centred on its frequency, but never cut off at an edge. */
  const tickTop = (hz: number) => Math.min(HEIGHT - 16, Math.max(0, hzToY(hz, scale, HEIGHT) - 8));

  function seek(e: MouseEvent) {
    if (!shown) return;
    const box = (e.currentTarget as Element).getBoundingClientRect();
    player.seek(shown.start + ((e.clientX - box.left) / box.width) * span);
  }
</script>

<section class="space-y-2" aria-label="Spectrogram">
  <div class="flex flex-wrap items-center gap-2">
    <p class="text-meta text-fg-2">
      Spectrogram{shown ? `, ${formatTimestamp(shown.start)} to ${formatTimestamp(shown.end)}` : ''}
    </p>
    <span class="grow"></span>
    <Segmented
      label="Frequency scale"
      options={[
        { value: 'mel', label: 'Mel' },
        { value: 'linear', label: 'Linear' },
      ]}
      value={scale}
      onchange={(v) => (scale = v as Scale)}
    />
  </div>

  {#if failed}
    <ErrorState message="The spectrogram could not be drawn: {failed}" onretry={() => attempt++} />
  {/if}
  <div class="flex gap-1 {failed ? 'hidden' : ''}">
    <div class="relative w-10 shrink-0" style="height: {HEIGHT}px" data-testid="frequency-axis">
      {#each FREQUENCY_TICKS[scale] as hz (hz)}
        <span
          class="absolute right-0 text-caption whitespace-nowrap text-fg-3 tabular-nums"
          style="top: {tickTop(hz)}px"
        >
          {tickLabel(hz)}
        </span>
      {/each}
    </div>
    <div
      class="relative isolate min-w-0 flex-1 overflow-hidden rounded-control bg-surface-2"
      style="height: {HEIGHT}px"
      data-testid="spectrogram"
      data-drawn={drawn}
    >
      {#if shown}
        {#key `${shown.start}-${shown.end}-${scale}-${attempt}`}
          <div {@attach picture(excerptUrl(recordingId, shown), scale)}></div>
        {/key}
      {/if}
      {#if !drawn}
        <div
          class="absolute inset-0 animate-pulse bg-surface-2"
          role="status"
          aria-label="Loading spectrogram"
        ></div>
      {:else if shown}
        <!-- A click seeks, as on the lanes; the keys and the waveform do the same. -->
        <div role="presentation" class="absolute inset-0 z-20 cursor-pointer" onclick={seek}>
          {#if measurement}
            <PitchOverlay {measurement} range={shown} {scale} height={HEIGHT} />
          {/if}
          {#if head >= 0 && head <= 1}
            <div
              class="pointer-events-none absolute inset-y-0 w-px bg-fg-1"
              style="left: {head * 100}%"
            ></div>
          {/if}
        </div>
      {/if}
    </div>
  </div>

  <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-caption text-fg-3">
    {#if measurement}
      {#each TRACKS as track (track.key)}
        <span class="inline-flex items-center gap-1">
          <span class="h-0.5 w-3 rounded-full bg-current {track.color}" aria-hidden="true"></span>
          {track.label}
        </span>
      {/each}
    {:else if measureProblem}
      <span class="text-danger-text" role="alert">Pitch and formants: {measureProblem}</span>
    {:else if measurable}
      <span>Measuring pitch and formants</span>
    {:else if shown}
      <span>Pick {maxMeasureS} seconds or less to draw pitch and formants.</span>
    {/if}
    {#if !player.region && player.view.end - player.view.start > maxExcerptS}
      <span>Two minutes are shown. Zoom in or pick a range for more detail.</span>
    {/if}
  </div>
</section>
