<!-- The progress of the latest run of an operation, and what to do next. -->
<script lang="ts">
  import { announce } from '#lib/announce.svelte.js';
  import type { Job } from '#lib/api/models.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import { isFinished, jobTitle } from '#lib/jobs.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import JobProgress from '../JobProgress.svelte';

  let { job, workbench, next }: { job: Job | undefined; workbench: Workbench; next: string } =
    $props();

  // Every quarter is said aloud; the end is said by the notification of the page.
  const now = $derived(job && (jobStore.get(job.id) ?? job));
  const quarter = $derived(now?.status === 'running' ? Math.floor(now.progress * 4) * 25 : 0);
  $effect(() => {
    if (quarter > 0 && quarter < 100 && job) announce(`${jobTitle(job)}: ${quarter}%`);
  });
</script>

{#if job}
  <div class="rounded-control border border-line bg-surface-2 p-2">
    <JobProgress {job} downloads={false} onretried={(j) => workbench.addJob(j)} />
    {#if !isFinished(job.status)}
      <p class="mt-1 text-meta text-fg-3">You can leave this page; it goes on without it.</p>
    {:else if job.status === 'succeeded'}
      <p class="mt-1 text-meta text-success-text">{next}</p>
    {:else if job.status === 'failed'}
      <p class="mt-1 text-meta text-fg-2">Retry runs it again, or change the settings first.</p>
    {/if}
  </div>
{/if}
