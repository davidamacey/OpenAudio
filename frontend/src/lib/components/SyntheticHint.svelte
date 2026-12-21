<!-- The synthetic voice hint, always in the same words. -->
<script lang="ts">
  import { syntheticHint } from '#lib/hints.js';
  import Icon from './ui/Icon.svelte';

  let { score }: { score: number } = $props();
</script>

<p
  class="flex items-start gap-2 rounded-control border border-warn-line bg-warn-soft p-2 text-meta text-warn-text"
  data-testid="synthetic-hint"
>
  <Icon name="bot" size={14} class="mt-0.5" />
  <span class="min-w-0">{syntheticHint(score)}</span>
</p>
