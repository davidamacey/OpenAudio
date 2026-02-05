<script lang="ts">
  import { onMount } from "svelte";
  import { goto } from "$app/navigation";
  import {
    Plus,
    Search,
    FileAudio,
    Trash2,
    MoreVertical,
    FolderOpen,
  } from "lucide-svelte";
  import Button from "$components/common/Button.svelte";
  import Modal from "$components/common/Modal.svelte";
  import { collectionsStore } from "$lib/stores/collections";
  import { formatDuration, getRelativeTime } from "$lib/utils/time";
  import { toast } from "$components/common/Toast.svelte";

  let searchQuery = $state("");
  let createModalOpen = $state(false);
  let newCollectionName = $state("");
  let deleteModalOpen = $state(false);
  let collectionToDelete = $state<string | null>(null);
  let openMenuId = $state<string | null>(null);

  const filteredCollections = $derived(
    searchQuery
      ? collectionsStore.collections.filter((c) =>
          c.name.toLowerCase().includes(searchQuery.toLowerCase()),
        )
      : collectionsStore.collections,
  );

  onMount(() => {
    collectionsStore.loadCollections();
  });

  async function createCollection() {
    if (!newCollectionName.trim()) return;

    const collection = await collectionsStore.create({
      name: newCollectionName.trim(),
    });

    if (collection) {
      toast.success("Collection created", `"${collection.name}" is ready`);
      createModalOpen = false;
      newCollectionName = "";
      goto(`/collections/${collection.id}`);
    }
  }

  async function deleteCollection() {
    if (!collectionToDelete) return;

    const success = await collectionsStore.remove(collectionToDelete);

    if (success) {
      toast.success("Collection deleted");
    }

    deleteModalOpen = false;
    collectionToDelete = null;
  }

  function openDeleteModal(id: string) {
    collectionToDelete = id;
    deleteModalOpen = true;
    openMenuId = null;
  }
</script>

<svelte:head>
  <title>Collections - OpenAudio</title>
</svelte:head>

