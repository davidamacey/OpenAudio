<script lang="ts">
  import { Search } from "lucide-svelte";

  interface Props {
    collectionId: string;
    onsearch?: (query: string, models: string[]) => void | Promise<void>;
  }

  let { collectionId, onsearch }: Props = $props();

  let query = $state("");
  let isSearching = $state(false);

  let enableClap = $state(true);
  let enableSam = $state(false);

  const canSearch = $derived(enableClap || enableSam);

  async function handleSearch() {
    if (!query.trim() || !canSearch) return;

    const models: string[] = [];
    if (enableClap) models.push("clap");
    if (enableSam) models.push("sam_audio");

    isSearching = true;
    try {
      await onsearch?.(query.trim(), models);
    } finally {
      isSearching = false;
    }
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter") {
      event.preventDefault();
      handleSearch();
    }
  }
</script>

<div
  class="flex items-center gap-3 px-4 py-2 bg-gray-800/30 border-t border-gray-700/50"
>
  <div class="flex items-center gap-2 flex-1">
    <Search class="w-4 h-4 text-gray-500 flex-shrink-0" />
    <input
      type="text"
      bind:value={query}
      onkeydown={handleKeyDown}
      placeholder="Search audio content (e.g. &quot;male speaking&quot;, &quot;dog barking&quot;)..."
      class="flex-1 bg-gray-700/50 border border-gray-600 rounded px-2 py-1 text-sm text-white
             placeholder-gray-500 focus:outline-none focus:border-primary-500"
    />
    <button
      type="button"
      class="px-3 py-1 text-xs font-medium rounded bg-primary-600 hover:bg-primary-700
             text-white transition-colors disabled:opacity-50"
      onclick={handleSearch}
      disabled={isSearching || !query.trim() || !canSearch}
    >
      {isSearching ? "Searching..." : "Search"}
    </button>
  </div>

  <div class="flex items-center gap-3 text-xs">
    <label class="flex items-center gap-1 cursor-pointer" title="CLAP: text-to-audio semantic search">
      <input
        type="checkbox"
        bind:checked={enableClap}
        class="rounded border-gray-600 bg-gray-700 text-primary-500 focus:ring-primary-500 w-3 h-3"
      />
      <span class={enableClap ? "text-gray-300" : "text-gray-500"}>CLAP</span>
    </label>
    <label class="flex items-center gap-1 cursor-pointer" title="SAM Audio: text-guided source separation">
      <input
        type="checkbox"
        bind:checked={enableSam}
        class="rounded border-gray-600 bg-gray-700 text-primary-500 focus:ring-primary-500 w-3 h-3"
      />
      <span class={enableSam ? "text-gray-300" : "text-gray-500"}>SAM Audio</span>
    </label>
  </div>
</div>
