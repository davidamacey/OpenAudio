<!-- Which analysis steps to run. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { STEPS } from '#lib/analysis.js';
  import type { AnalysisStep } from '#lib/api/models.js';
  import { listenStore } from '#lib/stores/listen.svelte.js';

  let {
    value = $bindable(),
    legend = 'Steps',
    hidden = [],
  }: { value: AnalysisStep[]; legend?: string; hidden?: AnalysisStep[] } = $props();

  const groups = $derived(
    [false, true].map((optional) => ({
      optional,
      steps: STEPS.filter((s) => !!s.optional === optional && !hidden.includes(s.value)),
    }))
  );

  onMount(() => void listenStore.refresh());
</script>

<fieldset class="space-y-2">
  <legend class="label">{legend}</legend>
  {#each groups as group (group.optional)}
    {#if group.optional}
      <p class="pt-1 text-meta font-medium text-fg-2">Optional</p>
    {/if}
    <div class="grid gap-x-3 gap-y-2 sm:grid-cols-2">
      {#each group.steps as step (step.value)}
        {const off = $derived(listenStore.stepOff(step.value))}
        <label class="flex items-start gap-2">
          <input
            type="checkbox"
            class="mt-1"
            bind:group={value}
            value={step.value}
            disabled={!!off && !value.includes(step.value)}
          />
          <span>
            <span class="block text-body">{step.label}</span>
            <span class="block text-meta {off ? 'text-warn-text' : 'text-fg-3'}">
              {off || step.hint}
            </span>
          </span>
        </label>
      {/each}
    </div>
  {/each}
</fieldset>
