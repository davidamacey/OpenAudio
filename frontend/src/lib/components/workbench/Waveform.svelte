<!--
  The waveform, drawn from server peaks and streamed over HTTP ranges, with wavesurfer 8's
  official Timeline, Regions, Zoom, Minimap and Hover plugins. https://wavesurfer.xyz/docs/
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import WaveSurfer from 'wavesurfer.js';
  import HoverPlugin from 'wavesurfer.js/plugins/hover';
  import MinimapPlugin from 'wavesurfer.js/plugins/minimap';
  import RegionsPlugin from 'wavesurfer.js/plugins/regions';
  import TimelinePlugin from 'wavesurfer.js/plugins/timeline';
  import ZoomPlugin from 'wavesurfer.js/plugins/zoom';
  import type { Peaks } from '#lib/api/models.js';
  import { audioUrl, getPeaks } from '#lib/api/recordings.js';
  import { formatTime } from '#lib/format.js';
  import type { Player } from '#lib/workbench/player.svelte.js';
  import type { Region } from '#lib/workbench/region.js';

  let {
    player,
    recordingId,
    selected,
    marks = [],
    onselectedchange,
  }: {
    player: Player;
    recordingId: string;
    /** The label being edited, drawn with drag handles. */
    selected?: Region | null;
    /** Places to show and not to drag: where a described sound is. */
    marks?: Region[];
    onselectedchange: (bounds: Region) => void;
  } = $props();

  // undefined while the peaks load; null when the server has none, so the browser decodes.
  let peaks = $state.raw<Peaks | null | undefined>(undefined);
  let regions = $state.raw<ReturnType<typeof RegionsPlugin.create> | null>(null);

  $effect(() => {
    const id = recordingId;
    peaks = undefined;
    getPeaks(id).then(
      (p) => (peaks = p),
      () => (peaks = null)
    );
  });

  const RANGE = 'range';
  const SELECTED = 'selected';
  const MARK = 'mark-';

  function mount(node: HTMLElement) {
    const data = peaks;
    const url = audioUrl(recordingId);
    return untrack(() => {
      player.failed = '';
      const color = (name: string) => getComputedStyle(node).getPropertyValue(name);
      const plugin = RegionsPlugin.create();
      const ws = WaveSurfer.create({
        container: node,
        url,
        peaks: data?.peaks,
        duration: data?.duration_s,
        height: 128,
        normalize: true,
        waveColor: color('--color-field-line'),
        progressColor: color('--color-accent'),
        cursorColor: color('--color-fg-1'),
        plugins: [
          plugin,
          TimelinePlugin.create({ insertPosition: 'beforebegin', formatTimeCallback: formatTime }),
          HoverPlugin.create({ labelBackground: color('--color-surface-3') }),
          ZoomPlugin.create({ maxZoom: 600 }),
          MinimapPlugin.create({
            height: 24,
            waveColor: color('--color-line-strong'),
            progressColor: color('--color-accent'),
          }),
        ],
      });

      const view = () => {
        const full = ws.getWrapper().clientWidth;
        const total = ws.getDuration();
        if (!full || !total) return;
        const start = (ws.getScroll() / full) * total;
        player.view = { start, end: Math.min(total, start + (ws.getWidth() / full) * total) };
      };
      ws.on('ready', () => {
        player.duration = ws.getDuration();
        player.view = { start: 0, end: player.duration };
        player.ready = true;
        regions = plugin;
        view();
      });
      const detach = player.attach({
        setTime: (t) => ws.setTime(t),
        play: (start, end) => void ws.play(start, end).catch(() => {}),
        pause: () => ws.pause(),
        zoom: (px) => ws.zoom(px),
      });
      ws.on('play', () => (player.playing = true));
      ws.on('pause', () => (player.playing = false));
      ws.on('finish', () => (player.playing = false));
      ws.on('timeupdate', (t) => (player.time = t));
      ws.on('scroll', (start, end) => (player.view = { start, end }));
      ws.on('zoom', view);
      ws.on('redrawcomplete', view);
      ws.on('error', (err) => (player.failed = err.message));

      // A drag on the waveform picks the range; the effect below redraws it as our own.
      plugin.enableDragSelection({ color: color('--color-accent-soft') });
      plugin.on('region-created', (region) => {
        if (region.id === RANGE || region.id === SELECTED || region.id.startsWith(MARK)) return;
        player.region = { start: region.start, end: region.end };
        region.remove();
      });
      plugin.on('region-updated', (region) => {
        const bounds = { start: region.start, end: region.end };
        if (region.id === RANGE) player.region = bounds;
        else if (region.id === SELECTED) onselectedchange(bounds);
      });

      return () => {
        regions = null;
        detach();
        ws.destroy();
      };
    });
  }

  $effect(() => {
    const plugin = regions;
    const range = player.region;
    const current = selected;
    const places = marks;
    if (!plugin) return;
    untrack(() => {
      plugin.clearRegions();
      const css = (name: string) => getComputedStyle(document.body).getPropertyValue(name);
      places.forEach((place, i) =>
        plugin.addRegion({
          id: `${MARK}${i}`,
          start: place.start,
          end: place.end,
          color: css('--color-warn-soft'),
          content: 'sound',
          drag: false,
          resize: false,
        })
      );
      if (current) {
        plugin.addRegion({
          id: SELECTED,
          start: current.start,
          end: current.end,
          color: css('--color-success-soft'),
          drag: true,
          resize: true,
        });
      }
      if (range) {
        plugin.addRegion({
          id: RANGE,
          start: range.start,
          end: range.end,
          color: css('--color-accent-soft'),
        });
      }
    });
  });
</script>

{#if peaks === undefined}
  <div
    class="h-44 animate-pulse rounded-control bg-surface-2"
    role="status"
    aria-label="Loading waveform"
  ></div>
{:else}
  <div data-testid="waveform" {@attach mount}></div>
{/if}
{#if player.failed}
  <p class="text-body text-danger-text" role="alert">
    The audio could not be loaded: {player.failed}
  </p>
{/if}
