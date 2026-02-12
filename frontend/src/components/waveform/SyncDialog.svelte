<script lang="ts">
  import { Radio } from "lucide-svelte";
  import Modal from "$components/common/Modal.svelte";
  import Button from "$components/common/Button.svelte";

  interface Props {
    open: boolean;
    collectionId: string;
    onsync?: (method: string) => void;
  }

  let { open = $bindable(), collectionId, onsync }: Props = $props();

  let selectedMethod = $state("correlation");

  function handleSync() {
    onsync?.(selectedMethod);
    open = false;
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
        />
        <div>
          <p class="text-sm font-medium text-white">Clap Detection</p>
          <p class="text-xs text-gray-400">
            Detects sharp transients (claps, snaps) for manual alignment
            confirmation.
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
        />
        <div>
          <p class="text-sm font-medium text-white">Manual</p>
          <p class="text-xs text-gray-400">
            Manually adjust offset per track using the alignment controls.
          </p>
        </div>
      </label>
    </div>

    <div class="flex justify-end gap-2 pt-2">
      <Button variant="ghost" size="sm" onclick={() => (open = false)}
        >Cancel</Button
      >
      <Button size="sm" onclick={handleSync}>
        {#snippet icon()}
          <Radio class="w-4 h-4" />
        {/snippet}
        Sync Tracks
      </Button>
    </div>
  </div>
</Modal>
