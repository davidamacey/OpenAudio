<script lang="ts">
  import { onMount } from 'svelte';
  import { page } from '$app/state';
  import { announce, focusMain } from '#lib/announce.svelte.js';
  import { errorText } from '#lib/api/client.js';
  import { isStaleCursor } from '#lib/api/paging.js';
  import { allCollections } from '#lib/api/collections.js';
  import type {
    BatchOperation,
    Collection,
    Derivation,
    Recording,
    RecordingStatus,
  } from '#lib/api/models.js';
  import { deleteRecordings, listRecordings } from '#lib/api/recordings.js';
  import BulkBar from '#lib/components/BulkBar.svelte';
  import ConfirmDialog from '#lib/components/ConfirmDialog.svelte';
  import ExportDialog from '#lib/components/export/ExportDialog.svelte';
  import AddToCollectionDialog from '#lib/components/library/AddToCollectionDialog.svelte';
  import BatchDialog from '#lib/components/library/BatchDialog.svelte';
  import RecordDialog from '#lib/components/library/RecordDialog.svelte';
  import RecordingCard from '#lib/components/library/RecordingCard.svelte';
  import UploadDialog from '#lib/components/library/UploadDialog.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import Icon from '#lib/components/ui/Icon.svelte';
  import PageHeader from '#lib/components/ui/PageHeader.svelte';
  import PageShell from '#lib/components/ui/PageShell.svelte';
  import Skeleton from '#lib/components/ui/Skeleton.svelte';
  import { plural } from '#lib/format.js';
  import { DERIVATION_LABEL } from '#lib/recordings.js';
  import { Selection } from '#lib/selection.svelte.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import { limitsStore } from '#lib/stores/limits.svelte.js';
  import { toast } from '#lib/stores/toast.svelte.js';

  const PAGE = 48;

  let recordings = $state<Recording[]>([]);
  let cursor = $state<string | null>(null);
  let loading = $state(true);
  let problem = $state('');
  let collections = $state<Collection[]>([]);
  let search = $state('');
  let collection = $state(page.url.searchParams.get('collection') ?? '');
  let status = $state<RecordingStatus | ''>('');
  let derivation = $state<Derivation | ''>('');
  let dialog = $state<'' | 'upload' | 'record' | 'collect' | 'export' | 'delete'>('');
  let batch = $state<BatchOperation | ''>('');
  let request = 0;
  const selection = new Selection();
  const leave = new AbortController();

  const filtered = $derived(!!(search.trim() || collection || status || derivation));
  const picked = $derived(recordings.filter((r) => selection.has(r.id)));
  const pickedIds = $derived(picked.map((r) => r.id));

  /** `more` appends the next page; `keep` re-reads as much as is already shown. */
  async function load(mode: 'fresh' | 'more' | 'keep' = 'fresh') {
    const mine = ++request;
    if (mode !== 'keep') loading = true;
    problem = '';
    try {
      const res = await listRecordings({
        q: search.trim(),
        collection,
        status,
        derivation,
        cursor: mode === 'more' ? (cursor ?? undefined) : undefined,
        limit: mode === 'keep' ? Math.min(200, Math.max(PAGE, recordings.length)) : PAGE,
      });
      if (mine !== request) return;
      recordings = mode === 'more' ? [...recordings, ...res.items] : res.items;
      cursor = res.next_cursor ?? null;
      selection.keep(recordings.map((r) => r.id));
      if (mode !== 'keep') announce(`${plural(recordings.length, 'recording')} shown`);
    } catch (err) {
      if (mine !== request) return;
      if (mode === 'more' && isStaleCursor(err)) return await load('fresh');
      problem = errorText(err);
    } finally {
      if (mine === request) loading = false;
    }
  }

  let debounce: ReturnType<typeof setTimeout>;
  function searchSoon() {
    clearTimeout(debounce);
    debounce = setTimeout(() => load(), 300);
  }

  async function readCollections() {
    try {
      collections = await allCollections();
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  onMount(() => {
    void load();
    void readCollections();
    // A finished import or batch changes what the list shows.
    const stop = jobStore.onFinished((job) => {
      if (job.kind !== 'export') void load('keep');
    });
    return () => {
      clearTimeout(debounce);
      stop();
      leave.abort();
    };
  });

  function uploaded(recording: Recording) {
    recordings = [recording, ...recordings.filter((r) => r.id !== recording.id)];
  }

  async function remove() {
    dialog = '';
    try {
      // Deleting an original also deletes its versions, selected or not. The server deletes in a
      // worker; this waits for it, and stops asking when the page is left.
      const done = await deleteRecordings(
        pickedIds,
        limitsStore.current.max_bulk_delete,
        leave.signal
      );
      toast.success(`${plural(done.deleted, 'recording')} deleted`);
      for (const note of done.notes) toast.error(note);
    } catch (err) {
      if (leave.signal.aborted) return;
      toast.error(errorText(err));
    }
    selection.clear();
    await load('keep');
    focusMain();
  }
</script>

<PageShell title="Library">
  <PageHeader
    title="Library"
    description="Your recordings. Clean them, pull sounds out, label them."
  >
    {#snippet actions()}
      <button type="button" class="btn" onclick={() => (dialog = 'record')}>
        <Icon name="mic" /> Record
      </button>
      <button type="button" class="btn btn-primary" onclick={() => (dialog = 'upload')}>
        <Icon name="upload" /> Upload
      </button>
    {/snippet}
  </PageHeader>

  <div class="mb-4 flex flex-wrap gap-2">
    <input
      class="input max-w-xs"
      type="search"
      aria-label="Search recordings"
      placeholder="Search by name"
      bind:value={search}
      oninput={searchSoon}
    />
    <select
      class="select max-w-48"
      aria-label="Collection"
      bind:value={collection}
      onchange={() => load()}
    >
      <option value="">All collections</option>
      {#each collections as c (c.id)}
        <option value={c.id}>{c.name}</option>
      {/each}
    </select>
    <select class="select max-w-40" aria-label="Status" bind:value={status} onchange={() => load()}>
      <option value="">Any status</option>
      <option value="ready">Ready</option>
      <option value="ingesting">Processing</option>
      <option value="failed">Failed</option>
    </select>
    <select
      class="select max-w-44"
      aria-label="Version"
      bind:value={derivation}
      onchange={() => load()}
    >
      <option value="">All versions</option>
      {#each Object.entries(DERIVATION_LABEL) as [value, label] (value)}
        <option {value}>{label}</option>
      {/each}
    </select>
    <button
      type="button"
      class="btn btn-ghost btn-icon"
      aria-label="Refresh"
      onclick={() => load()}
    >
      <Icon name="refresh-cw" />
    </button>
  </div>

  {#if problem}
    <ErrorState message={problem} onretry={() => load()} />
  {:else if loading && !recordings.length}
    <Skeleton count={6} />
  {:else if !recordings.length}
    {#if filtered}
      <EmptyState icon="search" title="No recordings match" description="Change the filters." />
    {:else}
      <EmptyState
        icon="audio-lines"
        title="No recordings yet"
        description="Upload audio or video, or record from your microphone."
      >
        {#snippet action()}
          <button type="button" class="btn btn-primary" onclick={() => (dialog = 'upload')}>
            <Icon name="upload" /> Upload
          </button>
        {/snippet}
      </EmptyState>
    {/if}
  {:else}
    <div class="card-grid">
      {#each recordings as recording (recording.id)}
        <RecordingCard
          {recording}
          selected={selection.has(recording.id)}
          onselect={() => selection.toggle(recording.id)}
        />
      {/each}
    </div>
    {#if cursor}
      <div class="mt-4 text-center">
        <button type="button" class="btn" disabled={loading} onclick={() => load('more')}>
          Load more
        </button>
      </div>
    {/if}
  {/if}

  <BulkBar {selection} all={recordings.map((r) => r.id)}>
    {#snippet actions()}
      <button type="button" class="btn-sm" onclick={() => (batch = 'clean')}>
        <Icon name="wand-sparkles" size={14} /> Clean
      </button>
      <button type="button" class="btn-sm" onclick={() => (batch = 'analyze')}>
        <Icon name="audio-waveform" size={14} /> Analyze
      </button>
      <button type="button" class="btn-sm" onclick={() => (dialog = 'collect')}>
        <Icon name="folder-open" size={14} /> Add to collection
      </button>
      <button type="button" class="btn-sm" onclick={() => (dialog = 'export')}>
        <Icon name="download" size={14} /> Export
      </button>
      <button type="button" class="btn-sm btn-danger" onclick={() => (dialog = 'delete')}>
        <Icon name="trash-2" size={14} /> Delete
      </button>
    {/snippet}
  </BulkBar>
</PageShell>

{#if dialog === 'upload'}
  <UploadDialog
    {collections}
    collectionId={collection}
    onuploaded={uploaded}
    onclose={() => (dialog = '')}
  />
{:else if dialog === 'record'}
  <RecordDialog
    collectionId={collection || undefined}
    onuploaded={uploaded}
    onclose={() => (dialog = '')}
  />
{:else if dialog === 'collect'}
  <AddToCollectionDialog
    {collections}
    recordingIds={pickedIds}
    onadded={() => {
      selection.clear();
      void readCollections();
      void load('keep');
    }}
    onclose={() => (dialog = '')}
  />
{:else if dialog === 'export'}
  <ExportDialog recordingIds={pickedIds} onclose={() => (dialog = '')} />
{:else if dialog === 'delete'}
  <ConfirmDialog
    title="Delete {plural(picked.length, 'recording')}?"
    message="Their cleaned and extracted versions and all labels are deleted too. This cannot be undone."
    items={picked.map((r) => r.name)}
    onconfirm={remove}
    oncancel={() => (dialog = '')}
  />
{/if}

{#if batch}
  <BatchDialog operation={batch} recordingIds={pickedIds} onclose={() => (batch = '')} />
{/if}
