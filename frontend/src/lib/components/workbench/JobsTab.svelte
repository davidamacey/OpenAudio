<!-- Everything that has run, or is running, on this recording. -->
<script lang="ts">
  import { onDestroy } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import type { IntegrityReport } from '#lib/api/models.js';
  import { verifyOriginal } from '#lib/api/recordings.js';
  import { formatDate } from '#lib/format.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import JobProgress from '../JobProgress.svelte';

  let { workbench }: { workbench: Workbench } = $props();

  let report = $state<IntegrityReport | null>(null);
  let checking = $state(false);
  const leaving = new AbortController();
  onDestroy(() => leaving.abort());

  async function verify() {
    if (checking) return;
    checking = true;
    try {
      report = await verifyOriginal(workbench.id, leaving.signal);
    } catch (err) {
      if (!leaving.signal.aborted) toast.error(errorText(err));
    } finally {
      checking = false;
    }
  }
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

<section class="mt-4 space-y-2 border-t border-line pt-3" aria-label="File integrity">
  <h3 class="text-title font-semibold">File integrity</h3>
  <p class="text-meta text-fg-2">
    Checks that the stored original still matches the fingerprint taken when it arrived.
  </p>
  <button type="button" class="btn-sm" aria-disabled={checking} onclick={verify}>
    {checking ? 'Checking' : 'Check the original'}
  </button>
  {#if report}
    <p class="text-meta {report.ok ? 'text-success-text' : 'text-danger-text'}" role="status">
      {report.detail}
    </p>
    <p class="font-mono text-caption break-all text-fg-3">SHA-256 {report.stored_sha256}</p>
  {/if}
</section>
