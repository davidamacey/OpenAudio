<!-- Cuts that make a new copy: mute or bleep, trim silence, split at pauses. -->
<script lang="ts">
  import { redact, splitAtPauses, trimSilence } from '#lib/api/recordings.js';
  import { formatTimestamp, plural } from '#lib/format.js';
  import { isFinished } from '#lib/jobs.js';
  import { mergeRegions } from '#lib/workbench/region.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import Icon from '../ui/Icon.svelte';
  import Segmented from '../ui/Segmented.svelte';
  import OperationJob from './OperationJob.svelte';
  import ResultItem from './ResultItem.svelte';

  let { workbench }: { workbench: Workbench } = $props();

  let mode = $state<'mute' | 'bleep'>('mute');
  let minSilence = $state(0.8);
  let minPause = $state(0.5);

  const editor = $derived(workbench.editor);
  const regions = $derived(
    mergeRegions([
      ...(workbench.player.region ? [workbench.player.region] : []),
      ...editor.items
        .filter((a) => editor.checked.has(a.id))
        .map((a) => ({ start: a.start_s, end: a.end_s })),
    ])
  );

  const busy = (job: { status: Parameters<typeof isFinished>[0] } | undefined) =>
    !!job && !isFinished(job.status);
  const redactJob = $derived(workbench.latestJob('redact'));
  const trimJob = $derived(workbench.latestJob('trim'));
  const splitJob = $derived(workbench.latestJob('split'));
</script>

<div class="space-y-6">
  <section class="space-y-2" aria-label="Mute or bleep">
    <h3 class="text-title font-semibold">Mute or bleep</h3>
    <p class="text-meta text-fg-2">
      Pick a range on the waveform, select words in the transcript, or tick labels.
    </p>
    {#if regions.length}
      <ul class="max-h-32 overflow-y-auto text-meta tabular-nums">
        {#each regions as r, i (i)}
          <li>{formatTimestamp(r.start)} to {formatTimestamp(r.end)}</li>
        {/each}
      </ul>
    {:else}
      <p class="text-meta text-fg-3">Nothing picked yet.</p>
    {/if}
    <div class="flex flex-wrap items-center gap-2">
      <Segmented
        label="How"
        options={[
          { value: 'mute', label: 'Mute' },
          { value: 'bleep', label: 'Bleep' },
        ]}
        value={mode}
        onchange={(v) => (mode = v as 'mute' | 'bleep')}
      />
      <button
        type="button"
        class="btn btn-primary"
        aria-disabled={!regions.length || busy(redactJob)}
        onclick={() =>
          regions.length &&
          !busy(redactJob) &&
          workbench.start(() =>
            redact(workbench.id, {
              regions: regions.map((r) => ({ start_s: r.start, end_s: r.end })),
              mode,
            })
          )}
      >
        <Icon name="volume-x" />
        {mode === 'mute' ? 'Mute' : 'Bleep'}
        {plural(regions.length, 'range')}
      </button>
    </div>
    <OperationJob job={redactJob} {workbench} next="Done. The copy is below." />
    {#each workbench.results('redacted') as result (result.id)}
      <ResultItem recording={result} {workbench} />
    {/each}
  </section>

  <section class="space-y-2 border-t border-line pt-4" aria-label="Trim silence">
    <h3 class="text-title font-semibold">Trim silence</h3>
    <label class="label">
      Remove silences longer than (seconds)
      <input
        class="input mt-1 w-28"
        type="number"
        min="0.1"
        max="10"
        step="0.1"
        bind:value={minSilence}
      />
    </label>
    <button
      type="button"
      class="btn"
      aria-disabled={busy(trimJob)}
      onclick={() =>
        !busy(trimJob) &&
        workbench.start(() => trimSilence(workbench.id, { min_silence_s: minSilence }))}
    >
      <Icon name="scissors" /> Trim silence
    </button>
    <OperationJob job={trimJob} {workbench} next="Done. The copy is below." />
    {#each workbench.results('trimmed') as result (result.id)}
      <ResultItem recording={result} {workbench} />
    {/each}
  </section>

  <section class="space-y-2 border-t border-line pt-4" aria-label="Split at pauses">
    <h3 class="text-title font-semibold">Split at pauses</h3>
    <label class="label">
      Split where a pause is longer than (seconds)
      <input
        class="input mt-1 w-28"
        type="number"
        min="0.1"
        max="10"
        step="0.1"
        bind:value={minPause}
      />
    </label>
    <button
      type="button"
      class="btn"
      aria-disabled={busy(splitJob)}
      onclick={() =>
        !busy(splitJob) &&
        workbench.start(() => splitAtPauses(workbench.id, { min_pause_s: minPause }))}
    >
      <Icon name="split" /> Split into parts
    </button>
    <OperationJob job={splitJob} {workbench} next="Done. The parts are below." />
    {#each workbench.results('excerpt') as result (result.id)}
      <ResultItem recording={result} {workbench} />
    {/each}
  </section>
</div>
