<!-- Where a clip was found, once its search job has ended. -->
<script lang="ts">
  import type { Job } from '#lib/api/models.js';
  import { clipMatches } from '#lib/clips.js';
  import { formatTime } from '#lib/format.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import JobProgress from '../JobProgress.svelte';
  import RangeChip from './RangeChip.svelte';

  let { job: given, onretried }: { job: Job; onretried?: (job: Job) => void } = $props();

  const job = $derived(jobStore.get(given.id) ?? given);
  const matches = $derived(clipMatches(job));
</script>

<div class="space-y-2" data-testid="clip-results">
  <div class="rounded-control border border-line bg-surface-2 p-2">
    <JobProgress {job} {onretried} />
  </div>
  {#if job.status === 'succeeded'}
    {#if matches.length}
      <ul class="space-y-2" aria-label="Places the clip was found">
        {#each matches as match, i (i)}
          <li class="surface space-y-1 p-2" data-testid="clip-match">
            <a
              class="block truncate text-body font-semibold hover:text-accent"
              href="/r/{match.other.id}?t={match.other_start_s}"
              title={match.other.name}
            >
              {match.other.name}
            </a>
            <div class="flex flex-wrap items-center gap-2">
              <RangeChip
                recordingId={match.other.id}
                name={match.other.name}
                start={match.other_start_s}
                end={match.other_end_s}
              />
              <span class="text-meta text-fg-3 tabular-nums">
                clip {formatTime(match.start_s)} to {formatTime(match.end_s)}
              </span>
            </div>
          </li>
        {/each}
      </ul>
    {:else}
      <p class="text-body text-fg-2">
        The clip was not found in any recording. Only recordings that have been checked for
        duplicates are searched.
      </p>
    {/if}
  {/if}
</div>
