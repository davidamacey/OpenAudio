<!-- Everything that has run, or is running, on this recording. -->
<script lang="ts">
  import { formatDate } from '#lib/format.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import JobProgress from '../JobProgress.svelte';

  let { workbench }: { workbench: Workbench } = $props();
</script>

<ul class="space-y-2">
  {#each workbench.jobs as job (job.id)}
    <li class="surface space-y-1 p-2">
      <JobProgress {job} onretried={(next) => workbench.addJob(next)} />
      <p class="text-caption text-fg-3">{formatDate(job.created_at)}</p>
    </li>
  {:else}
    <li class="text-body text-fg-3">
      Nothing has run on this recording yet. Analyze, clean or extract to start.
    </li>
  {/each}
</ul>
