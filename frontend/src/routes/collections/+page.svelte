<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { errorText } from '#lib/api/client.js';
  import { isStaleCursor } from '#lib/api/paging.js';
  import { listCollections } from '#lib/api/collections.js';
  import type { Collection } from '#lib/api/models.js';
  import CollectionForm from '#lib/components/collections/CollectionForm.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import Icon from '#lib/components/ui/Icon.svelte';
  import PageHeader from '#lib/components/ui/PageHeader.svelte';
  import PageShell from '#lib/components/ui/PageShell.svelte';
  import Skeleton from '#lib/components/ui/Skeleton.svelte';
  import { plural } from '#lib/format.js';

  let collections = $state<Collection[]>([]);
  let cursor = $state<string | null>(null);
  let loading = $state(true);
  let problem = $state('');
  let creating = $state(false);

  async function load(more = false) {
    loading = true;
    problem = '';
    try {
      const res = await listCollections(more ? (cursor ?? undefined) : undefined);
      collections = more ? [...collections, ...res.items] : res.items;
      cursor = res.next_cursor ?? null;
    } catch (err) {
      if (more && isStaleCursor(err)) return await load();
      problem = errorText(err);
    } finally {
      loading = false;
    }
  }

  onMount(() => {
    void load();
  });
</script>

<PageShell title="Collections">
  <PageHeader
    title="Collections"
    description="Group recordings of one event or project: align them, group speakers, export together."
  >
    {#snippet actions()}
      <button type="button" class="btn btn-primary" onclick={() => (creating = true)}>
        <Icon name="plus" /> New collection
      </button>
    {/snippet}
  </PageHeader>

  {#if problem}
    <ErrorState message={problem} onretry={() => load()} />
  {:else if loading && !collections.length}
    <Skeleton count={6} />
  {:else if !collections.length}
    <EmptyState
      icon="folder-open"
      title="No collections yet"
      description="Create one, or select recordings in the library and add them."
    >
      {#snippet action()}
        <button type="button" class="btn btn-primary" onclick={() => (creating = true)}>
          New collection
        </button>
      {/snippet}
    </EmptyState>
  {:else}
    <div class="card-grid">
      {#each collections as c (c.id)}
        <article class="surface flex flex-col gap-2 p-3">
          <h2 class="truncate text-title font-semibold">
            <a class="hover:text-accent" href="/collections/{c.id}">{c.name}</a>
          </h2>
          {#if c.description}<p class="line-clamp-2 text-body text-fg-2">{c.description}</p>{/if}
          <p class="text-meta text-fg-3">{plural(c.recording_count, 'recording')}</p>
          <a
            aria-label="Open {c.name}"
            class="btn-sm mt-auto self-start"
            href="/collections/{c.id}"
          >
            Open
          </a>
        </article>
      {/each}
    </div>
    {#if cursor}
      <div class="mt-4 text-center">
        <button type="button" class="btn" disabled={loading} onclick={() => load(true)}>
          Load more
        </button>
      </div>
    {/if}
  {/if}
</PageShell>

{#if creating}
  <CollectionForm
    onsaved={(c) => void goto(`/collections/${c.id}`)}
    onclose={() => (creating = false)}
  />
{/if}
