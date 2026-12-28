<!--
  Fewer or more sound events, from the scores the last analysis stored: moving the slider shows them in a
  lane of their own, and "Keep this" makes them the recording's. No analysis runs.
-->
<script lang="ts">
  import { onDestroy, untrack } from 'svelte';
  import { rangeFill } from '#lib/actions/rangeFill.js';
  import { ApiError, errorText } from '#lib/api/client.js';
  import { getEventScores, keepEvents, previewEvents } from '#lib/api/eventScores.js';
  import type { EventPreview, EventScores } from '#lib/api/models.js';
  import { formatTimestamp } from '#lib/format.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import { packRows, rowCount } from '#lib/workbench/lanes.js';
  import type { Player } from '#lib/workbench/player.svelte.js';
  import ConfirmDialog from '../ConfirmDialog.svelte';

  let {
    recordingId,
    player,
    revision,
    onresults,
  }: {
    recordingId: string;
    player: Player;
    /** Another number: the recording's results were read again. */
    revision: number;
    /** The recording has other events now. */
    onresults: () => void;
  } = $props();

  /** A drag sends a value for every pixel; this long after the last one is asked for. */
  const REST_MS = 200;

  let scores = $state.raw<EventScores | null>(null);
  let unread = $state('');
  /** In hundredths; the threshold is what is missing to 100, so that right is more events. */
  let sensitivity = $state(0);
  let preview = $state.raw<EventPreview | null>(null);
  let problem = $state('');
  let busy = $state(false);
  let keeping = $state(false);
  let confirming = $state(false);

  let rest: ReturnType<typeof setTimeout> | undefined;
  let request: AbortController | undefined;

  const most = $derived(
    scores ? Math.min(99, 100 - Math.ceil((scores.lowest_threshold ?? 0) * 100 - 1e-6)) : 99
  );
  const own = $derived(
    scores?.threshold == null ? null : Math.min(most, Math.round(100 - scores.threshold * 100))
  );
  const threshold = $derived((100 - sensitivity) / 100);
  /** By a person. Before it there may be no number to show: the engine had a threshold for each sound. */
  let moved = $state(false);
  const measured = $derived(!!scores && scores.threshold == null);
  const said = $derived(
    measured && !moved ? 'each sound at its own threshold' : `threshold ${threshold.toFixed(2)}`
  );
  const off = $derived(unread || scores?.unavailable || '');

  const rows = $derived(preview ? packRows(preview.events) : []);
  const span = $derived(Math.max(0.001, player.view.end - player.view.start));
  const visible = $derived(
    (preview?.events ?? [])
      .map((event, i) => ({ event, row: rows[i], key: i }))
      .filter(({ event }) => event.end_s >= player.view.start && event.start_s <= player.view.end)
  );

  /** The event the keyboard is at. Thousands of events are one tab stop: a toolbar with a roving tabindex,
   *  https://www.w3.org/WAI/ARIA/apg/patterns/toolbar/ */
  let at = $state(0);
  const tabStop = $derived(visible.some(({ key }) => key === at) ? at : visible[0]?.key);

  function walk(e: KeyboardEvent) {
    const events = [...(e.currentTarget as HTMLElement).querySelectorAll('button')];
    const here = events.indexOf(e.target as HTMLButtonElement);
    const next = {
      ArrowRight: Math.min(here + 1, events.length - 1),
      ArrowLeft: Math.max(here - 1, 0),
      Home: 0,
      End: events.length - 1,
    }[e.key];
    if (next === undefined || here < 0) return;
    e.preventDefault();
    events[next].focus();
  }

  function stop() {
    clearTimeout(rest);
    request?.abort();
    busy = false;
  }

  /** Back to the events the recording has. */
  function reset() {
    stop();
    preview = null;
    problem = '';
    confirming = false;
    moved = false;
    sensitivity = own ?? Math.min(most, 70);
  }

  $effect(() => {
    void revision;
    const reading = new AbortController();
    void untrack(() => read(recordingId, reading.signal));
    return () => reading.abort();
  });
  onDestroy(stop);

  async function read(id: string, signal: AbortSignal) {
    try {
      const now = await getEventScores(id, signal);
      if (signal.aborted) return;
      unread = '';
      const same = now.scores_id === scores?.scores_id && now.threshold === scores?.threshold;
      scores = now;
      // Another job of this recording ended: what is being looked at stays.
      if (!same) reset();
    } catch (err) {
      if (!signal.aborted) unread = errorText(err);
    }
  }

  function move(value: number) {
    if (value === own) return reset();
    stop();
    problem = '';
    sensitivity = value;
    moved = true;
    busy = true;
    rest = setTimeout(() => void look(threshold), REST_MS);
  }

  async function look(asked: number) {
    const mine = (request = new AbortController());
    try {
      const found = await previewEvents(recordingId, asked, mine.signal);
      if (mine.signal.aborted) return;
      preview = found;
      problem = '';
    } catch (err) {
      if (mine.signal.aborted) return;
      preview = null;
      problem = errorText(err);
    }
    busy = false;
  }

  async function keep() {
    if (!preview || busy || keeping) return;
    keeping = true;
    try {
      const count = await keepEvents(recordingId, preview);
      toast.success(`${count} sound ${count === 1 ? 'event' : 'events'} kept`);
      preview = null;
      onresults();
    } catch (err) {
      if (err instanceof ApiError && err.code === 'scores_replaced') {
        // The slider starts again from the new analysis, so this is not said beside it.
        toast.error(errorText(err));
        preview = null;
        onresults();
      } else problem = errorText(err);
    } finally {
      keeping = false;
    }
  }
