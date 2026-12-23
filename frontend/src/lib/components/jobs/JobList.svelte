<!-- Jobs newest first, with live progress. The Jobs and Exports pages differ only in filters. -->
<script lang="ts">
  import { onMount, type Snippet } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import { isStaleCursor } from '#lib/api/paging.js';
  import { listJobs } from '#lib/api/jobs.js';
  import type { Job, JobKind, JobStatus } from '#lib/api/models.js';
  import { formatDate } from '#lib/format.js';
  import { isFinished, KIND_LABEL, STATUS_LOOK } from '#lib/jobs.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import JobProgress from '../JobProgress.svelte';
  import EmptyState from '../ui/EmptyState.svelte';
  import ErrorState from '../ui/ErrorState.svelte';
  import Icon from '../ui/Icon.svelte';
  import Skeleton from '../ui/Skeleton.svelte';

  let { only, empty }: { only?: JobKind; empty: Snippet } = $props();

  const PAGE = 30;
  let jobs = $state.raw<Job[]>([]);
  let cursor = $state<string | null>(null);
  let loading = $state(true);
  let problem = $state('');
  let status = $state<JobStatus | ''>('');
  let kind = $state<JobKind | ''>('');
  let request = 0;

  async function load(mode: 'fresh' | 'more' | 'keep' = 'fresh') {
    const mine = ++request;
    if (mode !== 'keep') loading = true;
    try {
      const res = await listJobs({
        status,
        kind: only ?? kind,
        cursor: mode === 'more' ? (cursor ?? undefined) : undefined,
        limit: mode === 'keep' ? Math.min(200, Math.max(PAGE, jobs.length)) : PAGE,
      });
      if (mine !== request) return;
      jobs = mode === 'more' ? [...jobs, ...res.items] : res.items;
      cursor = res.next_cursor ?? null;
      problem = '';
      for (const job of res.items) if (!isFinished(job.status)) jobStore.track(job);
    } catch (err) {
      if (mine !== request) return;
      if (mode === 'more' && isStaleCursor(err)) return await load('fresh');
      problem = errorText(err);
    } finally {
      if (mine === request) loading = false;
    }
  }

  onMount(() => {
    void load();
    // Jobs can also be started by the chat tool, so look again now and then.
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') void load('keep');
    }, 10_000);
    const stop = jobStore.onFinished(() => void load('keep'));
    return () => {
      clearInterval(timer);
      stop();
    };
  });
</script>

<div class="mb-4 flex flex-wrap gap-2">
  <select class="select max-w-44" aria-label="Status" bind:value={status} onchange={() => load()}>
    <option value="">Any status</option>
    {#each Object.entries(STATUS_LOOK) as [value, look] (value)}
      <option {value}>{look.label}</option>
    {/each}
  </select>
  {#if !only}
    <select class="select max-w-52" aria-label="Kind" bind:value={kind} onchange={() => load()}>
      <option value="">Every kind</option>
      {#each Object.entries(KIND_LABEL) as [value, label] (value)}
        <option {value}>{label}</option>
      {/each}
    </select>
  {/if}
  <button type="button" class="btn btn-ghost btn-icon" aria-label="Refresh" onclick={() => load()}>
    <Icon name="refresh-cw" />
  </button>
</div>

{#if problem}
  <ErrorState message={problem} onretry={() => load()} />
{:else if loading && !jobs.length}
  <Skeleton count={4} />
{:else if !jobs.length}
  {#if status || kind}
    <EmptyState icon="search" title="No jobs match" description="Change the filters." />
  {:else}
    {@render empty()}
  {/if}
{:else}
  <ul class="space-y-2">
    {#each jobs as job (job.id)}
      <li class="surface space-y-1.5 p-3">
        <JobProgress {job} onretried={() => load('keep')} />
        <div class="flex flex-wrap items-center gap-2 text-meta text-fg-3">
          <span>{formatDate(job.created_at)}</span>
          {#if job.requested_via === 'tool'}<span class="chip">From a chat tool</span>{/if}
          {#if job.recording_id}
            <a class="text-accent-text underline" href="/r/{job.recording_id}">Open recording</a>
          {:else if job.collection_id}
            <a class="text-accent-text underline" href="/collections/{job.collection_id}">
              Open collection
            </a>
          {/if}
        </div>
      </li>
    {/each}
  </ul>
  {#if cursor}
    <div class="mt-4 text-center">
      <button type="button" class="btn" disabled={loading} onclick={() => load('more')}>
        Load more
      </button>
    </div>
  {/if}
{/if}
