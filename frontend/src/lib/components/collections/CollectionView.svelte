<!-- One collection: its recordings on a shared timeline, alignment, speaker grouping, export. -->
<script lang="ts">
  import { rangeFill } from '#lib/actions/rangeFill.js';
  import { onMount, untrack } from 'svelte';
  import { goto } from '$app/navigation';
  import { ApiError, errorText } from '#lib/api/client.js';
  import {
    alignCollection,
    clusterCollection,
    deleteCollection,
    getCollection,
    removeFromCollection,
  } from '#lib/api/collections.js';
  import type { AlignMethod, Collection, Job, Recording } from '#lib/api/models.js';
  import { somePages } from '#lib/api/paging.js';
  import { listRecordings } from '#lib/api/recordings.js';
  import { formatTime, plural } from '#lib/format.js';
  import { startJob } from '#lib/jobActions.js';
  import { isFinished } from '#lib/jobs.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import ConfirmDialog from '../ConfirmDialog.svelte';
  import ExportDialog from '../export/ExportDialog.svelte';
  import JobProgress from '../JobProgress.svelte';
  import UploadDialog from '../library/UploadDialog.svelte';
  import EmptyState from '../ui/EmptyState.svelte';
  import ErrorState from '../ui/ErrorState.svelte';
  import Icon from '../ui/Icon.svelte';
  import PageHeader from '../ui/PageHeader.svelte';
  import PageShell from '../ui/PageShell.svelte';
  import Skeleton from '../ui/Skeleton.svelte';
  import AddRecordingsDialog from './AddRecordingsDialog.svelte';
  import CollectionForm from './CollectionForm.svelte';
  import MultiTrack from './MultiTrack.svelte';

  let { id }: { id: string } = $props();
  const collectionId = untrack(() => id);

  let collection = $state<Collection | null>(null);
  let recordings = $state<Recording[]>([]);
  /** Pages of 100 to read; `cut` while the collection holds more than they do. */
  let pages = 3;
  let cut = $state(false);
  let problem = $state('');
  let missing = $state(false);
  let dialog = $state<'' | 'add' | 'upload' | 'edit' | 'delete' | 'export'>('');
  let method = $state<AlignMethod>('correlation');
  let threshold = $state(0.7);
  let alignJob = $state<Job | null>(null);
  let clusterJob = $state<Job | null>(null);

  const playable = $derived(recordings.filter((r) => r.status === 'ready'));
  const active = (job: Job | null) => !!job && !isFinished((jobStore.get(job.id) ?? job).status);

  async function load() {
    problem = '';
    try {
      const [next, list] = await Promise.all([
        getCollection(collectionId),
        somePages(
          (cursor) => listRecordings({ collection: collectionId, cursor, limit: 100 }),
          pages
        ),
      ]);
      collection = next;
      recordings = list.items;
      cut = !!list.next_cursor;
    } catch (err) {
      missing = err instanceof ApiError && err.status === 404;
      problem = errorText(err);
    }
  }

  function loadMore() {
    pages += 3;
    void load();
  }

  onMount(() => {
    void load();
    return jobStore.onFinished((job) => {
      if (job.kind !== 'export') void load();
    });
  });

  async function align() {
    if (!active(alignJob)) {
      alignJob = await startJob(() => alignCollection(collectionId, method));
    }
  }

  async function group() {
    if (!active(clusterJob)) {
      clusterJob = await startJob(() => clusterCollection(collectionId, threshold));
    }
  }

  async function take(recording: Recording) {
    try {
      await removeFromCollection(collectionId, [recording.id]);
      toast.success(`${recording.name} removed; it stays in the library`);
      await load();
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  async function remove() {
    dialog = '';
    try {
      await deleteCollection(collectionId);
      toast.success('Collection deleted');
      await goto('/collections');
    } catch (err) {
      toast.error(errorText(err));
    }
  }
</script>

<PageShell title={collection?.name ?? 'Collection'} wide>
  {#if missing}
    <EmptyState icon="folder-open" title="Collection not found">
      {#snippet action()}
        <a href="/collections" class="btn btn-primary">All collections</a>
      {/snippet}
    </EmptyState>
  {:else if problem}
    <ErrorState message={problem} onretry={load} />
  {:else if !collection}
    <Skeleton count={3} />
  {:else}
    <PageHeader title={collection.name} description={collection.description ?? undefined}>
      {#snippet actions()}
        <button type="button" class="btn" onclick={() => (dialog = 'upload')}>
          <Icon name="upload" /> Upload
        </button>
        <button type="button" class="btn btn-primary" onclick={() => (dialog = 'add')}>
          <Icon name="plus" /> Add recordings
        </button>
        <button
          type="button"
          class="btn"
          aria-disabled={!recordings.length}
          onclick={() => recordings.length && (dialog = 'export')}
        >
          <Icon name="download" /> Export
        </button>
        <button
          type="button"
          class="btn btn-icon"
          aria-label="Edit"
          onclick={() => (dialog = 'edit')}
        >
          <Icon name="pencil" />
        </button>
        <button
          type="button"
          class="btn btn-icon"
          aria-label="Delete the collection"
          onclick={() => (dialog = 'delete')}
        >
          <Icon name="trash-2" />
        </button>
      {/snippet}
    </PageHeader>

    {#if !recordings.length}
      <EmptyState
        icon="audio-lines"
        title="Nothing in this collection"
        description="Add recordings from the library, or upload into it."
      >
        {#snippet action()}
          <button type="button" class="btn btn-primary" onclick={() => (dialog = 'add')}>
            Add recordings
          </button>
        {/snippet}
      </EmptyState>
    {:else}
      <div class="mb-4 grid gap-4 lg:grid-cols-2">
        <section class="surface space-y-2 p-3" aria-label="Align">
          <h2 class="text-title font-semibold">Align recordings</h2>
          <p class="text-meta text-fg-2">
            Finds the time offset between recordings of the same event.
          </p>
          <div class="flex flex-wrap items-center gap-2">
            <select class="select max-w-56" aria-label="Method" bind:value={method}>
              <option value="correlation">Match the sound</option>
              <option value="transient">Match claps and snaps</option>
              <option value="timestamp">Use recording timestamps</option>
            </select>
            <button
              type="button"
              class="btn"
              aria-disabled={recordings.length < 2 || active(alignJob)}
              title={recordings.length < 2 ? 'Needs two recordings' : undefined}
              onclick={() => recordings.length > 1 && align()}
            >
              Align
            </button>
          </div>
          {#if alignJob}<JobProgress job={alignJob} onretried={(j) => (alignJob = j)} />{/if}
        </section>
        <section class="surface space-y-2 p-3" aria-label="Group speakers">
          <h2 class="text-title font-semibold">Group speakers</h2>
          <p class="text-meta text-fg-2">
            Finds the same voice across recordings and makes a person for it.
          </p>
          <div class="flex flex-wrap items-center gap-2">
            <label class="flex items-center gap-2 text-meta text-fg-2">
              Similarity {threshold.toFixed(2)}
              <input
                type="range"
                class="range w-40"
                min="0.4"
                max="0.95"
                step="0.05"
                bind:value={threshold}
                {@attach rangeFill(threshold)}
              />
            </label>
            <button type="button" class="btn" aria-disabled={active(clusterJob)} onclick={group}>
              Group
            </button>
            <a class="btn-sm btn-ghost" href="/speakers">Speakers</a>
          </div>
          {#if clusterJob}<JobProgress job={clusterJob} onretried={(j) => (clusterJob = j)} />{/if}
        </section>
      </div>

      {#if playable.length}
        <MultiTrack recordings={playable} offsets={collection.alignment ?? {}} />
      {/if}

      <h2 class="mt-5 mb-2 text-title font-semibold">
        {plural(collection.recording_count, 'recording')}
      </h2>
      {#if cut}
        <p class="mb-2 text-meta text-fg-2">
          Showing {recordings.length} of {collection.recording_count}. The player and per-recording
          exports use only the ones shown.
        </p>
      {/if}
      <ul class="space-y-1">
        {#each recordings as r (r.id)}
          <li class="surface flex flex-wrap items-center gap-2 p-2">
            <a class="min-w-0 flex-1 truncate text-body hover:text-accent" href="/r/{r.id}">
              {r.name}
            </a>
            {#if r.status !== 'ready'}<span class="chip chip-warn">{r.status}</span>{/if}
            <span class="text-meta text-fg-3">{formatTime(r.duration_s ?? 0)}</span>
            <button
              aria-label="Remove {r.name}"
              type="button"
              class="btn-sm btn-ghost"
              onclick={() => take(r)}
            >
              Remove
            </button>
          </li>
        {/each}
      </ul>
      {#if cut}
        <div class="mt-4 text-center">
          <button type="button" class="btn" onclick={loadMore}>Load more</button>
        </div>
      {/if}
    {/if}
  {/if}
</PageShell>

{#if dialog === 'add'}
  <AddRecordingsDialog {collectionId} onadded={load} onclose={() => (dialog = '')} />
{:else if dialog === 'upload'}
  <UploadDialog
    {collectionId}
    onuploaded={() => void load()}
    onclose={() => {
      dialog = '';
      void load();
    }}
  />
{:else if dialog === 'export'}
  <ExportDialog
    recordingIds={recordings.map((r) => r.id)}
    {collectionId}
    initialKind="collection"
    onclose={() => (dialog = '')}
  />
{:else if dialog === 'edit' && collection}
  <CollectionForm {collection} onsaved={(c) => (collection = c)} onclose={() => (dialog = '')} />
{:else if dialog === 'delete' && collection}
  <ConfirmDialog
    title="Delete the collection {collection.name}?"
    message="Its recordings stay in the library."
    onconfirm={remove}
    oncancel={() => (dialog = '')}
  />
{/if}
