<!--
  The timeline under the waveform, one lane per speaker and per layer, showing the same window
  of time. A click selects and seeks; dragging an edge or the body changes the times. Every
  drag has a keyboard route: `[`, `]` and the time fields in the Labels tab.
-->
<script lang="ts">
  import { formatTimestamp } from '#lib/format.js';
  import { isApproximate, type Lane, type LaneItem } from '#lib/workbench/lanes.js';
  import type { Player } from '#lib/workbench/player.svelte.js';
  import { dragBounds, type Region } from '#lib/workbench/region.js';
  import EventSensitivity from './EventSensitivity.svelte';

  let {
    lanes,
    player,
    selectedId,
    onselect,
    onbounds,
    recordingId,
    revision,
    onresults,
  }: {
    lanes: Lane[];
    player: Player;
    selectedId: string;
    onselect: (id: string) => void;
    onbounds: (id: string, bounds: Region) => void;
    recordingId: string;
    revision: number;
    onresults: () => void;
  } = $props();

  const span = $derived(Math.max(0.001, player.view.end - player.view.start));
  const percent = (t: number) => ((t - player.view.start) / span) * 100;

  let drag = $state<{ id: string; bounds: Region } | null>(null);
  let dragged = false;

  const boundsOf = (item: LaneItem): Region =>
    drag?.id === item.annotation.id
      ? drag.bounds
      : { start: item.annotation.start_s, end: item.annotation.end_s };

  const visible = (lane: Lane) =>
    lane.items.filter(
      (i) => i.annotation.end_s >= player.view.start && i.annotation.start_s <= player.view.end
    );

  /** Follow one pointer until it is released, reporting the distance moved in seconds. */
  function follow(
    e: PointerEvent,
    track: Element,
    move: (deltaS: number) => void,
    end: (moved: boolean) => void
  ) {
    const from = e.clientX;
    const width = track.getBoundingClientRect().width;
    const scale = span;
    let moved = false;
    const onmove = (m: PointerEvent) => {
      if (!moved && Math.abs(m.clientX - from) < 4) return;
      moved = true;
      move(((m.clientX - from) / width) * scale);
    };
    const onup = () => {
      window.removeEventListener('pointermove', onmove);
      window.removeEventListener('pointerup', onup);
      window.removeEventListener('pointercancel', onup);
      end(moved);
    };
    window.addEventListener('pointermove', onmove);
    window.addEventListener('pointerup', onup);
    window.addEventListener('pointercancel', onup);
  }

  function dragItem(e: PointerEvent, item: LaneItem, mode: 'move' | 'start' | 'end') {
    if (e.button !== 0) return;
    e.stopPropagation();
    dragged = false;
    // A finger scrolls the page over a block; times are changed with the fields there.
    if (e.pointerType === 'touch') return;
    const id = item.annotation.id;
    const from = { start: item.annotation.start_s, end: item.annotation.end_s };
    follow(
      e,
      (e.currentTarget as Element).closest('[data-track]')!,
      (delta) => (drag = { id, bounds: dragBounds(from, mode, delta, player.duration) }),
      (moved) => {
        dragged = moved;
        if (moved && drag) onbounds(id, drag.bounds);
        drag = null;
      }
    );
  }

  function dragRange(e: PointerEvent) {
    if (e.button !== 0 || e.pointerType === 'touch' || e.target !== e.currentTarget) return;
    const track = e.currentTarget as Element;
    const box = track.getBoundingClientRect();
    const at = player.view.start + ((e.clientX - box.left) / box.width) * span;
    follow(
      e,
      track,
      (delta) =>
        (player.region = {
          start: Math.max(0, Math.min(at, at + delta)),
          end: Math.min(player.duration, Math.max(at, at + delta)),
        }),
      (moved) => {
        if (!moved) player.seek(at);
      }
    );
  }

  function pick(item: LaneItem) {
    if (dragged) return void (dragged = false);
    onselect(item.annotation.id);
    player.seek(item.annotation.start_s);
  }
</script>

<div class="space-y-1" role="group" aria-label="Timeline lanes">
  {#each lanes as lane (lane.key)}
    <div class="md:flex md:items-start" data-testid="lane" data-lane={lane.key}>
      <p class="pr-2 text-caption text-fg-3 md:w-28 md:shrink-0">
        <span class="block truncate leading-6" title={lane.title}>{lane.title}</span>
        {#if lane.approximate}<span class="block pb-1">approximate</span>{/if}
      </p>
      <!-- Dragging empty track is a shortcut for `[` and `]`. -->
      <div
        role="presentation"
        data-track
        class="relative min-w-0 flex-1 overflow-hidden rounded-chip bg-surface-2"
        style="height: {lane.rows * 1.5}rem"
        onpointerdown={dragRange}
      >
        {#if player.region}
          <div
            class="pointer-events-none absolute inset-y-0 bg-accent-soft"
            style="left: {percent(player.region.start)}%; width: {percent(player.region.end) -
              percent(player.region.start)}%"
          ></div>
        {/if}
        {#each visible(lane) as item (item.annotation.id)}
          {const bounds = $derived(boundsOf(item))}
          {const active = $derived(item.annotation.id === selectedId)}
          <button
            type="button"
            class="absolute flex h-5.5 items-center overflow-hidden rounded-chip border px-1.5 text-left text-caption whitespace-nowrap {active
              ? 'z-10 ring-2 ring-fg-1'
              : ''} {item.annotation.source === 'model' ? 'border-dashed' : ''}"
            style="left: {percent(bounds.start)}%; width: max(0.375rem, {percent(bounds.end) -
              percent(bounds.start)}%); top: {item.row * 1.5 +
              0.0625}rem; border-color: {item.color}; background-color: color-mix(in srgb, {item.color} 25%, var(--color-surface-1))"
            aria-label="{lane.title}{isApproximate(item.annotation)
              ? ' (approximate)'
              : ''}: {item.text}, {formatTimestamp(bounds.start)} to {formatTimestamp(bounds.end)}"
            aria-pressed={active}
            title={item.text}
            onpointerdown={(e) => dragItem(e, item, 'move')}
            onclick={() => pick(item)}
          >
            <span
              class="absolute inset-y-0 left-0 w-1.5 cursor-ew-resize"
              aria-hidden="true"
              onpointerdown={(e) => dragItem(e, item, 'start')}
            ></span>
            <span class="truncate">{item.text}</span>
            <span
              class="absolute inset-y-0 right-0 w-1.5 cursor-ew-resize"
              aria-hidden="true"
              onpointerdown={(e) => dragItem(e, item, 'end')}
            ></span>
          </button>
        {/each}
        {#if player.time >= player.view.start && player.time <= player.view.end}
          <div
            class="pointer-events-none absolute inset-y-0 z-20 w-px bg-fg-1"
            style="left: {percent(player.time)}%"
          ></div>
        {/if}
      </div>
    </div>
  {/each}
  <EventSensitivity {recordingId} {player} {revision} {onresults} />
</div>
