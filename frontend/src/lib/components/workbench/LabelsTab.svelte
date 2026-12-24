<!-- The label list: the same items as the lanes, with fields, ticks for bulk work and undo. -->
<script lang="ts">
  import { untrack } from 'svelte';
  import { SvelteSet } from 'svelte/reactivity';
  import type { Layer } from '#lib/api/models.js';
  import { LAYER_LABEL, LAYERS } from '#lib/exports.js';
  import { formatTimestamp } from '#lib/format.js';
  import { labelClassStore } from '#lib/stores/labelClasses.svelte.js';
  import { annotationColor, annotationText, isApproximate } from '#lib/workbench/lanes.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import ErrorState from '../ui/ErrorState.svelte';
  import Icon from '../ui/Icon.svelte';
  import Kbd from '../ui/Kbd.svelte';
  import Skeleton from '../ui/Skeleton.svelte';
  import BulkEdit from './BulkEdit.svelte';
  import ImportDialog from './ImportDialog.svelte';
  import LabelClassesDialog from './LabelClassesDialog.svelte';
  import LabelForm from './LabelForm.svelte';

  let {
    workbench,
    onadd,
    onanalyze,
    onhelp,
  }: {
    workbench: Workbench;
    onadd: () => void;
    onanalyze: () => void;
    onhelp: () => void;
  } = $props();

  const PAGE = 100;
  const LOW_CONFIDENCE = 0.6;

  const editor = $derived(workbench.editor);
  const player = $derived(workbench.player);
  const speakers = $derived(workbench.speakers);
  const classes = $derived(labelClassStore.list);

  let layer = $state<Layer | ''>('');
  let search = $state('');
  let unsure = $state(false);
  let shown = $state(PAGE);
  let dialog = $state<'' | 'import' | 'classes'>('');

  const rows = $derived(
    editor.items.filter(
      (a) =>
        (!layer || a.layer === layer) &&
        (!unsure ||
          (a.source === 'model' && a.confidence != null && a.confidence < LOW_CONFIDENCE)) &&
        (!search.trim() ||
          annotationText(a, speakers, classes).toLowerCase().includes(search.trim().toLowerCase()))
    )
  );

  // The selected row has to be in the page of rows that is rendered.
  $effect(() => {
    const at = rows.findIndex((a) => a.id === editor.selectedId);
    if (at >= untrack(() => shown)) shown = at + PAGE;
  });

  function scrollToSelected(node: HTMLElement) {
    node.scrollIntoView({ block: 'nearest' });
  }

  function toggle(id: string) {
    if (!editor.checked.delete(id)) editor.checked.add(id);
  }

  function toggleAll(on: boolean) {
    const ids = new SvelteSet(rows.map((a) => a.id));
    if (on) for (const id of ids) editor.checked.add(id);
    else editor.checked.clear();
  }
</script>

