<!--
  Search by a description, or for more like a stretch of a recording. What is searched for lives in
  the URL, so Back returns to it.
-->
<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { announce } from '#lib/announce.svelte.js';
  import { errorText } from '#lib/api/client.js';
  import { listCollections } from '#lib/api/collections.js';
  import type { Collection, SearchItem } from '#lib/api/models.js';
  import { getRecording } from '#lib/api/recordings.js';
  import { searchByText, searchSimilar } from '#lib/api/search.js';
  import { formatTime, plural } from '#lib/format.js';
  import EmptyState from '../ui/EmptyState.svelte';
  import ErrorState from '../ui/ErrorState.svelte';
  import Icon from '../ui/Icon.svelte';
  import Skeleton from '../ui/Skeleton.svelte';
  import SearchResultCard from './SearchResultCard.svelte';

  const q = $derived(page.url.searchParams.get('q') ?? '');
  const collection = $derived(page.url.searchParams.get('collection') ?? '');
  const similarId = $derived(page.url.searchParams.get('similar') ?? '');
  const start = $derived(Number(page.url.searchParams.get('start')));
  const end = $derived(Number(page.url.searchParams.get('end')));

  let text = $state(untrack(() => q));
  let chosen = $state(untrack(() => collection));
  let collections = $state.raw<Collection[]>([]);
  let items = $state.raw<SearchItem[] | null>(null);
  let sourceName = $state('');
  let loading = $state(false);
  let problem = $state('');
  let request = 0;

  async function load() {
    const mine = ++request;
    problem = '';
    items = null;
    loading = !!(similarId || q);
    if (!loading) return;
    try {
      const res = similarId
        ? await searchSimilar({ recording_id: similarId, start_s: start, end_s: end, limit: 30 })
        : await searchByText(q, collection);
      if (mine !== request) return;
      items = res.items;
      announce(`${plural(res.items.length, 'recording')} found`);
    } catch (err) {
      if (mine === request) problem = errorText(err);
    } finally {
      if (mine === request) loading = false;
    }
  }

  $effect(() => {
    void [q, collection, similarId, start, end];
    untrack(() => void load());
  });

  $effect(() => {
    const id = similarId;
    sourceName = '';
    if (!id) return;
    getRecording(id).then(
      (r) => r.id === similarId && (sourceName = r.name),
      () => {}
    );
  });

  onMount(() => {
    listCollections().then(
      (res) => (collections = res.items),
      () => {}
    );
  });

  function submit() {
    const wanted = text.trim();
    if (!wanted) return;
    if (wanted === q && chosen === collection && !similarId) return void load();
    const url = new URL('/search', page.url.href);
    url.searchParams.set('q', wanted);
    if (chosen) url.searchParams.set('collection', chosen);
    void goto(url, { reset: false });
  }
</script>

<form
  class="mb-4 space-y-2"
  onsubmit={(e) => {
    e.preventDefault();
    submit();
  }}
>
  <div class="flex flex-wrap gap-2">
    <input
      class="input max-w-md min-w-0 flex-1"
      type="search"
      aria-label="Describe the sound"
      placeholder="A dog barks near traffic."
      maxlength="300"
      bind:value={text}
    />
    <select class="select max-w-48" aria-label="Collection" bind:value={chosen}>
      <option value="">All collections</option>
      {#each collections as c (c.id)}
        <option value={c.id}>{c.name}</option>
      {/each}
    </select>
    <button type="submit" class="btn btn-primary" aria-disabled={!text.trim()}>
      <Icon name="search" /> Search
    </button>
  </div>
  <p class="text-meta text-fg-3">Describe it like a caption: 'A dog barks near traffic.'</p>
</form>

{#if similarId}
  <div
    class="mb-4 flex flex-wrap items-center gap-2 rounded-card border border-accent-line bg-accent-soft p-3"
  >
    <Icon name="audio-lines" class="text-accent-text" />
    <p class="min-w-0 flex-1 text-body break-words">
      Sounds like {formatTime(start)} to {formatTime(end)} of
      <a class="text-accent-text underline" href="/r/{similarId}?t={start}">
        {sourceName || 'a recording'}
      </a>
    </p>
    <a class="btn-sm" href="/search">Clear</a>
  </div>
{/if}

{#if problem}
  <ErrorState message={problem} onretry={load} />
{:else if loading}
  <Skeleton count={6} />
{:else if !items}
  <EmptyState
    icon="search"
    title="Search by what you hear"
    description="Results list the recordings and the moments that sound like your description."
  />
{:else if !items.length}
  <EmptyState
    icon="search"
    title="Nothing sounds like that"
    description="Only recordings analyzed for search are found. Run Analyze, Search by description."
  />
{:else}
  <div class="card-grid">
    {#each items as item (item.recording.id)}
      <SearchResultCard {item} />
    {/each}
  </div>
{/if}