<div class="container mx-auto px-4 py-8">
  <!-- Header -->
  <div
    class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-8"
  >
    <div>
      <h1 class="text-2xl font-bold text-white">Collections</h1>
      <p class="text-gray-400 mt-1">Manage your audio collections</p>
    </div>

    <Button onclick={() => (createModalOpen = true)}>
      {#snippet icon()}
        <Plus class="w-4 h-4" />
      {/snippet}
      New Collection
    </Button>
  </div>

  <!-- Search -->
  <div class="relative mb-6">
    <Search
      class="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400"
    />
    <input
      type="text"
      placeholder="Search collections..."
      bind:value={searchQuery}
      class="input pl-10"
    />
  </div>

  <!-- Collections Grid -->
  {#if collectionsStore.isLoading && collectionsStore.collections.length === 0}
    <div class="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
      {#each Array(6) as _}
        <div class="card p-6 animate-pulse">
          <div class="h-6 bg-gray-700 rounded w-3/4 mb-4"></div>
          <div class="h-4 bg-gray-700 rounded w-1/2 mb-2"></div>
          <div class="h-4 bg-gray-700 rounded w-1/3"></div>
        </div>
      {/each}
    </div>
  {:else if filteredCollections.length > 0}
    <div class="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
      {#each filteredCollections as collection (collection.id)}
        <div class="card group relative overflow-hidden">
          <a
            href="/collections/{collection.id}"
            class="block p-6 hover:bg-gray-800/50 transition-colors"
          >
            <div class="flex items-start justify-between mb-4">
              <div class="p-2 bg-primary-500/10 rounded-lg">
                <FolderOpen class="w-5 h-5 text-primary-400" />
              </div>

              <button
                type="button"
                class="p-1.5 rounded-lg opacity-0 group-hover:opacity-100 hover:bg-gray-700 text-gray-400 hover:text-white transition-all"
                onclick={(e) => {
                  e.preventDefault();
                  openMenuId =
                    openMenuId === collection.id ? null : collection.id;
                }}
                aria-label="Collection options"
              >
                <MoreVertical class="w-4 h-4" />
              </button>
            </div>

            <h3 class="font-semibold text-white truncate mb-2">
              {collection.name}
            </h3>

            {#if collection.description}
              <p class="text-sm text-gray-400 truncate-2 mb-3">
                {collection.description}
              </p>
            {/if}

            <div class="flex items-center gap-4 text-xs text-gray-500">
              <div class="flex items-center gap-1">
                <FileAudio class="w-3.5 h-3.5" />
                <span
                  >{collection.files.length} file{collection.files.length === 1
                    ? ""
                    : "s"}</span
                >
              </div>

              {#if collection.files.length > 0}
                <span
                  >{formatDuration(
                    Math.max(...collection.files.map((f) => f.duration)),
                  )}</span
                >
              {/if}
            </div>

            <div
              class="mt-4 pt-4 border-t border-gray-700/50 text-xs text-gray-500"
            >
              Updated {getRelativeTime(collection.updatedAt)}
            </div>
          </a>

          <!-- Context Menu -->
          {#if openMenuId === collection.id}
            <div
              class="absolute right-4 top-16 w-40 py-1 bg-gray-800 border border-gray-700 rounded-lg shadow-xl z-10"
            >
              <button
                type="button"
                class="flex items-center gap-2 w-full px-3 py-2 text-sm text-red-400 hover:bg-gray-700"
                onclick={() => openDeleteModal(collection.id)}
              >
                <Trash2 class="w-4 h-4" />
                Delete
              </button>
            </div>
          {/if}
        </div>
      {/each}
    </div>

    <!-- Load More -->
    {#if collectionsStore.hasMore}
      <div class="text-center mt-8">
        <Button
          variant="secondary"
          onclick={() => collectionsStore.loadMore()}
          loading={collectionsStore.isLoading}
        >
          Load more
        </Button>
      </div>
    {/if}
  {:else}
    <div class="card p-12 text-center">
      <div class="p-4 bg-gray-800 rounded-full w-fit mx-auto mb-4">
        <FolderOpen class="w-8 h-8 text-gray-400" />
      </div>
      <h3 class="text-lg font-medium text-white mb-2">No collections found</h3>
      <p class="text-gray-400 mb-6">
        {searchQuery
          ? "Try a different search term"
          : "Create your first collection to get started"}
      </p>
      {#if !searchQuery}
        <Button onclick={() => (createModalOpen = true)}>
          {#snippet icon()}
            <Plus class="w-4 h-4" />
          {/snippet}
          Create Collection
        </Button>
      {/if}
    </div>
  {/if}
</div>

<!-- Create Modal -->
<Modal bind:open={createModalOpen} title="Create Collection">
  <div class="space-y-4">
    <div>
      <label class="block text-sm text-gray-400 mb-2" for="collectionName">
        Collection Name
      </label>
      <input
        id="collectionName"
        type="text"
        placeholder="My Audio Collection"
        bind:value={newCollectionName}
        class="input"
        onkeydown={(e) => e.key === "Enter" && createCollection()}
      />
    </div>
  </div>

  {#snippet footer()}
    <Button variant="secondary" onclick={() => (createModalOpen = false)}>
      Cancel
    </Button>
    <Button onclick={createCollection} disabled={!newCollectionName.trim()}>
      Create
    </Button>
  {/snippet}
</Modal>

<!-- Delete Confirmation Modal -->
<Modal bind:open={deleteModalOpen} title="Delete Collection">
  <p class="text-gray-300">
    Are you sure you want to delete this collection? This action cannot be
    undone.
  </p>

  {#snippet footer()}
    <Button variant="secondary" onclick={() => (deleteModalOpen = false)}>
      Cancel
    </Button>
    <Button variant="danger" onclick={deleteCollection}>Delete</Button>
  {/snippet}
</Modal>

<svelte:window onclick={() => (openMenuId = null)} />
