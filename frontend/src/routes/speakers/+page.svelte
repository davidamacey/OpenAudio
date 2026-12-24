<script lang="ts">
  import { onMount } from 'svelte';
  import { focusMain } from '#lib/announce.svelte.js';
  import { errorText } from '#lib/api/client.js';
  import { isStaleCursor } from '#lib/api/paging.js';
  import type { Identity } from '#lib/api/models.js';
  import {
    createIdentity,
    deleteIdentities,
    listIdentities,
    mergeIdentities,
  } from '#lib/api/speakers.js';
  import BulkBar from '#lib/components/BulkBar.svelte';
  import ConfirmDialog from '#lib/components/ConfirmDialog.svelte';
  import Modal from '#lib/components/Modal.svelte';
  import IdentityDrawer from '#lib/components/speakers/IdentityDrawer.svelte';
  import OldVoiceprints from '#lib/components/speakers/OldVoiceprints.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import Icon from '#lib/components/ui/Icon.svelte';
  import PageHeader from '#lib/components/ui/PageHeader.svelte';
  import PageShell from '#lib/components/ui/PageShell.svelte';
  import Skeleton from '#lib/components/ui/Skeleton.svelte';
  import { plural } from '#lib/format.js';
  import { Selection } from '#lib/selection.svelte.js';
  import { limitsStore } from '#lib/stores/limits.svelte.js';
  import { toast } from '#lib/stores/toast.svelte.js';

  const peopleCount = (n: number) => `${n} ${n === 1 ? 'person' : 'people'}`;

  let people = $state<Identity[]>([]);
  let cursor = $state<string | null>(null);
  let loading = $state(true);
  let problem = $state('');
  let search = $state('');
  let openId = $state('');
  let dialog = $state<'' | 'new' | 'merge' | 'delete'>('');
  let newName = $state('');
  let target = $state('');
  let doomed = $state<Identity[]>([]);
  let request = 0;
  const selection = new Selection();
  const open = $derived(people.find((p) => p.id === openId));
  const picked = $derived(people.filter((p) => selection.has(p.id)));

  async function load(more = false) {
    const mine = ++request;
    loading = true;
    problem = '';
    try {
      const res = await listIdentities(more ? (cursor ?? undefined) : undefined, search.trim());
      if (mine !== request) return;
      people = more ? [...people, ...res.items] : res.items;
      cursor = res.next_cursor ?? null;
      selection.keep(people.map((p) => p.id));
    } catch (err) {
      if (mine !== request) return;
      if (more && isStaleCursor(err)) return await load();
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

  async function create() {
    if (!newName.trim()) return;
    try {
      await createIdentity(newName.trim());
      newName = '';
      dialog = '';
      await load();
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  async function merge() {
    const sources = picked.map((p) => p.id).filter((id) => id !== target);
    dialog = '';
    try {
      await mergeIdentities(target, sources);
      toast.success('People merged');
      selection.clear();
      await load();
      focusMain();
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  async function remove() {
    const list = doomed;
    dialog = '';
    openId = '';
    try {
      const deleted = await deleteIdentities(
        list.map((p) => p.id),
        limitsStore.current.max_bulk_delete
      );
      toast.success(`${peopleCount(deleted)} deleted`);
    } catch (err) {
      toast.error(errorText(err));
    }
    selection.clear();
    await load();
    focusMain();
  }
</script>

<PageShell title="Speakers">
  <PageHeader title="Speakers" description="People recognised across your recordings.">
    {#snippet actions()}
      <button type="button" class="btn btn-primary" onclick={() => (dialog = 'new')}>
        <Icon name="user-plus" /> New person
      </button>
    {/snippet}
  </PageHeader>

  <OldVoiceprints />

  <input
    class="input mb-4 max-w-xs"
    type="search"
    aria-label="Search people"
    placeholder="Search by name"
    bind:value={search}
    oninput={searchSoon}
  />

  {#if problem}
    <ErrorState message={problem} onretry={() => load()} />
  {:else if loading && !people.length}
    <Skeleton count={6} />
  {:else if !people.length}
    <EmptyState
      icon={search ? 'search' : 'users'}
      title={search ? 'Nobody matches' : 'No people yet'}
      description={search
        ? undefined
        : 'Open a recording, analyze it and use New person on the Speakers tab.'}
    >
      {#snippet action()}
        {#if !search}<a href="/library" class="btn btn-primary">Go to the library</a>{/if}
      {/snippet}
    </EmptyState>
  {:else}
    <div class="card-grid">
      {#each people as person (person.id)}
        <article
          class="surface flex flex-col gap-2 p-3 {selection.has(person.id)
            ? 'ring-2 ring-accent'
            : ''}"
          data-testid="person"
        >
          <div class="flex items-start gap-2">
            <input
              type="checkbox"
              class="mt-1"
              checked={selection.has(person.id)}
              onchange={() => selection.toggle(person.id)}
              aria-label="Select {person.name}"
            />
            <h2 class="min-w-0 flex-1 truncate text-title font-semibold">{person.name}</h2>
            {#if person.verified}<span class="chip chip-success">Checked</span>{/if}
          </div>
          <p class="text-meta text-fg-3">{plural(person.appearance_count, 'appearance')}</p>
          {#if person.notes}<p class="line-clamp-2 text-body text-fg-2">{person.notes}</p>{/if}
          <button
            aria-label="Details of {person.name}"
            type="button"
            class="btn-sm mt-auto self-start"
            onclick={() => (openId = person.id)}
          >
            Details
          </button>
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

  <BulkBar {selection} all={people.map((p) => p.id)}>
    {#snippet actions()}
      <button
        type="button"
        class="btn-sm"
        aria-disabled={picked.length < 2}
        onclick={() => {
          if (picked.length < 2) return;
          target = picked[0].id;
          dialog = 'merge';
        }}
      >
        <Icon name="combine" size={14} /> Merge
      </button>
      <button
        type="button"
        class="btn-sm btn-danger"
        onclick={() => {
          doomed = picked;
          dialog = 'delete';
        }}
      >
        <Icon name="trash-2" size={14} /> Delete
      </button>
    {/snippet}
  </BulkBar>
</PageShell>

{#if open}
  <IdentityDrawer
    identity={open}
    onchange={(next) => (people = people.map((p) => (p.id === next.id ? next : p)))}
    ondelete={() => {
      doomed = [open];
      openId = '';
      dialog = 'delete';
    }}
    onclose={() => (openId = '')}
  />
{/if}

{#if dialog === 'new'}
  <Modal title="New person" onclose={() => (dialog = '')}>
    <form
      class="space-y-3"
      onsubmit={(e) => {
        e.preventDefault();
        void create();
      }}
    >
      <label class="label">
        Name
        <input class="input mt-1" bind:value={newName} required maxlength="200" />
      </label>
      <div class="flex justify-end gap-2">
        <button type="button" class="btn" onclick={() => (dialog = '')}>Cancel</button>
        <button type="submit" class="btn btn-primary" aria-disabled={!newName.trim()}>
          Create
        </button>
      </div>
    </form>
  </Modal>
{:else if dialog === 'merge'}
  <Modal title="Merge {picked.length} people" onclose={() => (dialog = '')}>
    <label class="label">
      Keep this one
      <select class="select mt-1" bind:value={target}>
        {#each picked as p (p.id)}
          <option value={p.id}>{p.name}</option>
        {/each}
      </select>
    </label>
    <p class="mt-2 text-meta text-fg-2">
      The others' recordings move to this person. This cannot be undone.
    </p>
    <div class="mt-4 flex justify-end gap-2">
      <button type="button" class="btn" onclick={() => (dialog = '')}>Cancel</button>
      <button type="button" class="btn btn-danger" onclick={merge}>Merge</button>
    </div>
  </Modal>
{:else if dialog === 'delete'}
  <ConfirmDialog
    title="Delete {peopleCount(doomed.length)}?"
    message="Their recordings and labels stay; the speakers are no longer linked."
    items={doomed.map((p) => p.name)}
    onconfirm={remove}
    oncancel={() => (dialog = '')}
  />
{/if}
