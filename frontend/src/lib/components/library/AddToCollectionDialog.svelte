<script lang="ts">
  import { untrack } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import { addToCollection, createCollection } from '#lib/api/collections.js';
  import type { Collection } from '#lib/api/models.js';
  import { plural } from '#lib/format.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import Modal from '../Modal.svelte';

  let {
    collections,
    recordingIds,
    onadded,
    onclose,
  }: {
    collections: Collection[];
    recordingIds: string[];
    onadded: () => void;
    onclose: () => void;
  } = $props();

  let target = $state(untrack(() => collections[0]?.id ?? ''));
  let name = $state('');
  let busy = $state(false);
  const ready = $derived(target ? true : !!name.trim());

  async function add() {
    if (busy || !ready) return;
    busy = true;
    try {
      const id = target || (await createCollection({ name: name.trim(), description: null })).id;
      await addToCollection(id, recordingIds);
      toast.success(`Added ${plural(recordingIds.length, 'recording')}`);
      onadded();
      onclose();
    } catch (err) {
      toast.error(errorText(err));
      busy = false;
    }
  }
</script>

<Modal title="Add to collection" {onclose}>
  <form
    class="space-y-3"
    onsubmit={(e) => {
      e.preventDefault();
      void add();
    }}
  >
    <label class="label">
      Collection
      <select class="select mt-1" bind:value={target}>
        {#each collections as c (c.id)}
          <option value={c.id}>{c.name}</option>
        {/each}
        <option value="">New collection</option>
      </select>
    </label>
    {#if !target}
      <label class="label">
        Name
        <input class="input mt-1" bind:value={name} maxlength="200" required />
      </label>
    {/if}
    <div class="flex justify-end gap-2">
      <button type="button" class="btn" onclick={onclose}>Cancel</button>
      <button type="submit" class="btn btn-primary" aria-disabled={busy || !ready}>Add</button>
    </div>
  </form>
</Modal>