</script>

{#snippet kept()}
  {#if scores?.approximate}
    <p class="text-fg-2">
      The sound events of this recording are approximate: they were kept from the stored scores.
      Only a new analysis brings back the ones the audio engine found.
    </p>
  {/if}
{/snippet}

{#if off}
  <div class="flex flex-wrap items-center gap-x-3 gap-y-1 pt-2 text-meta text-fg-3 md:pl-28">
    <label class="flex items-center gap-2">
      Sound event sensitivity
      <input type="range" class="range w-40" disabled aria-describedby="sensitivity-off" />
    </label>
    <p id="sensitivity-off">{off}</p>
    {@render kept()}
  </div>
{:else if scores?.scores_id}
  <div class="space-y-1 pt-2 text-meta text-fg-2 md:pl-28" aria-busy={busy}>
    <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
      <label class="flex items-center gap-2">
        Sound event sensitivity
        <input
          type="range"
          class="range w-40"
          min="0"
          max={most}
          step="1"
          value={sensitivity}
          disabled={keeping}
          aria-valuetext={said}
          {@attach rangeFill(sensitivity)}
          oninput={(e) => move(Number(e.currentTarget.value))}
        />
      </label>
      <span class="tabular-nums">{said}</span>
      {#if preview || problem || busy}
        <button
          type="button"
          class="btn-sm btn-primary"
          disabled={!preview || busy || keeping}
          onclick={() => (confirming = true)}
        >
          Keep this
        </button>
        <button type="button" class="btn-sm" disabled={keeping} onclick={reset}>Cancel</button>
      {/if}
      <span role="status">
        {#if keeping}
          Saving
        {:else if busy}
          Looking
        {:else if preview}
          {preview.events.length}
          {preview.events.length === 1 ? 'event' : 'events'}, approximate
        {/if}
      </span>
    </div>
    {@render kept()}
    {#if problem}<p class="text-danger-text" role="alert">{problem}</p>{/if}
    {#if preview}
      <p class="text-fg-3">
        Made from the stored scores of the last analysis, by the rule the audio engine states for
        its model{measured
          ? ', with one threshold for all sounds, in place of the one each had'
          : ''}.
      </p>
    {/if}
    {#if scores.top_k != null}
      <p class="text-fg-3">
        This recording is long, so only the {scores.top_k} highest scores of each moment are stored. The
        slider ends where they stop being enough.
      </p>
    {/if}
    {#if scores.incomplete}
      <p class="text-fg-3">Part of the recording was not analysed: {scores.incomplete}.</p>
    {/if}
  </div>
  {#if preview}
    <div class="md:flex md:items-start" data-testid="event-preview">
      <p class="truncate pr-2 text-caption leading-6 text-fg-3 md:w-28 md:shrink-0">Preview</p>
      <div
        class="relative min-w-0 flex-1 overflow-hidden rounded-chip bg-surface-2"
        style="height: {rowCount(rows) * 1.5}rem"
        role="toolbar"
        aria-label="Preview of the sound events"
        tabindex="-1"
        onkeydown={walk}
      >
        {#each visible as { event, row, key } (key)}
          <button
            type="button"
            tabindex={key === tabStop ? 0 : -1}
            class="absolute flex h-5.5 items-center overflow-hidden rounded-chip border border-dashed px-1.5 text-left text-caption whitespace-nowrap"
            style="left: {((event.start_s - player.view.start) / span) *
              100}%; width: max(0.375rem, {((event.end_s - event.start_s) / span) *
              100}%); top: {row * 1.5 +
              0.0625}rem; border-color: var(--color-layer-event); background-color: color-mix(in srgb, var(--color-layer-event) 25%, var(--color-surface-1))"
            aria-label="Preview: {event.label}, {formatTimestamp(
              event.start_s
            )} to {formatTimestamp(event.end_s)}"
            title="{event.label}, {Math.round(event.confidence * 100)}%"
            onfocus={() => (at = key)}
            onclick={() => player.seek(event.start_s)}
          >
            <span class="truncate">{event.label}</span>
          </button>
        {/each}
      </div>
    </div>
  {/if}
{/if}

{#if confirming}
  <ConfirmDialog
    title="Keep these sound events?"
    message="They are approximate, and they replace the events the audio engine found: only a new analysis brings those back. Labels you made or edited stay. Events you deleted come back when they are among these."
    confirmLabel="Keep this"
    onconfirm={() => {
      confirming = false;
      void keep();
    }}
    oncancel={() => (confirming = false)}
  />
{/if}