<div class="space-y-3">
  <div
    class="sticky top-0 z-10 -mx-3 -mt-3 flex flex-wrap items-center gap-2 bg-surface-1 px-3 py-3"
  >
    <span
      class="chip {editor.saveState === 'saved'
        ? 'chip-success'
        : editor.saveState === 'saving'
          ? 'chip-warn'
          : 'chip-danger'}"
      role="status"
      data-testid="save-state"
      title={editor.saveError || undefined}
    >
      <Icon
        name={editor.saveState === 'saved'
          ? 'cloud-check'
          : editor.saveState === 'saving'
            ? 'loader-circle'
            : 'triangle-alert'}
        size={12}
        class={editor.saveState === 'saving' ? 'animate-spin' : ''}
      />
      {editor.saveState === 'saved'
        ? 'All changes saved'
        : editor.saveState === 'saving'
          ? 'Saving'
          : 'Last change not saved'}
    </span>
    <span class="grow"></span>
    <button
      type="button"
      class="btn-sm"
      aria-disabled={!editor.history.length}
      onclick={() => editor.history.length && editor.undo()}
    >
      <Icon name="undo-2" size={14} /> Undo
    </button>
    <button type="button" class="btn-sm" disabled={!player.ready} onclick={onadd}>
      <Icon name="plus" size={14} /> Add label <Kbd combo="l" />
    </button>
  </div>

  <div class="flex flex-wrap gap-2">
    <button type="button" class="btn-sm btn-ghost" onclick={() => (dialog = 'classes')}>
      <Icon name="tags" size={14} /> Classes
    </button>
    <button type="button" class="btn-sm btn-ghost" onclick={() => (dialog = 'import')}>
      <Icon name="upload" size={14} /> Import
    </button>
    <button type="button" class="btn-sm btn-ghost" onclick={onhelp}>
      <Icon name="keyboard" size={14} /> Keys <Kbd combo="?" />
    </button>
  </div>

  <div class="flex flex-wrap items-center gap-2">
    <select class="select w-36" aria-label="Layer" bind:value={layer}>
      <option value="">All layers</option>
      {#each LAYERS as l (l.value)}
        <option value={l.value}>{l.label}</option>
      {/each}
    </select>
    <input
      class="input min-w-32 flex-1"
      type="search"
      aria-label="Search labels"
      placeholder="Search labels"
      bind:value={search}
    />
    <button type="button" class="btn-sm" aria-pressed={unsure} onclick={() => (unsure = !unsure)}>
      Low confidence
    </button>
  </div>

  {#if editor.checked.size}
    <BulkEdit {editor} {classes} {speakers} />
  {/if}

  {#if editor.loadError}
    <ErrorState message={editor.loadError} onretry={() => editor.load()} />
  {:else if editor.loading}
    <Skeleton count={2} height="h-12" />
  {:else if !editor.items.length}
    <div class="rounded-card border border-dashed border-line-strong p-4 text-center">
      <p class="text-title font-semibold">No labels yet</p>
      <p class="mt-1 text-body text-fg-2">
        Analyze to find speech, speakers and words, or drag on the waveform and press
        <Kbd combo="l" />.
      </p>
      <button type="button" class="btn mt-3" onclick={onanalyze}>Run full analysis</button>
    </div>
  {:else if !rows.length}
    <p class="text-body text-fg-3">No labels match the filters.</p>
  {:else}
    <label class="flex items-center gap-2 px-2 text-meta text-fg-3">
      <input
        type="checkbox"
        checked={rows.every((a) => editor.checked.has(a.id))}
        onchange={(e) => toggleAll(e.currentTarget.checked)}
      />
      Tick all {rows.length}
    </label>
    <ul class="space-y-1" aria-label="Labels">
      {#each rows.slice(0, shown) as a (a.id)}
        {const text = $derived(annotationText(a, speakers, classes))}
        {const active = $derived(a.id === editor.selectedId)}
        <li class="space-y-1" data-testid="label-row">
          <div
            class="flex items-center gap-2 rounded-control px-2 py-1 {active
              ? 'bg-accent-soft'
              : 'hover:bg-surface-2'}"
          >
            <input
              type="checkbox"
              checked={editor.checked.has(a.id)}
              onchange={() => toggle(a.id)}
              aria-label="Tick {text} at {formatTimestamp(a.start_s)}"
            />
            <span
              class="size-2 shrink-0 rounded-full"
              style="background-color: {annotationColor(a, speakers, classes)}"
              aria-hidden="true"
            ></span>
            <button
              type="button"
              class="flex min-h-8 min-w-0 flex-1 items-center gap-2 text-left"
              aria-expanded={active}
              onclick={() => {
                editor.select(active ? '' : a.id);
                player.seek(a.start_s);
              }}
            >
              <span class="shrink-0 text-meta text-fg-3 tabular-nums">
                {formatTimestamp(a.start_s)}
              </span>
              <span class="min-w-0 flex-1 truncate text-body">{text}</span>
              <span class="sr-only">{LAYER_LABEL[a.layer]}</span>
              {#if a.source === 'model'}
                <span
                  class="chip"
                  title={isApproximate(a)
                    ? 'Kept from the scores of a model at another sensitivity'
                    : 'Made by a model'}
                >
                  {isApproximate(a) ? 'Approximate' : 'Model'}{a.confidence == null
                    ? ''
                    : ` ${Math.round(a.confidence * 100)}%`}
                </span>
              {:else if a.source === 'model_edited'}
                <span class="chip chip-accent">Edited</span>
              {/if}
            </button>
          </div>
          {#if active}
            <div {@attach scrollToSelected}>
              <LabelForm annotation={a} {editor} {player} {classes} {speakers} />
            </div>
          {/if}
        </li>
      {/each}
    </ul>
    {#if rows.length > shown}
      <button type="button" class="btn w-full" onclick={() => (shown += PAGE)}>
        Show more ({shown} of {rows.length})
      </button>
    {/if}
  {/if}
</div>

{#if dialog === 'classes'}
  <LabelClassesDialog onclose={() => (dialog = '')} />
{:else if dialog === 'import'}
  <ImportDialog {workbench} onclose={() => (dialog = '')} />
{/if}
