<script lang="ts">
  import { Radio, Loader2 } from "lucide-svelte";
  import Modal from "$components/common/Modal.svelte";
  import Button from "$components/common/Button.svelte";
  import { startAutoAlignment } from "$lib/api/analysis";

  interface Props {
    open: boolean;
    collectionId: string;
    onsync?: (method: string) => void;
    oncomplete?: () => void;
  }

  let {
    open = $bindable(),
    collectionId,
    onsync,
    oncomplete,
  }: Props = $props();

  let selectedMethod = $state("correlation");
  let isSubmitting = $state(false);
  let error = $state<string | null>(null);

  async function handleSync() {
    if (selectedMethod === "manual") {
      onsync?.(selectedMethod);
      open = false;
      return;
    }

    // Auto-alignment methods (correlation, clap) go through backend
    isSubmitting = true;
    error = null;

    try {
      await startAutoAlignment(collectionId, selectedMethod, 10.0);
      onsync?.(selectedMethod);
      oncomplete?.();
      open = false;
    } catch (err) {
      error =
        err instanceof Error ? err.message : "Failed to start alignment";
    } finally {
      isSubmitting = false;
    }
  }
</script>

<Modal bind:open title="Sync Tracks" size="sm">
  <div class="space-y-4">
    <p class="text-sm text-gray-400">
      Choose how to align your audio tracks:
    </p>

    <div class="space-y-2">
      <label
        class="flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition-colors
                    {selectedMethod === 'correlation'
          ? 'border-primary-500 bg-primary-500/10'
          : 'border-gray-700 hover:border-gray-600'}"
      >
        <input
          type="radio"
          bind:group={selectedMethod}
          value="correlation"
          class="mt-1"
          disabled={isSubmitting}
        />
        <div>
          <p class="text-sm font-medium text-white">Cross-Correlation</p>
          <p class="text-xs text-gray-400">
            Automatically aligns tracks by matching audio patterns. Best for
            recordings of the same event.
          </p>
        </div>
      </label>

      <label
        class="flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition-colors
                    {selectedMethod === 'clap'
          ? 'border-primary-500 bg-primary-500/10'
          : 'border-gray-700 hover:border-gray-600'}"
      >
        <input
          type="radio"
          bind:group={selectedMethod}
          value="clap"
          class="mt-1"
          disabled={isSubmitting}
        />
        <div>
          <p class="text-sm font-medium text-white">Clap Detection</p>
          <p class="text-xs text-gray-400">
            Detects sharp transients (claps, snaps) for alignment. Best
            when a sync clap was used.
          </p>
        </div>
      </label>

      <label
        class="flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition-colors
                    {selectedMethod === 'timestamp'
          ? 'border-primary-500 bg-primary-500/10'
          : 'border-gray-700 hover:border-gray-600'}"
      >
        <input
          type="radio"
          bind:group={selectedMethod}
          value="timestamp"
          class="mt-1"
          disabled={isSubmitting}
        />
        <div>
          <p class="text-sm font-medium text-white">Recording Timestamps</p>
          <p class="text-xs text-gray-400">
            Aligns by embedded recording date/time metadata (BWF, ID3, etc).
            Best when recorders have synchronized clocks.
          </p>
        </div>
      </label>

      <label
        class="flex items-start gap-3 p-3 rounded-lg border cursor-pointer transition-colors
                    {selectedMethod === 'manual'
          ? 'border-primary-500 bg-primary-500/10'
          : 'border-gray-700 hover:border-gray-600'}"
      >
        <input
          type="radio"
          bind:group={selectedMethod}
          value="manual"
          class="mt-1"
          disabled={isSubmitting}
        />
        <div>
          <p class="text-sm font-medium text-white">Manual</p>
          <p class="text-xs text-gray-400">
            Manually adjust offset per track using the alignment controls.
          </p>
        </div>
      </label>
    </div>

    {#if error}
      <div class="text-sm text-red-400 bg-red-500/10 px-3 py-2 rounded-lg">
        {error}
      </div>
    {/if}

    <div class="flex justify-end gap-2 pt-2">
      <Button
        variant="ghost"
        size="sm"
        onclick={() => (open = false)}
        disabled={isSubmitting}>Cancel</Button
      >
      <Button size="sm" onclick={handleSync} disabled={isSubmitting}>
        {#snippet icon()}
          {#if isSubmitting}
            <Loader2 class="w-4 h-4 animate-spin" />
          {:else}
            <Radio class="w-4 h-4" />
          {/if}
        {/snippet}
        {isSubmitting ? "Syncing..." : "Sync Tracks"}
      </Button>
    </div>
  </div>
</Modal>
