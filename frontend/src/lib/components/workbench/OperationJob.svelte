<!-- The progress of the latest run of an operation, and what to do next. -->
<script lang="ts">
  import type { Job } from '#lib/api/models.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import JobProgress from '../JobProgress.svelte';

  let { job, workbench, next }: { job: Job | undefined; workbench: Workbench; next: string } =
    $props();
</script>

{#if job}
  <div class="rounded-control border border-line bg-surface-2 p-2">
    <JobProgress {job} downloads={false} onretried={(j) => workbench.addJob(j)} />
    {#if job.status === 'succeeded'}
      <p class="mt-1 text-meta text-success-text">{next}</p>
    {:else if job.status === 'failed'}
      <p class="mt-1 text-meta text-fg-2">Retry runs it again, or change the settings first.</p>
    {/if}
  </div>
{/if}
