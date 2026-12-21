<!-- Which analysis steps to run. -->
<script lang="ts">
  import { STEPS } from '#lib/analysis.js';
  import type { AnalysisStep } from '#lib/api/models.js';

  let { value = $bindable(), legend = 'Steps' }: { value: AnalysisStep[]; legend?: string } =
    $props();
</script>

<fieldset class="space-y-2">
  <legend class="label">{legend}</legend>
  {#each STEPS as step (step.value)}
    <label class="flex items-start gap-2">
      <input type="checkbox" class="mt-1" bind:group={value} value={step.value} />
      <span>
        <span class="block text-body">{step.label}</span>
        <span class="block text-meta text-fg-3">{step.hint}</span>
      </span>
    </label>
  {/each}
</fieldset>
