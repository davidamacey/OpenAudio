<!--
  Pitch (a line) and the first three formants (dots) drawn over the spectrogram, on its own
  frequency scale. The times come from `/measure`.
-->
<script lang="ts">
  import type { Measurement } from '#lib/api/models.js';
  import { hzToY, trackPath, type Scale } from '#lib/workbench/measure.js';
  import type { Region } from '#lib/workbench/region.js';
  import { TRACKS } from '#lib/voice.js';

  let {
    measurement,
    range,
    scale,
    height,
  }: {
    measurement: Measurement;
    /** The stretch the picture shows; the measured one may be shorter. */
    range: Region;
    scale: Scale;
    height: number;
  } = $props();

  const span = $derived(Math.max(0.001, range.end - range.start));
  const y = $derived((hz: number) => hzToY(hz, scale, height));
  const tracks = $derived(
    TRACKS.map((track) => ({
      ...track,
      path: trackPath(
        track.key === 'f0' ? measurement.pitch_hz : measurement.formants_hz[track.key],
        measurement.step_s,
        y,
        track.key !== 'f0'
      ),
    }))
  );
</script>

<svg
  class="pointer-events-none absolute inset-0 size-full"
  viewBox="0 0 {span} {height}"
  preserveAspectRatio="none"
  aria-hidden="true"
  data-testid="pitch-overlay"
>
  <g transform="translate({measurement.start_s - range.start} 0)">
    {#each tracks as track (track.key)}
      <path
        d={track.path}
        class={track.color}
        data-track={track.key}
        fill="none"
        stroke="currentColor"
        stroke-width={track.key === 'f0' ? 2 : 3}
        stroke-linecap="round"
        stroke-linejoin="round"
        vector-effect="non-scaling-stroke"
      />
    {/each}
  </g>
</svg>
