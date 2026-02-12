<script lang="ts">
  import { onMount } from "svelte";
  import {
    Search,
    FileAudio,
    Trash2,
    Upload,
    FolderPlus,
    MoreVertical,
    CheckSquare,
    Square,
    Folder,
    FolderOpen,
    ChevronDown,
    ChevronRight,
    Plus,
    Eye,
  } from "lucide-svelte";
  import Button from "$components/common/Button.svelte";
  import Modal from "$components/common/Modal.svelte";
  import FileDropzone from "$components/upload/FileDropzone.svelte";
  import { filesStore } from "$lib/stores/files.svelte";
  import { collectionsStore } from "$lib/stores/collections.svelte";
  import { formatDuration, getRelativeTime, formatFileSize } from "$lib/utils/time";
  import { toast } from "$components/common/Toast.svelte";
  import type { AudioFileItem } from "$lib/api/files";
  import { updateFile } from "$lib/api/files";
  import { goto } from "$app/navigation";

  let searchQuery = $state("");
  let selectedIds = $state<Set<string>>(new Set());
  let uploadModalOpen = $state(false);
  let deleteModalOpen = $state(false);
  let fileToDelete = $state<string | null>(null);
  let addToCollectionModalOpen = $state(false);
  let createFromSelectionModalOpen = $state(false);
  let createNewCollectionModalOpen = $state(false);
  let newCollectionName = $state("");
  let newStandaloneCollectionName = $state("");
  let openMenuId = $state<string | null>(null);
  let isUploading = $state(false);
  let filterCollectionId = $state("");
  let collectionsExpanded = $state(true);
  let deleteCollectionModalOpen = $state(false);
  let collectionToDelete = $state<string | null>(null);

  const filteredFiles = $derived.by(() => {
    let files = filesStore.files;

    // Filter by search query
    if (searchQuery) {
      files = files.filter(
        (f) =>
          f.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
          f.originalFilename.toLowerCase().includes(searchQuery.toLowerCase()),
      );
    }

    // Filter by collection
    if (filterCollectionId === "__none__") {
      files = files.filter((f) => !f.collectionId);
    } else if (filterCollectionId) {
      files = files.filter((f) => f.collectionId === filterCollectionId);
    }

    return files;
  });

  const allSelected = $derived(
    filteredFiles.length > 0 && filteredFiles.every((f) => selectedIds.has(f.id)),
  );

  onMount(async () => {
    await Promise.all([
      filesStore.loadFiles(),
      collectionsStore.loadCollections()
    ]);
  });

  function toggleSelect(fileId: string) {
    const next = new Set(selectedIds);
    if (next.has(fileId)) {
      next.delete(fileId);
    } else {
      next.add(fileId);
    }
    selectedIds = next;
  }

  function toggleSelectAll() {
    if (allSelected) {
      selectedIds = new Set();
    } else {
      selectedIds = new Set(filteredFiles.map((f) => f.id));
    }
  }

  async function handleUpload(files: File[]) {
    if (files.length === 0) return;
    isUploading = true;

    try {
      // Upload to Library (no collection)
      const uploaded = await filesStore.upload(files, undefined);
      if (uploaded.length > 0) {
        const duplicates = uploaded.filter((f) => f.isDuplicate);
        const newFiles = uploaded.filter((f) => !f.isDuplicate);

        if (duplicates.length > 0 && newFiles.length === 0) {
          toast.error(
            "Duplicate detected",
            `${duplicates.length} file${duplicates.length > 1 ? "s" : ""} already exist${duplicates.length === 1 ? "s" : ""} in the library`,
          );
        } else if (duplicates.length > 0) {
          toast.success(
            "Files uploaded to Library",
            `${newFiles.length} uploaded, ${duplicates.length} duplicate${duplicates.length > 1 ? "s" : ""} skipped`,
          );
        } else {
          toast.success(
            "Files uploaded to Library",
            `${newFiles.length} file${newFiles.length === 1 ? "" : "s"} ready for analysis`,
          );
        }
        uploadModalOpen = false;
      } else if (filesStore.error) {
        toast.error("Upload failed", filesStore.error);
      }
    } finally {
      isUploading = false;
    }
  }

  function handleCreateCollectionFromSelected() {
    if (selectedIds.size === 0) return;
    newCollectionName = "";
    createFromSelectionModalOpen = true;
  }

  async function createCollectionFromSelected() {
    if (!newCollectionName.trim() || selectedIds.size === 0) return;

    const collection = await collectionsStore.create({
      name: newCollectionName.trim(),
    });

    if (!collection) {
      toast.error("Failed to create collection", collectionsStore.error || "Unknown error");
      return;
    }

    let added = 0;
    for (const fileId of selectedIds) {
      try {
        await updateFile(fileId, { collection_id: collection.id });
        added++;
      } catch {
        // continue with remaining files
      }
    }

    if (added > 0) {
      toast.success(
        "Collection created",
        `"${collection.name}" with ${added} file${added === 1 ? "" : "s"}`,
      );
      filesStore.loadFiles();
      collectionsStore.loadCollections();
    }

    createFromSelectionModalOpen = false;
    newCollectionName = "";
    selectedIds = new Set();
  }

  function confirmDelete(fileId: string) {
    fileToDelete = fileId;
    deleteModalOpen = true;
    openMenuId = null;
  }

  async function handleDelete() {
    if (!fileToDelete) return;

    const success = await filesStore.remove(fileToDelete);
    if (success) {
      toast.success("File deleted");
      selectedIds.delete(fileToDelete);
      selectedIds = new Set(selectedIds);
    }
    deleteModalOpen = false;
    fileToDelete = null;
  }

  async function handleBulkDelete() {
    let deleted = 0;
    for (const id of selectedIds) {
      const success = await filesStore.remove(id);
      if (success) deleted++;
    }
    if (deleted > 0) {
      toast.success(`Deleted ${deleted} file${deleted === 1 ? "" : "s"}`);
    }
    selectedIds = new Set();
  }

  async function handleAddToCollection(collectionId: string) {
    let added = 0;
    for (const fileId of selectedIds) {
      try {
        await updateFile(fileId, { collection_id: collectionId });
        added++;
      } catch {
        // continue with remaining files
      }
    }
    if (added > 0) {
      toast.success(
        `Added ${added} file${added === 1 ? "" : "s"} to collection`,
      );
      filesStore.loadFiles();
    }
    addToCollectionModalOpen = false;
    selectedIds = new Set();
  }

  function formatFileInfo(file: AudioFileItem): string {
    const parts: string[] = [file.fileFormat.toUpperCase()];
    if (file.duration) parts.push(formatDuration(file.duration));
    if (file.sampleRate) parts.push(`${file.sampleRate} Hz`);
    if (file.channels) parts.push(`${file.channels}ch`);
    return parts.join(" · ");
  }

  async function createNewCollection() {
    if (!newStandaloneCollectionName.trim()) return;

    const collection = await collectionsStore.create({
      name: newStandaloneCollectionName.trim(),
    });

    if (collection) {
      toast.success("Collection created", `"${collection.name}" is ready`);
      createNewCollectionModalOpen = false;
      newStandaloneCollectionName = "";
    } else {
      toast.error(
        "Failed to create collection",
        collectionsStore.error || "An unexpected error occurred",
      );
    }
  }

  function confirmDeleteCollection(id: string) {
    collectionToDelete = id;
    deleteCollectionModalOpen = true;
  }

  async function handleDeleteCollection() {
    if (!collectionToDelete) return;
    const success = await collectionsStore.remove(collectionToDelete);
    if (success) {
      toast.success("Collection deleted");
    }
    deleteCollectionModalOpen = false;
    collectionToDelete = null;
  }

  async function handleRemoveFromCollection(fileId: string) {
    try {
      await updateFile(fileId, { collection_id: null });
      toast.success("Removed from collection");
      filesStore.loadFiles();
      collectionsStore.loadCollections();
    } catch {
      toast.error("Failed to remove from collection");
    }
    openMenuId = null;
  }
