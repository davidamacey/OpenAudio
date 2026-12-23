<!-- Pick recordings from the library to put in a collection. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import { addToCollection } from '#lib/api/collections.js';
  import type { Recording } from '#lib/api/models.js';
  import { listRecordings } from '#lib/api/recordings.js';
  import { formatTime, plural } from '#lib/format.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import Modal from '../Modal.svelte';
  import ErrorState from '../ui/ErrorState.svelte';
  import Skeleton from '../ui/Skeleton.svelte';

  let {
    collectionId,
    onadded,
    onclose,
  }: { collectionId: string; onadded: () => void; onclose: () => void } = $props();

  let found = $state<Recording[]>([]);
  /** The server has more matches than the list holds. */
  let cut = $state(false);
  let picked = $state<string[]>([]);
  let search = $state('');
  let loading = $state(true);
  let problem = $state('');
  let request = 0;

  const offered = $derived(found.filter((r) => !r.collection_ids.includes(collectionId)));

  async function load() {
    const mine = ++request;
    loading = true;
    try {
      const res = await listRecordings({ q: search.trim(), status: 'ready', limit: 100 });
      if (mine !== request) return;
      found = res.items;
      cut = !!res.next_cursor;
      problem = '';
    } catch (err) {
      if (mine === request) problem = errorText(err);
    } finally {
      if (mine === request) loading = false;
    }
  }

  onMount(() => {
    void load();
  });

  async function add() {
    if (!picked.length) return;
    try {
      await addToCollection(collectionId, picked);
      toast.success(`Added ${plural(picked.length, 'recording')}`);
      onadded();
      onclose();
    } catch (err) {
      toast.error(errorText(err));
    }
  }
</script>

<Modal title="Add recordings" wide {onclose}>
  <div class="space-y-3">
    <input
      class="input"
      type="search"
      aria-label="Search recordings"
      placeholder="Search by name"
      bind:value={search}
      oninput={load}
    />
    {#if problem}
      <ErrorState message={problem} onretry={load} />
    {:else if loading && !found.length}
      <Skeleton count={2} height="h-12" />
    {:else if !offered.length}
      <p class="text-body text-fg-3">No other recordings to add.</p>
    {:else}
      <ul class="space-y-1">
        {#each offered as r (r.id)}
          <li>
            <label class="flex min-h-9 items-center gap-2 rounded-control px-2 hover:bg-surface-2">
              <input type="checkbox" bind:group={picked} value={r.id} />
              <span class="min-w-0 flex-1 truncate text-body">{r.name}</span>
              <span class="text-meta text-fg-3">{formatTime(r.duration_s ?? 0)}</span>
            </label>
          </li>
        {/each}
      </ul>
    {/if}
    {#if cut}
      <p class="text-meta text-fg-3">Only the newest 100 matches are listed. Search by name.</p>
    {/if}
    <div class="flex justify-end gap-2">
      <button type="button" class="btn" onclick={onclose}>Cancel</button>
      <button type="button" class="btn btn-primary" aria-disabled={!picked.length} onclick={add}>
        Add {picked.length || ''}
      </button>
    </div>
  </div>
</Modal>
