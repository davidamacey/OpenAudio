<!--
  The recordings of a collection on one timeline, placed by the offsets alignment found, with
  one transport. Peaks are drawn from the server; each track streams its own audio.
-->
<script lang="ts">
  import { rangeFill } from '#lib/actions/rangeFill.js';
  import type { Peaks, Recording } from '#lib/api/models.js';
  import { audioUrl, getPeaks } from '#lib/api/recordings.js';
  import { formatTime } from '#lib/format.js';
  import { timeline, trackTime, type Track } from '#lib/multitrack.js';
  import { paletteColor } from '#lib/speakers.js';
  import Icon from '../ui/Icon.svelte';

  let { recordings, offsets }: { recordings: Recording[]; offsets: Record<string, number> } =
    $props();

  const audios: Record<string, HTMLAudioElement> = {};
  let peaks = $state<Record<string, Peaks>>({});
  let muted = $state<Record<string, boolean>>({});
  let solo = $state('');
  let at = $state(0);
  let playing = $state(false);
  let frame = 0;

  const tracks = $derived(
    recordings.map((r) => ({
      recording: r,
      offset: offsets[r.id] ?? 0,
      duration: r.duration_s ?? 0,
    }))
  );
  const span = $derived(timeline(tracks));
  const length = $derived(Math.max(0.001, span.end - span.start));
  const percent = (t: number) => ((t - span.start) / length) * 100;

  $effect(() => {
    for (const r of recordings) {
      if (peaks[r.id]) continue;
      void getPeaks(r.id).then(
        (p) => (peaks[r.id] = p),
        () => {}
      );
    }
  });

  /** One path for the whole track, at most 600 points wide. */
  function path(p: Peaks): string {
    const data = p.peaks[0] ?? [];
    const step = Math.max(1, Math.ceil(data.length / 600));
    let d = '';
    for (let i = 0; i < data.length; i += step) {
      let top = 0;
      for (let j = i; j < Math.min(data.length, i + step); j++)
        top = Math.max(top, Math.abs(data[j]));
      const x = ((i / data.length) * 1000).toFixed(1);
      d += `M${x} ${(20 - top * 19).toFixed(1)}V${(20 + top * 19).toFixed(1)}`;
    }
    return d;
  }

  /** Start, stop or nudge each element so that it matches the shared clock. */
  function sync(track: Track & { recording: Recording }) {
    const el = audios[track.recording.id];
    if (!el) return;
    el.muted = solo ? solo !== track.recording.id : !!muted[track.recording.id];
    const local = trackTime(at, track);
    if (local === null || !playing) {
      if (!el.paused) el.pause();
      if (local !== null && Math.abs(el.currentTime - local) > 0.05) el.currentTime = local;
      return;
    }
    if (Math.abs(el.currentTime - local) > 0.15) el.currentTime = local;
    if (el.paused) void el.play().catch(() => {});
  }

  const syncAll = () => tracks.forEach(sync);

  function play() {
    if (at >= span.end || at < span.start) at = span.start;
    playing = true;
    let last = performance.now();
    const tick = (now: number) => {
      at += (now - last) / 1000;
      last = now;
      if (at >= span.end) return stop();
      syncAll();
      frame = requestAnimationFrame(tick);
    };
    syncAll();
    frame = requestAnimationFrame(tick);
  }

  function stop() {
    playing = false;
    cancelAnimationFrame(frame);
    syncAll();
  }

  function seek(to: number) {
    at = Math.max(span.start, Math.min(span.end, to));
    syncAll();
  }

  function register(id: string) {
    return (node: HTMLAudioElement) => {
      audios[id] = node;
      return () => delete audios[id];
    };
  }

  $effect(() => () => cancelAnimationFrame(frame));
</script>

<section class="surface space-y-2 p-3" aria-label="Tracks on one timeline">
  <div class="flex flex-wrap items-center gap-2">
    <button
      type="button"
      class="btn btn-primary btn-icon"
      aria-label={playing ? 'Pause all tracks' : 'Play all tracks'}
      onclick={() => (playing ? stop() : play())}
    >
      <Icon name={playing ? 'pause' : 'play'} />
    </button>
    <input
      type="range"
      class="range min-w-40 flex-1"
      aria-label="Position"
      min={span.start}
      max={span.end}
      step="0.01"
      value={at}
      {@attach rangeFill(at)}
      oninput={(e) => seek(Number(e.currentTarget.value))}
    />
    <span class="text-meta tabular-nums">{formatTime(at - span.start)} / {formatTime(length)}</span>
  </div>
  {#each tracks as track, i (track.recording.id)}
    {const id = $derived(track.recording.id)}
    <div class="flex flex-wrap items-center gap-2" data-testid="track">
      <div class="flex w-44 min-w-0 items-center gap-1">
        <button
          type="button"
          class="btn-sm btn-icon"
          aria-label="Mute {track.recording.name}"
          aria-pressed={!!muted[id]}
          onclick={() => {
            muted[id] = !muted[id];
            syncAll();
          }}
        >
          <Icon name={muted[id] ? 'volume-x' : 'volume-2'} size={14} />
        </button>
        <button
          aria-label="Solo {track.recording.name}"
          type="button"
          class="btn-sm"
          aria-pressed={solo === id}
          onclick={() => {
            solo = solo === id ? '' : id;
            syncAll();
          }}
        >
          Solo
        </button>
        <a class="min-w-0 truncate text-meta" href="/r/{id}" title={track.recording.name}>
          {track.recording.name}
        </a>
      </div>
      <div class="relative h-10 min-w-40 flex-1 overflow-hidden rounded-chip bg-surface-2">
        <div
          class="absolute inset-y-0 rounded-chip border"
          style="left: {percent(track.offset)}%; width: {(track.duration / length) *
            100}%; border-color: {paletteColor(i)}"
        >
          {#if peaks[id]}
            <svg
              class="size-full"
              viewBox="0 0 1000 40"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <path d={path(peaks[id])} stroke={paletteColor(i)} stroke-width="1.2" />
            </svg>
          {/if}
        </div>
        <div
          class="pointer-events-none absolute inset-y-0 w-px bg-fg-1"
          style="left: {percent(at)}%"
        ></div>
      </div>
      <span class="w-16 text-right text-caption text-fg-3 tabular-nums">
        {track.offset >= 0 ? '+' : ''}{track.offset.toFixed(2)} s
      </span>
      <audio src={audioUrl(id)} preload="metadata" {@attach register(id)}></audio>
    </div>
  {/each}
</section>
