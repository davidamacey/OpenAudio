<!-- How a result was made: what was asked, the model with its licence, and the watermark. -->
<script lang="ts">
  import type { MadeBy } from '#lib/api/models.js';
  import { detailsOf } from '#lib/workbench/separation.js';
  import Icon from '../ui/Icon.svelte';

  let { made, duration, onreuse }: { made: MadeBy; duration: number; onreuse: () => void } =
    $props();
</script>

<details class="rounded-control border border-line px-3 py-2" data-testid="how-made">
  <summary class="cursor-pointer text-control">How this was made</summary>
  <dl class="mt-2 space-y-1 text-meta">
    {#each detailsOf(made, duration) as [name, value] (name)}
      <div class="flex gap-3">
        <dt class="w-28 shrink-0 text-fg-3">{name}</dt>
        <dd class="min-w-0 break-words">{value}</dd>
      </div>
    {/each}
  </dl>
  {#if made.separated}
    <button type="button" class="btn-sm mt-2" onclick={onreuse}>
      <Icon name="rotate-ccw" size={14} /> Use these settings again
    </button>
  {/if}
</details>
