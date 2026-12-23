<script lang="ts">
  import { rangeFill } from '#lib/actions/rangeFill.js';
  import { onMount } from 'svelte';
  import { announce } from '#lib/announce.svelte.js';
  import { listReview, searchLabels } from '#lib/api/annotations.js';
  import { errorText } from '#lib/api/client.js';
  import { isStaleCursor } from '#lib/api/paging.js';
  import type { Layer, ReviewItem } from '#lib/api/models.js';
  import ReviewList from '#lib/components/ReviewList.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import PageHeader from '#lib/components/ui/PageHeader.svelte';
  import PageShell from '#lib/components/ui/PageShell.svelte';
  import Segmented from '#lib/components/ui/Segmented.svelte';
  import Skeleton from '#lib/components/ui/Skeleton.svelte';
  import { LAYERS } from '#lib/exports.js';
  import { plural } from '#lib/format.js';

  let mode = $state<'review' | 'search'>('review');
  let layer = $state<Layer | ''>('');
  let threshold = $state(0.6);
  let search = $state('');
  let items = $state<ReviewItem[]>([]);
  let cursor = $state<string | null>(null);
  let loading = $state(true);
  let problem = $state('');
  let request = 0;

  async function load(more = false) {
    const mine = ++request;
    loading = true;
    problem = '';
    try {
      const after = more ? (cursor ?? undefined) : undefined;
      const res =
        mode === 'review'
          ? await listReview({ layer, max_confidence: threshold, cursor: after, limit: 50 })
          : search.trim()
            ? await searchLabels(search.trim(), after)
            : { items: [], next_cursor: null };
      if (mine !== request) return;
      items = more ? [...items, ...res.items] : res.items;
      cursor = res.next_cursor ?? null;
      announce(`${plural(items.length, 'label')} shown`);
    } catch (err) {
      if (mine !== request) return;
      // The cursor names the last row shown; if that label was deleted, start the list again.
      if (more && isStaleCursor(err)) return load();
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

  onMount(() => {
    void load();
    return () => clearTimeout(debounce);
  });
</script>

<PageShell title="Review">
  <PageHeader
    title="Review"
    description="Check what the models were unsure about, or find a label anywhere."
  />

  <div class="mb-4 flex flex-wrap items-center gap-3">
    <Segmented
      label="Show"
      options={[
        { value: 'review', label: 'Needs review' },
        { value: 'search', label: 'Search labels' },
      ]}
      value={mode}
      onchange={(v) => {
        mode = v as 'review' | 'search';
        items = [];
        void load();
      }}
    />
    {#if mode === 'review'}
      <select class="select max-w-44" aria-label="Layer" bind:value={layer} onchange={() => load()}>
        <option value="">All layers</option>
        {#each LAYERS as l (l.value)}
          <option value={l.value}>{l.label}</option>
        {/each}
      </select>
      <label class="flex items-center gap-2 text-meta text-fg-2">
        Confidence under {Math.round(threshold * 100)}%
        <input
          type="range"
          class="range w-40"
          min="0.1"
          max="1"
          step="0.05"
          bind:value={threshold}
          {@attach rangeFill(threshold)}
          onchange={() => load()}
        />
      </label>
    {:else}
      <input
        class="input max-w-sm"
        type="search"
        aria-label="Search all labels"
        placeholder="Words, sounds or names"
        bind:value={search}
        oninput={searchSoon}
      />
    {/if}
  </div>

  {#if problem}
    <ErrorState message={problem} onretry={() => load()} />
  {:else if loading && !items.length}
    <Skeleton count={4} height="h-16" />
  {:else if !items.length}
    {#if mode === 'review'}
      <EmptyState
        icon="circle-check"
        title="Nothing to review"
        description="No model label is under this confidence."
      />
    {:else}
      <EmptyState
        icon="search"
        title={search.trim() ? 'No labels match' : 'Type to search every recording'}
      />
    {/if}
  {:else}
    <ReviewList bind:items review={mode === 'review'} onempty={() => load()} />
    {#if cursor}
      <div class="mt-4 text-center">
        <button type="button" class="btn" disabled={loading} onclick={() => load(true)}>
          Load more
        </button>
      </div>
    {/if}
  {/if}
</PageShell>
