<script lang="ts">
  import { Search, Loader2 } from "lucide-svelte";
  import { startSeparation } from "$lib/api/analysis";
  import { separationsStore } from "$lib/stores/separations.svelte";
  import { settingsStore } from "$lib/stores/settings.svelte";
  import { toast } from "$components/common/Toast.svelte";

  interface FileOption {
    id: string;
    filename: string;
  }

  interface Props {
    files: FileOption[];
    defaultFileId?: string;
  }

  let { files, defaultFileId }: Props = $props();

  let prompt = $state("");
  let isSubmitting = $state(false);
  let selectedFileId = $state("");

  $effect(() => {
    selectedFileId = defaultFileId ?? files[0]?.id ?? "";
  });

  const pendingForFile = $derived(
    separationsStore.pendingForFile(selectedFileId),
  );

  async function handleSubmit() {
    const trimmed = prompt.trim();
    if (!trimmed || !selectedFileId) return;

    isSubmitting = true;
    try {
      const response = await startSeparation(
        selectedFileId,
        trimmed,
        {
          modelSize: settingsStore.analysisModels.separation.samModelSize,
          chunkDuration: settingsStore.analysisModels.separation.chunkDuration,
        },
      );
      separationsStore.addPending(response.task_id, trimmed, selectedFileId);
      prompt = "";
      toast.success("Separation started", `Separating "${trimmed}"...`);
    } catch (err) {
      toast.error(
        "Separation failed",
        err instanceof Error ? err.message : "Unknown error",
      );
    } finally {
      isSubmitting = false;
    }
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter") {
      event.preventDefault();
      handleSubmit();
    }
  }
</script>

<div
  class="flex flex-col gap-1.5 px-4 py-2 bg-gray-800/20 border-t border-gray-700/50"
>
  <div class="flex items-center gap-2">
    <Search class="w-4 h-4 text-teal-500 flex-shrink-0" />

    {#if files.length > 1}
      <select
        bind:value={selectedFileId}
        class="bg-gray-700/50 border border-gray-600 rounded px-1.5 py-1 text-xs text-gray-300
               focus:outline-none focus:border-teal-500 max-w-[120px]"
      >
        {#each files as file (file.id)}
          <option value={file.id}>{file.filename}</option>
        {/each}
      </select>
    {/if}

    <input
      type="text"
      bind:value={prompt}
      onkeydown={handleKeyDown}
      placeholder='Separate a sound (e.g. "vocals", "drums", "dog barking")...'
      class="flex-1 bg-gray-700/50 border border-gray-600 rounded px-2 py-1 text-sm text-white
             placeholder-gray-500 focus:outline-none focus:border-teal-500"
      disabled={isSubmitting}
    />

    <button
      type="button"
      class="px-3 py-1 text-xs font-medium rounded bg-teal-600 hover:bg-teal-700
             text-white transition-colors disabled:opacity-50"
      onclick={handleSubmit}
      disabled={isSubmitting || !prompt.trim() || !selectedFileId}
    >
      {isSubmitting ? "Starting..." : "Separate"}
    </button>
  </div>

  <!-- Pending prompts -->
  {#if pendingForFile.length > 0}
    <div class="flex flex-wrap gap-1.5 pl-6">
      {#each pendingForFile as pending (pending.taskId)}
        <div
          class="flex items-center gap-1.5 px-2 py-0.5 bg-teal-500/10 border border-teal-500/20 rounded text-xs text-teal-400"
        >
          <Loader2 class="w-3 h-3 animate-spin" />
          <span>"{pending.textPrompt}"</span>
        </div>
      {/each}
    </div>
  {/if}
</div>
