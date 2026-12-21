<script lang="ts">
  import { labelClassStore } from '#lib/stores/labelClasses.svelte.js';
  import { SHORTCUTS } from '#lib/workbench/shortcuts.js';
  import Modal from '../Modal.svelte';
  import Kbd from '../ui/Kbd.svelte';

  let { onclose }: { onclose: () => void } = $props();

  const rows = $derived([
    ...SHORTCUTS,
    ...labelClassStore.list
      .filter((c) => c.hotkey)
      .map((c) => ({ keys: [c.hotkey!], text: `Label as ${c.name}` })),
  ]);
</script>

<Modal title="Keyboard shortcuts" {onclose}>
  <dl class="space-y-1.5">
    {#each rows as row (row.text)}
      <div class="flex items-center justify-between gap-3">
        <dt class="text-body">{row.text}</dt>
        <dd class="flex shrink-0 gap-1">
          {#each row.keys as key (key)}<Kbd combo={key} />{/each}
        </dd>
      </div>
    {/each}
  </dl>
</Modal>