</script>

<svelte:head>
  <title>Library - OpenAudio</title>
</svelte:head>

<div class="container mx-auto px-4 py-8">
  <!-- Header -->
  <div
    class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-8"
  >
    <div>
      <h1 class="text-2xl font-bold text-white">Library</h1>
      <p class="text-gray-400 mt-1">
        {filesStore.total} total file{filesStore.total === 1 ? "" : "s"}
        {#if filterCollectionId}
          · Filtered by collection
        {/if}
      </p>
      <p class="text-xs text-gray-500 mt-1">
        Master list of all audio files. Organize files into collections for multi-track analysis.
      </p>
    </div>

    <Button onclick={() => (uploadModalOpen = true)}>
      {#snippet icon()}
        <Upload class="w-4 h-4" />
      {/snippet}
      Upload Files
    </Button>
  </div>

  <!-- Collections Section -->
  <div class="mb-6">
    <button
      type="button"
      class="flex items-center gap-2 text-sm font-medium text-gray-400 hover:text-white transition-colors mb-3"
      onclick={() => (collectionsExpanded = !collectionsExpanded)}
    >
      {#if collectionsExpanded}
        <ChevronDown class="w-4 h-4" />
      {:else}
        <ChevronRight class="w-4 h-4" />
      {/if}
      Collections ({collectionsStore.collections.length})
    </button>

    {#if collectionsExpanded}
      <div class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3">
        {#each collectionsStore.collections as collection (collection.id)}
          <a
            href="/view/{collection.id}?type=collection"
            class="card group p-4 hover:bg-gray-800/50 transition-colors block"
          >
            <div class="flex items-start justify-between mb-2">
              <div class="p-1.5 bg-primary-500/10 rounded-lg">
                <FolderOpen class="w-4 h-4 text-primary-400" />
              </div>
              <button
                type="button"
                class="p-1 rounded opacity-0 group-hover:opacity-100 hover:bg-gray-700 text-gray-400 hover:text-red-400 transition-all"
                onclick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  confirmDeleteCollection(collection.id);
                }}
                aria-label="Delete collection"
              >
                <Trash2 class="w-3.5 h-3.5" />
              </button>
            </div>
            <h3 class="text-sm font-medium text-white truncate">{collection.name}</h3>
            <div class="flex items-center gap-2 text-xs text-gray-500 mt-1">
              <span>{collection.fileCount} file{collection.fileCount === 1 ? "" : "s"}</span>
              {#if collection.totalDuration > 0}
                <span>&middot; {formatDuration(collection.totalDuration)}</span>
              {/if}
            </div>
          </a>
        {/each}

        <!-- New Collection card -->
        <button
          type="button"
          class="card p-4 border-dashed border-gray-700 hover:border-primary-500/50 hover:bg-gray-800/30 transition-colors flex flex-col items-center justify-center gap-2 min-h-[100px]"
          onclick={() => (createNewCollectionModalOpen = true)}
        >
          <Plus class="w-5 h-5 text-gray-500" />
          <span class="text-xs text-gray-500">New Collection</span>
        </button>
      </div>
    {/if}
  </div>

  <!-- Search + Filter + Bulk Actions -->
  <div class="flex flex-col sm:flex-row gap-4 mb-6">
    <div class="relative flex-1">
      <Search
        class="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400"
      />
      <input
        type="text"
        placeholder="Search files..."
        bind:value={searchQuery}
        class="input pl-10"
      />
    </div>

    <!-- Collection Filter -->
    <select
      class="input min-w-[200px]"
      bind:value={filterCollectionId}
    >
      <option value="">All Collections</option>
      <option value="__none__">Uncategorized</option>
      {#each collectionsStore.collections as collection (collection.id)}
        <option value={collection.id}>{collection.name}</option>
      {/each}
    </select>

    {#if selectedIds.size > 0}
      <div class="flex items-center gap-2">
        <span class="text-sm text-gray-400">
          {selectedIds.size} selected
        </span>
        <Button
          variant="primary"
          size="sm"
          onclick={handleCreateCollectionFromSelected}
        >
          {#snippet icon()}
            <FolderPlus class="w-4 h-4" />
          {/snippet}
          Create Collection
        </Button>
        <Button
          variant="secondary"
          size="sm"
          onclick={() => (addToCollectionModalOpen = true)}
        >
          Add to Existing
        </Button>
        <Button variant="danger" size="sm" onclick={handleBulkDelete}>
          {#snippet icon()}
            <Trash2 class="w-4 h-4" />
          {/snippet}
          Delete
        </Button>
      </div>
    {/if}
  </div>

  <!-- File List -->
  {#if filesStore.isLoading && filesStore.files.length === 0}
    <div class="space-y-3">
      {#each Array(6) as _}
        <div class="card p-4 animate-pulse">
          <div class="flex items-center gap-4">
            <div class="w-5 h-5 bg-gray-700 rounded"></div>
            <div class="w-10 h-10 bg-gray-700 rounded-lg"></div>
            <div class="flex-1">
              <div class="h-5 bg-gray-700 rounded w-1/3 mb-2"></div>
              <div class="h-4 bg-gray-700 rounded w-1/4"></div>
            </div>
          </div>
        </div>
      {/each}
    </div>
  {:else if filteredFiles.length > 0}
    <!-- Select All -->
    <div class="flex items-center gap-3 px-4 py-2 mb-2">
      <button
        type="button"
        class="text-gray-400 hover:text-white transition-colors"
        onclick={toggleSelectAll}
        aria-label={allSelected ? "Deselect all" : "Select all"}
      >
        {#if allSelected}
          <CheckSquare class="w-5 h-5 text-primary-400" />
        {:else}
          <Square class="w-5 h-5" />
        {/if}
      </button>
      <span class="text-xs text-gray-500 uppercase tracking-wider font-medium"
        >Name</span
      >
    </div>

    <div class="space-y-2">
      {#each filteredFiles as file (file.id)}
        <div
          class="card group relative flex items-center gap-4 p-4 hover:bg-gray-800/50 transition-colors cursor-pointer"
          onclick={() => goto(`/view/${file.id}`)}
          role="link"
          tabindex="0"
          onkeydown={(e) => { if (e.key === 'Enter') goto(`/view/${file.id}`); }}
        >
          <!-- Checkbox -->
          <button
            type="button"
            class="flex-shrink-0 text-gray-400 hover:text-white transition-colors"
            onclick={(e) => { e.stopPropagation(); toggleSelect(file.id); }}
            aria-label={selectedIds.has(file.id) ? "Deselect" : "Select"}
          >
            {#if selectedIds.has(file.id)}
              <CheckSquare class="w-5 h-5 text-primary-400" />
            {:else}
              <Square class="w-5 h-5" />
            {/if}
          </button>

          <!-- Icon -->
          <div class="flex-shrink-0 p-2 bg-primary-500/10 rounded-lg">
            <FileAudio class="w-5 h-5 text-primary-400" />
          </div>

          <!-- Info -->
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2">
              <p class="font-medium text-white truncate">{file.name}</p>
              {#if file.collectionId}
                {@const collection = collectionsStore.collections.find(c => c.id === file.collectionId)}
                {#if collection}
                  <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs bg-primary-500/10 text-primary-400 border border-primary-500/20">
                    <Folder class="w-3 h-3" />
                    {collection.name}
                  </span>
                {/if}
              {:else}
                <span class="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs bg-gray-700/50 text-gray-400">
                  Uncategorized
                </span>
              {/if}
            </div>
            <div class="flex items-center gap-3 text-xs text-gray-400 mt-1">
              <span>{formatFileInfo(file)}</span>
              <span class="text-gray-600">|</span>
              <span>{formatFileSize(file.fileSize)}</span>
            </div>
          </div>

          <!-- Date -->
          <div class="hidden sm:block text-xs text-gray-500">
            {getRelativeTime(file.createdAt)}
          </div>

          <!-- Actions -->
          <button
            type="button"
            class="flex-shrink-0 p-1.5 rounded-lg opacity-0 group-hover:opacity-100 hover:bg-gray-700 text-gray-400 hover:text-white transition-all"
            onclick={(e) => {
              e.stopPropagation();
              openMenuId = openMenuId === file.id ? null : file.id;
            }}
            aria-label="File options"
          >
            <MoreVertical class="w-4 h-4" />
          </button>

          <!-- Context Menu -->
          {#if openMenuId === file.id}
            <div
              class="absolute right-4 top-14 w-48 py-1 bg-gray-800 border border-gray-700 rounded-lg shadow-xl z-10"
            >
              <button
                type="button"
                class="flex items-center gap-2 w-full px-3 py-2 text-sm text-gray-300 hover:bg-gray-700"
                onclick={(e) => { e.stopPropagation(); goto(`/view/${file.id}`); }}
              >
                <Eye class="w-4 h-4" />
                Open
              </button>
              {#if file.collectionId}
                <button
                  type="button"
                  class="flex items-center gap-2 w-full px-3 py-2 text-sm text-gray-300 hover:bg-gray-700"
                  onclick={(e) => { e.stopPropagation(); handleRemoveFromCollection(file.id); }}
                >
                  <Folder class="w-4 h-4" />
                  Remove from collection
                </button>
              {/if}
              <button
                type="button"
                class="flex items-center gap-2 w-full px-3 py-2 text-sm text-red-400 hover:bg-gray-700"
                onclick={(e) => { e.stopPropagation(); confirmDelete(file.id); }}
              >
                <Trash2 class="w-4 h-4" />
                Delete
              </button>
            </div>
          {/if}
        </div>
      {/each}
    </div>
  {:else}
    <div class="card p-12 text-center">
      <div class="p-4 bg-gray-800 rounded-full w-fit mx-auto mb-4">
        <FileAudio class="w-8 h-8 text-gray-400" />
      </div>
      <h3 class="text-lg font-medium text-white mb-2">No files found</h3>
      <p class="text-gray-400 mb-6">
        {searchQuery
          ? "Try a different search term"
          : "Upload audio files to get started"}
      </p>
      {#if !searchQuery}
        <Button onclick={() => (uploadModalOpen = true)}>
          {#snippet icon()}
            <Upload class="w-4 h-4" />
          {/snippet}
          Upload Files
        </Button>
      {/if}
    </div>
  {/if}
</div>

<!-- Upload Modal -->
<Modal bind:open={uploadModalOpen} title="Upload Files" size="lg">
  <div class="mb-4">
    <p class="text-sm text-gray-400">
      Files will be added to your library. Organize them into collections for multi-track analysis.
    </p>
  </div>
  <FileDropzone onupload={handleUpload} disabled={isUploading} />
</Modal>

<!-- Delete Confirmation -->
<Modal bind:open={deleteModalOpen} title="Delete File">
  <p class="text-gray-300">
    Are you sure you want to delete this file? This action cannot be undone.
  </p>

  {#snippet footer()}
    <Button variant="secondary" onclick={() => (deleteModalOpen = false)}>
      Cancel
    </Button>
    <Button variant="danger" onclick={handleDelete}>Delete</Button>
  {/snippet}
</Modal>

<!-- Add to Existing Collection Modal -->
<Modal bind:open={addToCollectionModalOpen} title="Add to Existing Collection" size="md">
  <div class="space-y-2">
    {#if collectionsStore.collections.length > 0}
      <p class="text-sm text-gray-400 mb-4">
        Select a collection for {selectedIds.size} file{selectedIds.size === 1 ? "" : "s"}:
      </p>
      {#each collectionsStore.collections as collection (collection.id)}
        <button
          type="button"
          class="flex items-center gap-3 w-full p-3 rounded-lg text-left hover:bg-gray-700/50 transition-colors"
          onclick={() => handleAddToCollection(collection.id)}
        >
          <FolderPlus class="w-5 h-5 text-primary-400 flex-shrink-0" />
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium text-white truncate">
              {collection.name}
            </p>
            <p class="text-xs text-gray-400">
              {collection.fileCount} file{collection.fileCount === 1 ? "" : "s"}
            </p>
          </div>
        </button>
      {/each}
    {:else}
      <p class="text-gray-400 text-sm">
        No collections yet. Use "Create Collection" to group files for multi-track analysis.
      </p>
    {/if}
  </div>

  {#snippet footer()}
    <Button
      variant="secondary"
      onclick={() => (addToCollectionModalOpen = false)}
    >
      Cancel
    </Button>
  {/snippet}
</Modal>

<!-- Create Collection from Selection Modal -->
<Modal bind:open={createFromSelectionModalOpen} title="Create Collection">
  <div class="space-y-4">
    <p class="text-sm text-gray-400">
      Create a new collection with {selectedIds.size} selected file{selectedIds.size === 1 ? "" : "s"}.
    </p>
    <div>
      <label class="block text-sm text-gray-400 mb-2" for="newCollectionName">
        Collection Name
      </label>
      <input
        id="newCollectionName"
        type="text"
        placeholder="My Audio Collection"
        bind:value={newCollectionName}
        class="input"
        onkeydown={(e) => e.key === "Enter" && createCollectionFromSelected()}
      />
    </div>
  </div>

  {#snippet footer()}
    <Button variant="secondary" onclick={() => (createFromSelectionModalOpen = false)}>
      Cancel
    </Button>
    <Button onclick={createCollectionFromSelected} disabled={!newCollectionName.trim()}>
      Create
    </Button>
  {/snippet}
</Modal>

<!-- Create New Collection Modal -->
<Modal bind:open={createNewCollectionModalOpen} title="Create Collection">
  <div class="space-y-4">
    <div>
      <label class="block text-sm text-gray-400 mb-2" for="newCollName">
        Collection Name
      </label>
      <input
        id="newCollName"
        type="text"
        placeholder="My Audio Collection"
        bind:value={newStandaloneCollectionName}
        class="input"
        onkeydown={(e) => e.key === "Enter" && createNewCollection()}
      />
    </div>
  </div>

  {#snippet footer()}
    <Button variant="secondary" onclick={() => (createNewCollectionModalOpen = false)}>
      Cancel
    </Button>
    <Button onclick={createNewCollection} disabled={!newStandaloneCollectionName.trim()}>
      Create
    </Button>
  {/snippet}
</Modal>

<!-- Delete Collection Confirmation -->
<Modal bind:open={deleteCollectionModalOpen} title="Delete Collection">
  <p class="text-gray-300">
    Are you sure you want to delete this collection? Files will not be deleted.
  </p>

  {#snippet footer()}
    <Button variant="secondary" onclick={() => (deleteCollectionModalOpen = false)}>
      Cancel
    </Button>
    <Button variant="danger" onclick={handleDeleteCollection}>Delete</Button>
  {/snippet}
</Modal>

<svelte:window onclick={() => (openMenuId = null)} />
