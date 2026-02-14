<script lang="ts">
  import { Scissors, Loader2 } from "lucide-svelte";
  import { startSeparation } from "$lib/api/analysis";
  import { separationsStore } from "$lib/stores/separations.svelte";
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
  }

  let { collectionId, files = [], defaultFileId }: Props = $props();

  let query = $state("");
  let isSeparating = $state(false);
  let selectedFileId = $state("");

  $effect(() => {
    selectedFileId = defaultFileId ?? files[0]?.id ?? "";
  });

  const pendingForFile = $derived(
    separationsStore.pendingForFile(selectedFileId),
  );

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
        trimmed,
        {
          startTime: hasSelection ? (selectionStart ?? undefined) : undefined,
          endTime: hasSelection ? (selectionEnd ?? undefined) : undefined,
          modelSize: settingsStore.analysisModels.separation.samModelSize,
          chunkDuration: settingsStore.analysisModels.separation.chunkDuration,
        },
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

  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter") {
      event.preventDefault();
      handleSeparate();
    }
  }

  const isDisabled = $derived(isSeparating);
</script>

<div
  class="flex flex-col gap-1 px-4 py-1.5 bg-gray-800/30 border-t border-gray-700/50"
>
  <div class="flex items-center gap-2">
    <Scissors class="w-3.5 h-3.5 text-teal-500 flex-shrink-0" />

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
        : 'Describe a sound to separate (e.g. "speech", "drums", "guitar")...'}
      class="flex-1 bg-gray-700/50 border border-gray-600 rounded px-2 py-0.5 text-sm text-white
             placeholder-gray-500 focus:outline-none focus:border-primary-500"
      disabled={isDisabled}
    />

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
        Separate
      {/if}
    </button>
  </div>

  <!-- Pending separation prompts -->
  {#if pendingForFile.length > 0}
    <div class="flex flex-wrap gap-1 pl-5">
      {#each pendingForFile as pending (pending.taskId)}
        <div
          class="flex items-center gap-1 px-1.5 py-0.5 bg-teal-500/10 border border-teal-500/20 rounded text-[10px] text-teal-400"
        >
          <Loader2 class="w-2.5 h-2.5 animate-spin" />
          <span>"{pending.textPrompt}"</span>
        </div>
      {/each}
    </div>
  {/if}
</div>
