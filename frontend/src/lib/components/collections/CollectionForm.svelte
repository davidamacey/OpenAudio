<!-- Name and describe a collection, new or existing. -->
<script lang="ts">
  import { untrack } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import { createCollection, updateCollection } from '#lib/api/collections.js';
  import type { Collection } from '#lib/api/models.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import Modal from '../Modal.svelte';

  let {
    collection,
    onsaved,
    onclose,
  }: {
    collection?: Collection;
    onsaved: (collection: Collection) => void;
    onclose: () => void;
  } = $props();

  let name = $state(untrack(() => collection?.name ?? ''));
  let description = $state(untrack(() => collection?.description ?? ''));
  let busy = $state(false);

  async function save() {
    if (busy || !name.trim()) return;
    busy = true;
    try {
      const body = { name: name.trim(), description: description.trim() || null };
      onsaved(
        collection ? await updateCollection(collection.id, body) : await createCollection(body)
      );
      onclose();
    } catch (err) {
      toast.error(errorText(err));
      busy = false;
    }
  }
</script>

<Modal title={collection ? 'Edit the collection' : 'New collection'} {onclose}>
  <form
    class="space-y-3"
    onsubmit={(e) => {
      e.preventDefault();
      void save();
    }}
  >
    <label class="label">
      Name
      <input class="input mt-1" bind:value={name} required maxlength="200" />
    </label>
    <label class="label">
      Description
      <textarea class="input mt-1" rows="3" bind:value={description} maxlength="2000"></textarea>
    </label>
    <div class="flex justify-end gap-2">
      <button type="button" class="btn" onclick={onclose}>Cancel</button>
      <button type="submit" class="btn btn-primary" aria-disabled={busy || !name.trim()}>
        Save
      </button>
    </div>
  </form>
</Modal>
