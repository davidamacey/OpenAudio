<!-- Quality scores of a result next to those of the recording it was made from. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { SvelteSet } from 'svelte/reactivity';
  import { errorText } from '#lib/api/client.js';
  import { listJobs } from '#lib/api/jobs.js';
  import type { Job, RecordingQuality, QualityScore, Recording } from '#lib/api/models.js';
  import { analyze, getQuality } from '#lib/api/recordings.js';
  import { startJob } from '#lib/jobActions.js';
  import { isFinished } from '#lib/jobs.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import ErrorState from '../ui/ErrorState.svelte';
  import Icon from '../ui/Icon.svelte';
  import Skeleton from '../ui/Skeleton.svelte';

  let { recording }: { recording: Recording } = $props();

  type Delta = 'speech_mos' | 'aes_pq';
  const ROWS: {
    label: string;
    read: (s: QualityScore) => number | null | undefined;
    delta?: Delta;
  }[] = [
    { label: 'Speech (1 to 5)', read: (s) => s.speech_mos, delta: 'speech_mos' },
    { label: 'Production', read: (s) => s.aesthetics?.pq, delta: 'aes_pq' },
    { label: 'Complexity', read: (s) => s.aesthetics?.pc },
    { label: 'Enjoyment', read: (s) => s.aesthetics?.ce },
    { label: 'Usefulness', read: (s) => s.aesthetics?.cu },
  ];

  let report = $state.raw<RecordingQuality | null>(null);
  let problem = $state('');
  let starting = $state(false);
  /** Scoring jobs of this recording and of its parent that have not ended. */
  const waiting = new SvelteSet<string>();

  const ids = $derived([recording.id, recording.parent_id].filter((id) => id != null));
  const unscored = $derived(
    !!report && (!report.current || (!!recording.parent_id && !report.parent))
  );
  const show = (value: number | null | undefined) => (value == null ? 'none' : value.toFixed(1));

  function watch(job: Job) {
    if (isFinished(job.status)) return;
    waiting.add(job.id);
    jobStore.track(job);
  }

  async function load() {
    problem = '';
    try {
      report = await getQuality(recording.id);
      if (!unscored) return;
      for (const id of ids) {
        const jobs = (await listJobs({ recording: id, limit: 10 })).items;
        jobs.filter((j) => j.kind === 'quality' || j.kind === 'analyze').forEach(watch);
      }
    } catch (err) {
      problem = errorText(err);
    }
  }

  onMount(() => {
    void load();
    return jobStore.onFinished((job) => {
      if (waiting.delete(job.id)) void load();
    });
  });

  async function score() {
    if (starting || waiting.size) return;
    starting = true;
    const missing = [
      !report?.current ? recording.id : null,
      !report?.parent ? recording.parent_id : null,
    ].filter((id) => id != null);
    for (const id of missing) {
      const job = await startJob(() => analyze(id, ['quality']));
      if (job) watch(job);
    }
    starting = false;
  }
</script>

<section class="surface space-y-2 p-2" aria-label="Quality" data-testid="quality">
  <h4 class="flex items-center gap-2 text-body font-semibold">
    <Icon name="gauge" class="text-fg-3" /> Quality, before and after
  </h4>
  {#if problem}
    <ErrorState message={problem} onretry={load} />
  {:else if !report}
    <Skeleton count={1} height="h-24" />
  {:else if report.current || report.parent}
    <table class="w-full table-fixed text-meta">
      <thead>
        <tr class="border-b border-line text-fg-3">
          <th class="w-2/5 py-1 text-left font-medium">Score</th>
          <th class="py-1 text-right font-medium">Before</th>
          <th class="py-1 text-right font-medium">After</th>
          <th class="py-1 text-right font-medium">Change</th>
        </tr>
      </thead>
      <tbody>
        {#each ROWS as row (row.label)}
          {const change = $derived(row.delta ? report?.delta?.[row.delta] : null)}
          <tr class="border-b border-line last:border-0">
            <th class="py-1 text-left font-normal text-fg-2">{row.label}</th>
            <td class="py-1 text-right tabular-nums">
              {report.parent ? show(row.read(report.parent)) : 'none'}
            </td>
            <td class="py-1 text-right tabular-nums">
              {report.current ? show(row.read(report.current)) : 'none'}
            </td>
            <td class="py-1 text-right tabular-nums">
              {#if change != null}
                <span class="chip {change >= 0 ? 'chip-success' : 'chip-warn'}">
                  {change >= 0 ? '+' : ''}{change.toFixed(1)}
                </span>
              {/if}
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
    <p class="text-caption text-fg-3">
      Speech is how clean the voice sounds. The other scores run from 1 to 10.
    </p>
  {:else}
    <p class="text-meta text-fg-3">Not scored yet.</p>
  {/if}
  {#if waiting.size}
    <p class="flex items-center gap-2 text-meta text-fg-2" role="status">
      <Icon name="loader-circle" size={14} class="animate-spin" /> Scoring
    </p>
  {:else if unscored}
    <button type="button" class="btn-sm" aria-disabled={starting} onclick={score}>
      <Icon name="gauge" size={14} /> Score quality
    </button>
  {/if}
</section>
