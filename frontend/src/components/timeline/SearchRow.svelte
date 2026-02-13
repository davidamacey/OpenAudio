<script lang="ts">
  import { Search, Scissors, Loader2, Sparkles } from "lucide-svelte";
  import { startSeparation, startEnhancement } from "$lib/api/analysis";
  import { separationsStore } from "$lib/stores/separations.svelte";
  import { enhancementsStore } from "$lib/stores/enhancements.svelte";
  import { selectionStore } from "$lib/stores/selection.svelte";
  import { settingsStore } from "$lib/stores/settings.svelte";
  import { formatDuration } from "$lib/utils/time";
  import { toast } from "$components/common/Toast.svelte";

  interface FileOption {
    id: string;
    filename: string;
  }

  interface Props {
    collectionId: string;
    files?: FileOption[];
    defaultFileId?: string;
    onsearch?: (query: string, models: string[]) => void | Promise<void>;
  }

  let { collectionId, files = [], defaultFileId, onsearch }: Props = $props();

  let query = $state("");
  let isSearching = $state(false);
  let isSeparating = $state(false);
  let isEnhancing = $state(false);
  let selectedFileId = $state("");

  $effect(() => {
    selectedFileId = defaultFileId ?? files[0]?.id ?? "";
  });

  const pendingForFile = $derived(
    separationsStore.pendingForFile(selectedFileId),
  );

  const pendingEnhancement = $derived(
    enhancementsStore.pendingForFile(selectedFileId).length > 0,
  );

  async function handleSearch() {
    if (!query.trim()) return;

    isSearching = true;
    try {
      await onsearch?.(query.trim(), []);
    } finally {
      isSearching = false;
    }
  }

  const hasSelection = $derived(selectionStore.hasSelection);
  const selectionStart = $derived(selectionStore.start);
  const selectionEnd = $derived(selectionStore.end);

  async function handleSeparate() {
    const trimmed = query.trim();
    if (!trimmed || !selectedFileId) return;

    isSeparating = true;
    try {
      const response = await startSeparation(
        selectedFileId,
        "sam_audio",
        trimmed,
        hasSelection ? (selectionStart ?? undefined) : undefined,
        hasSelection ? (selectionEnd ?? undefined) : undefined,
      );
      separationsStore.addPending(response.task_id, trimmed, selectedFileId);
      query = "";
      const regionInfo = hasSelection
        ? ` (${formatDuration(selectionStart ?? 0)} - ${formatDuration(selectionEnd ?? 0)})`
        : "";
      toast.success("Separation started", `Separating "${trimmed}"${regionInfo}...`);
    } catch (err) {
      toast.error(
        "Separation failed",
        err instanceof Error ? err.message : "Unknown error",
      );
    } finally {
      isSeparating = false;
    }
  }

  async function handleEnhance() {
    if (!selectedFileId) return;

    isEnhancing = true;
    try {
      const noiseReduction =
        settingsStore.analysisModels.enhancement.noiseReduction;
      const response = await startEnhancement(selectedFileId, noiseReduction);
      enhancementsStore.addPending(response.task_id, selectedFileId);
      toast.success("Enhancement started", "Enhancing audio...");
    } catch (err) {
      toast.error(
        "Enhancement failed",
        err instanceof Error ? err.message : "Unknown error",
      );
    } finally {
      isEnhancing = false;
    }
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter") {
      event.preventDefault();
      handleSearch();
    }
  }

  const isDisabled = $derived(isSearching || isSeparating || isEnhancing);
</script>

<div
  class="flex flex-col gap-1 px-4 py-1.5 bg-gray-800/30 border-t border-gray-700/50"
>
  <div class="flex items-center gap-2">
    <Search class="w-3.5 h-3.5 text-gray-500 flex-shrink-0" />

    {#if files.length > 1}
      <select
        bind:value={selectedFileId}
        class="bg-gray-700/50 border border-gray-600 rounded px-1.5 py-0.5 text-xs text-gray-300
               focus:outline-none focus:border-primary-500 max-w-[120px]"
        disabled={isDisabled}
      >
        {#each files as file (file.id)}
          <option value={file.id}>{file.filename}</option>
        {/each}
      </select>
    {/if}

    {#if hasSelection}
      <span class="text-[10px] text-amber-400/80 flex-shrink-0">
        {formatDuration(selectionStart ?? 0)}-{formatDuration(selectionEnd ?? 0)}
      </span>
    {/if}

    <input
      type="text"
      bind:value={query}
      onkeydown={handleKeyDown}
      placeholder={hasSelection
        ? `Separate selected region (${formatDuration(selectionStart ?? 0)}-${formatDuration(selectionEnd ?? 0)})...`
        : 'Search audio or separate a sound (e.g. "speech", "drums")...'}
      class="flex-1 bg-gray-700/50 border border-gray-600 rounded px-2 py-0.5 text-sm text-white
             placeholder-gray-500 focus:outline-none focus:border-primary-500"
      disabled={isDisabled}
    />

    <button
      type="button"
      class="px-2.5 py-0.5 text-xs font-medium rounded bg-primary-600 hover:bg-primary-700
             text-white transition-colors disabled:opacity-50"
      onclick={handleSearch}
      disabled={isDisabled || !query.trim()}
    >
      {#if isSearching}
        <Loader2 class="w-3 h-3 animate-spin inline" />
      {:else}
        Search
      {/if}
    </button>

    <button
      type="button"
      class="px-2.5 py-0.5 text-xs font-medium rounded bg-teal-600 hover:bg-teal-700
             text-white transition-colors disabled:opacity-50"
      onclick={handleSeparate}
      disabled={isDisabled || !query.trim() || !selectedFileId}
      title="Separate this sound using SAM Audio"
    >
      {#if isSeparating}
        <Loader2 class="w-3 h-3 animate-spin inline" />
      {:else}
        <Scissors class="w-3 h-3 inline" />
        Separate
      {/if}
    </button>

    <button
      type="button"
      class="px-2.5 py-0.5 text-xs font-medium rounded bg-amber-600 hover:bg-amber-700
             text-white transition-colors disabled:opacity-50"
      onclick={handleEnhance}
      disabled={isDisabled || !selectedFileId || pendingEnhancement}
      title="Enhance audio with DeepFilterNet"
    >
      {#if isEnhancing}
        <Loader2 class="w-3 h-3 animate-spin inline" />
      {:else}
        <Sparkles class="w-3 h-3 inline" />
        Enhance
      {/if}
    </button>
  </div>

  <!-- Pending separation prompts -->
  {#if pendingForFile.length > 0 || pendingEnhancement}
    <div class="flex flex-wrap gap-1 pl-5">
      {#each pendingForFile as pending (pending.taskId)}
        <div
          class="flex items-center gap-1 px-1.5 py-0.5 bg-teal-500/10 border border-teal-500/20 rounded text-[10px] text-teal-400"
        >
          <Loader2 class="w-2.5 h-2.5 animate-spin" />
          <span>"{pending.textPrompt}"</span>
        </div>
      {/each}
      {#if pendingEnhancement}
        <div
          class="flex items-center gap-1 px-1.5 py-0.5 bg-amber-500/10 border border-amber-500/20 rounded text-[10px] text-amber-400"
        >
          <Loader2 class="w-2.5 h-2.5 animate-spin" />
          <span>Enhancing...</span>
        </div>
      {/if}
    </div>
  {/if}
</div>
