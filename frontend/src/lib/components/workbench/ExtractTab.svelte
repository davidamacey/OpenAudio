<!-- Pull one sound out: say what, say where, listen to the two halves. -->
<script lang="ts">
  import { separate } from '#lib/api/recordings.js';
  import type { SeparateRequest } from '#lib/api/models.js';
  import { formatTimestamp } from '#lib/format.js';
  import { isFinished } from '#lib/jobs.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import Icon from '../ui/Icon.svelte';
  import Segmented from '../ui/Segmented.svelte';
  import OperationJob from './OperationJob.svelte';
  import ResultItem from './ResultItem.svelte';

  let { workbench }: { workbench: Workbench } = $props();

  type Preset = NonNullable<SeparateRequest['preset']>;

  const EXAMPLES = [
    'speech',
    'a dog barking',
    'music',
    'a car horn',
    'applause',
    'keyboard typing',
  ];

  let prompt = $state('');
  let preset = $state<Preset>('balanced');
  let residual = $state(true);
  let starting = $state(false);

  const region = $derived(workbench.player.region);
  const job = $derived(workbench.latestJob('separation'));
  const running = $derived(starting || (!!job && !isFinished(job.status)));
  // What was asked for comes before what was left over.
  const results = $derived([...workbench.results('stem'), ...workbench.results('residual')]);
  const ready = $derived(!!prompt.trim() && !running);

  // Picking a range is a statement of where to look; the radios can still override it.
  let ranged = $derived(!!region);

  async function run() {
    if (!ready) return;
    starting = true;
    const range = ranged ? region : null;
    await workbench.start(() =>
      separate(workbench.id, {
        prompt: prompt.trim(),
        start_s: range?.start,
        end_s: range?.end,
        preset,
        keep_residual: residual,
      })
    );
    starting = false;
  }
</script>

<div class="space-y-5">
  <form
    class="space-y-3"
    onsubmit={(e) => {
      e.preventDefault();
      void run();
    }}
  >
    <h3 class="text-title font-semibold">1. Describe it</h3>
    <label class="label">
      What should be pulled out?
      <input class="input mt-1" bind:value={prompt} maxlength="200" placeholder="a dog barking" />
    </label>
    <div class="flex flex-wrap gap-1.5" role="group" aria-label="Examples">
      {#each EXAMPLES as example (example)}
        <button type="button" class="chip" onclick={() => (prompt = example)}>{example}</button>
      {/each}
    </div>
    <fieldset class="space-y-1">
      <legend class="label">Where</legend>
      <label class="flex items-center gap-2 text-body">
        <input type="radio" checked={!ranged} onchange={() => (ranged = false)} name="where" />
        The whole recording
      </label>
      <label class="flex items-center gap-2 text-body {region ? '' : 'text-fg-3'}">
        <input
          type="radio"
          checked={ranged}
          disabled={!region}
          onchange={() => (ranged = true)}
          name="where"
        />
        {region
          ? `Only ${formatTimestamp(region.start)} to ${formatTimestamp(region.end)}`
          : 'A range (drag on the waveform to pick one)'}
      </label>
    </fieldset>
    <Segmented
      label="Quality"
      showLabel
      options={[
        { value: 'fast', label: 'Fast' },
        { value: 'balanced', label: 'Balanced' },
        { value: 'best', label: 'Best' },
      ]}
      value={preset}
      onchange={(v) => (preset = v as Preset)}
    />
    <label class="flex items-center gap-2 text-body">
      <input type="checkbox" bind:checked={residual} />
      Also keep everything else (the residual)
    </label>
    <button type="submit" class="btn btn-primary w-full" aria-disabled={!ready}>
      <Icon name="audio-lines" />
      {running ? 'Extracting' : 'Extract'}
    </button>
  </form>

  <section class="space-y-2" aria-label="Progress">
    <h3 class="text-title font-semibold">2. Run</h3>
    {#if job}
      <OperationJob {job} {workbench} next="Done. Listen to the results below." />
    {:else}
      <p class="text-meta text-fg-3">Progress shows here once you start.</p>
    {/if}
  </section>

  <section class="space-y-2" aria-label="Listen and keep">
    <h3 class="text-title font-semibold">3. Listen and keep</h3>
    {#each results as result (result.id)}
      <ResultItem recording={result} {workbench} />
    {:else}
      <p class="text-meta text-fg-3">Nothing extracted yet.</p>
    {/each}
  </section>
</div>
