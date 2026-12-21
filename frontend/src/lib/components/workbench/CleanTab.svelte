<!-- Clean in three steps: choose, run, compare and keep. -->
<script lang="ts">
  import type { CleanSettings } from '#lib/api/models.js';
  import { clean } from '#lib/api/recordings.js';
  import { formatDate } from '#lib/format.js';
  import { isFinished } from '#lib/jobs.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import CleanOptions from '../CleanOptions.svelte';
  import Icon from '../ui/Icon.svelte';
  import ABCompare from './ABCompare.svelte';
  import OperationJob from './OperationJob.svelte';
  import QualityCard from './QualityCard.svelte';
  import ResultItem from './ResultItem.svelte';

  let { workbench }: { workbench: Workbench } = $props();

  let options = $state<CleanSettings>({
    strength: 0.7,
    normalize_lufs: -16,
    score_quality: true,
  });
  let chosen = $state('');
  let starting = $state(false);

  const job = $derived(workbench.latestJob('enhance'));
  const running = $derived(starting || (!!job && !isFinished(job.status)));
  const results = $derived(workbench.results('cleaned'));
  const result = $derived(results.find((r) => r.id === chosen) ?? results[0]);

  async function run() {
    if (running) return;
    starting = true;
    const made = await workbench.start(() => clean(workbench.id, { ...options }));
    // The newest result is the one to compare.
    if (made) chosen = '';
    starting = false;
  }
</script>

<div class="space-y-5">
  <section class="space-y-3" aria-label="Choose the settings">
    <h3 class="text-title font-semibold">1. Choose</h3>
    <p class="text-meta text-fg-2">
      Removes background noise and makes a new copy. The original is never changed.
    </p>
    <CleanOptions bind:value={options} />
    <button type="button" class="btn btn-primary w-full" aria-disabled={running} onclick={run}>
      <Icon name="wand-sparkles" />
      {running ? 'Cleaning' : results.length ? 'Clean again with these settings' : 'Clean'}
    </button>
  </section>

  <section class="space-y-2" aria-label="Progress">
    <h3 class="text-title font-semibold">2. Run</h3>
    {#if job}
      <OperationJob {job} {workbench} next="Done. Compare it below." />
    {:else}
      <p class="text-meta text-fg-3">Progress shows here once you start.</p>
    {/if}
  </section>

  <section class="space-y-3" aria-label="Compare and keep">
    <h3 class="text-title font-semibold">3. Compare and keep</h3>
    {#if result && workbench.recording}
      {#if results.length > 1}
        <label class="label">
          Version
          <select
            class="select mt-1"
            value={result.id}
            onchange={(e) => (chosen = e.currentTarget.value)}
          >
            {#each results as r (r.id)}
              <option value={r.id}>{r.name}, {formatDate(r.created_at)}</option>
            {/each}
          </select>
        </label>
      {/if}
      {#key result.id}
        <ABCompare original={workbench.recording} {result} resultLabel="Cleaned" />
        <QualityCard recording={result} />
        <ResultItem recording={result} {workbench} player={false} />
      {/key}
    {:else}
      <p class="text-meta text-fg-3">
        Nothing cleaned yet. The result appears here next to the original.
      </p>
    {/if}
  </section>
</div>
