<!-- Voice figures: of the picked range, and of each speaker; and the quality of the sound. -->
<script lang="ts">
  import { errorText } from '#lib/api/client.js';
  import type { Measure, Speaker } from '#lib/api/models.js';
  import { analyze, getMeasure } from '#lib/api/recordings.js';
  import { formatTimestamp } from '#lib/format.js';
  import { isFinished } from '#lib/jobs.js';
  import { limitsStore } from '#lib/stores/limits.svelte.js';
  import { paletteColor, speakerName } from '#lib/speakers.js';
  import { formatMeasure, MEASURES } from '#lib/voice.js';
  import type { Region } from '#lib/workbench/region.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import ErrorState from '../ui/ErrorState.svelte';
  import Icon from '../ui/Icon.svelte';
  import Skeleton from '../ui/Skeleton.svelte';
  import OperationJob from './OperationJob.svelte';
  import SoundQuality from './SoundQuality.svelte';

  let { workbench }: { workbench: Workbench } = $props();

  /** Columns that still fit a phone. */
  const PER_TABLE = 3;

  const region = $derived(workbench.player.region);
  const maxMeasureS = limitsStore.current.max_measure_s;
  const tooLong = $derived(!!region && region.end - region.start > maxMeasureS);

  let measured = $state.raw<{ range: Region; result: Measure } | null>(null);
  let problem = $state('');
  let attempt = $state(0);

  $effect(() => {
    const range = region;
    void attempt;
    measured = null;
    problem = '';
    if (!range || tooLong) return;
    let stale = false;
    // A drag changes the range many times; ask once it rests.
    const timer = setTimeout(() => {
      getMeasure(workbench.id, range).then(
        (result) => !stale && (measured = { range, result }),
        (err) => !stale && (problem = errorText(err))
      );
    }, 350);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  });

  const measuredSpeakers = $derived(workbench.speakers.filter((s) => s.voice_stats));
  const tables = $derived(
    Array.from({ length: Math.ceil(measuredSpeakers.length / PER_TABLE) }, (_, i) =>
      measuredSpeakers.slice(i * PER_TABLE, (i + 1) * PER_TABLE)
    )
  );

  const job = $derived(workbench.latestJob('voice', 'analyze'));
  const running = $derived(!!job && !isFinished(job.status));

  const colorOf = (speaker: Speaker) =>
    paletteColor(workbench.speakers.findIndex((s) => s.id === speaker.id));

  function run() {
    if (running) return;
    const steps = workbench.speakers.length
      ? (['voice'] as const)
      : (['diarization', 'voice'] as const);
    void workbench.start(() => analyze(workbench.id, [...steps]));
  }
</script>

<div class="space-y-5">
  <section class="space-y-2" aria-label="The selection">
    <h3 class="text-title font-semibold">Selection</h3>
    {#if !region}
      <p class="text-meta text-fg-3">
        Pick up to {maxMeasureS} seconds on the waveform to measure its voice.
      </p>
    {:else if tooLong}
      <p class="text-meta text-warn-text">
        The range is too long. Pick {maxMeasureS} seconds or less.
      </p>
    {:else if problem}
      <ErrorState message={problem} onretry={() => attempt++} />
    {:else if !measured}
      <Skeleton count={2} height="h-12" />
    {:else}
      {const summary = $derived(measured.result.summary)}
      <p class="text-meta text-fg-3 tabular-nums">
        {formatTimestamp(measured.range.start)} to {formatTimestamp(measured.range.end)}
      </p>
      <dl class="divide-y divide-line rounded-control border border-line" data-testid="measures">
        {#each MEASURES as measure (measure.key)}
          <div class="flex items-center justify-between gap-3 px-2 py-1.5">
            <dt class="min-w-0">
              <span class="block text-body">{measure.label}</span>
              <span class="block text-meta text-fg-3">{measure.meaning}</span>
            </dt>
            <dd class="shrink-0 text-body tabular-nums">
              {formatMeasure(summary[measure.key], measure.unit)}
            </dd>
          </div>
        {/each}
      </dl>
    {/if}
  </section>

  <section class="space-y-2" aria-label="Each speaker">
    <h3 class="text-title font-semibold">Each speaker</h3>
    {#if job && (running || job.status === 'failed' || job.status === 'skipped')}
      <OperationJob {job} {workbench} next="" />
    {/if}
    {#each tables as speakers, i (i)}
      <table class="w-full table-fixed text-meta" data-testid="voice-table">
        <thead>
          <tr class="border-b border-line">
            <th class="w-2/5 py-1.5 text-left font-medium text-fg-3">Measure</th>
            {#each speakers as speaker (speaker.id)}
              <th class="py-1.5 pl-2 text-right font-medium" title={speakerName(speaker)}>
                <span class="flex items-center justify-end gap-1">
                  <span
                    class="size-2 shrink-0 rounded-full"
                    style="background-color: {colorOf(speaker)}"
                    aria-hidden="true"
                  ></span>
                  <span class="truncate">{speakerName(speaker)}</span>
                </span>
              </th>
            {/each}
          </tr>
        </thead>
        <tbody>
          {#each MEASURES as measure (measure.key)}
            <tr class="border-b border-line">
              <th class="py-1 text-left font-normal text-fg-2" title={measure.meaning}>
                {measure.label}
              </th>
              {#each speakers as speaker (speaker.id)}
                <td class="py-1 pl-2 text-right tabular-nums">
                  {formatMeasure(speaker.voice_stats?.[measure.key], measure.unit)}
                </td>
              {/each}
            </tr>
          {/each}
        </tbody>
      </table>
    {:else}
      <p class="text-meta text-fg-3">No voice measurements yet.</p>
    {/each}
    <!-- The selection list above already explains each figure. -->
    {#if tables.length && !measured}
      <ul class="space-y-0.5 text-caption text-fg-3" aria-label="What the figures mean">
        {#each MEASURES as measure (measure.key)}
          <li><span class="text-fg-2">{measure.label}:</span> {measure.meaning}.</li>
        {/each}
      </ul>
    {/if}
    <button type="button" class="btn w-full" aria-disabled={running} onclick={run}>
      <Icon name="activity" />
      {running ? 'Measuring' : tables.length ? 'Measure again' : 'Measure each speaker'}
    </button>
  </section>

  <SoundQuality {workbench} />
</div>
