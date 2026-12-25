<!-- The four ratings of a recording's sound by a model, what each means, and why there are none. -->
<script lang="ts">
  import { errorText } from '#lib/api/client.js';
  import type { Job, RecordingQuality } from '#lib/api/models.js';
  import { analyze, getQuality } from '#lib/api/recordings.js';
  import { isFinished } from '#lib/jobs.js';
  import { licenceInWords } from '#lib/licence.js';
  import { RATINGS, showRating } from '#lib/soundQuality.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import ErrorState from '../ui/ErrorState.svelte';
  import Icon from '../ui/Icon.svelte';
  import Skeleton from '../ui/Skeleton.svelte';

  let { workbench }: { workbench: Workbench } = $props();

  let report = $state.raw<RecordingQuality | null>(null);
  let problem = $state('');
  let attempt = $state(0);
  let starting = $state(false);

  const rates = (job: Job) =>
    Array.isArray(job.params.steps) && job.params.steps.includes('sound_quality');
  const job = $derived(workbench.jobs.find(rates));
  const running = $derived(starting || (!!job && !isFinished(job.status)));
  const ratings = $derived(report?.current?.aesthetics);
  const reason = $derived(report?.sound_quality_reason);

  $effect(() => {
    // What is stored changes when the job ends.
    void [attempt, job?.status];
    let stale = false;
    problem = '';
    getQuality(workbench.id).then(
      (found) => !stale && (report = found),
      (err) => !stale && (problem = errorText(err))
    );
    return () => {
      stale = true;
    };
  });

  async function rate() {
    if (running) return;
    starting = true;
    await workbench.start(() => analyze(workbench.id, ['sound_quality']));
    starting = false;
  }
</script>

<section class="space-y-2" aria-label="Sound quality" data-testid="sound-quality">
  <h3 class="text-title font-semibold">Sound quality</h3>
  {#if problem}
    <ErrorState message={problem} onretry={() => attempt++} />
  {:else if !report}
    <Skeleton count={2} height="h-12" />
  {:else}
    {#if ratings}
      <dl class="divide-y divide-line rounded-control border border-line">
        {#each RATINGS as rating (rating.key)}
          <div class="flex items-center justify-between gap-3 px-2 py-1.5">
            <dt class="min-w-0">
              <span class="block text-body">{rating.label}</span>
              <span class="block text-meta text-fg-3">{rating.meaning}.</span>
            </dt>
            <dd class="shrink-0 text-body tabular-nums">{showRating(ratings, rating.key)}</dd>
          </div>
        {/each}
      </dl>
      <p class="text-caption text-fg-3">
        About 1 to 10 each, as the model gives them: an impression to compare recordings by, not a
        verdict. Model: {ratings.model
          ? `${ratings.model}. Licence: ${licenceInWords(ratings.licence, ratings.licence_use)}`
          : 'not recorded'}.
      </p>
    {:else if !reason}
      <p class="text-meta text-fg-3">
        Not rated yet. A model rates enjoyment, usefulness, complexity and production quality.
      </p>
    {/if}
    {#if reason && !running}
      <p class="text-meta text-warn-text" role="status">
        {ratings ? 'The newest rating is not complete' : 'Not rated'}: {reason}.
      </p>
    {/if}
  {/if}
  <button type="button" class="btn w-full" aria-disabled={running} onclick={rate}>
    <Icon name="gauge" />
    {running ? 'Rating' : ratings ? 'Rate again' : 'Rate the sound'}
  </button>
</section>
