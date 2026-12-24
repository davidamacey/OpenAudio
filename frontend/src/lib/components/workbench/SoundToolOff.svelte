<!-- Why the audio engine cannot do this now, and what to do. The action beside it is off. -->
<script lang="ts">
  import { soundToolsStore } from '#lib/stores/soundTools.svelte.js';
  import Icon from '../ui/Icon.svelte';

  let { id, name, reason }: { id: string; name: string; reason: string } = $props();
</script>

<div {id} class="rounded-control border border-warn-line bg-warn-soft p-3" role="status">
  <p class="flex items-center gap-2 text-body font-semibold text-warn-text">
    <Icon name="triangle-alert" />
    {name} is off
  </p>
  <p class="mt-1 text-body text-fg-1">{reason}</p>
  <p class="mt-1 text-meta text-fg-2">
    The audio engine does this work. Whoever runs this server sets the engine up with
    <code>./setup-openaudio.sh</code> and installs its models with
    <code>./openaudio.sh engine-models</code>. The
    <a class="text-accent-text underline" href="/models">Models page</a> names what is missing.
  </p>
  <button type="button" class="btn-sm mt-2" onclick={() => soundToolsStore.refresh()}>
    <Icon name="refresh-cw" size={14} /> Check again
  </button>
</div>
