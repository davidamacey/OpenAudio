<!-- One job: state, real progress, its error, and cancel, retry and download. -->
<script lang="ts">
  import type { Job } from '#lib/api/models.js';
  import { formatBytes } from '#lib/format.js';
  import { cancel, retry } from '#lib/jobActions.js';
  import { canCancel, canRetry, isFinished, KIND_LABEL, STATUS_LOOK } from '#lib/jobs.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import Icon from './ui/Icon.svelte';

  let {
    job: given,
    title,
    onretried,
    downloads = true,
  }: {
    job: Job;
    title?: string;
    onretried?: (job: Job) => void;
    downloads?: boolean;
  } = $props();

  // The store has the newest state of a watched job.
  const job = $derived(jobStore.get(given.id) ?? given);
  const name = $derived(title ?? KIND_LABEL[job.kind]);
  const percent = $derived(Math.round(job.progress * 100));

  async function again() {
    const next = await retry(job);
    if (next) onretried?.(next);
  }
</script>

<div class="space-y-2" data-testid="job" data-status={job.status}>
  <div class="flex flex-wrap items-center gap-2">
    <span class="chip {STATUS_LOOK[job.status].chip}">
      {#if job.status === 'running' || job.status === 'cancelling'}
        <Icon name="loader-circle" size={12} class="animate-spin" />
      {/if}
      {STATUS_LOOK[job.status].label}
    </span>
    <span class="text-body">{name}</span>
    <span class="grow"></span>
    {#if canCancel(job.status)}
      <button type="button" class="btn-sm" onclick={() => cancel(job)}>
        Cancel<span class="sr-only">: {name}</span>
      </button>
    {/if}
    {#if canRetry(job.status)}
      <button type="button" class="btn-sm" onclick={again}>
        <Icon name="rotate-ccw" size={14} /> Retry<span class="sr-only">: {name}</span>
      </button>
    {/if}
  </div>
  {#if !isFinished(job.status)}
    <div class="flex items-center gap-2">
      <progress class="progress" max="1" value={job.progress} aria-label="Progress of {name}"
      ></progress>
      <span class="w-10 text-right text-meta text-fg-3 tabular-nums">{percent}%</span>
    </div>
  {/if}
  {#if job.steps.length > 1}
    <ol class="space-y-0.5 text-meta" aria-label="Steps of {name}">
      {#each job.steps as step (step.id)}
        <li class="flex items-center gap-2">
          <span class="chip {STATUS_LOOK[step.status].chip}">{STATUS_LOOK[step.status].label}</span>
          <span class="text-fg-2">{KIND_LABEL[step.kind]}</span>
          {#if step.status === 'running'}
            <span class="text-fg-3 tabular-nums">{Math.round(step.progress * 100)}%</span>
          {/if}
          {#if step.error}<span class="truncate text-danger-text">{step.error}</span>{/if}
        </li>
      {/each}
    </ol>
  {/if}
  {#if job.error}
    <p class="text-meta break-words text-danger-text">{job.error}</p>
  {:else if job.summary}
    <p class="text-meta break-words text-fg-2">{job.summary}</p>
  {/if}
  {#if downloads && job.outputs.length}
    <ul class="flex flex-wrap gap-2">
      {#each job.outputs as output (output.id)}
        <li>
          <a class="btn-sm" href={output.download_url} download>
            <Icon name="download" size={14} />
            {output.name}
            <span class="text-fg-3">{formatBytes(output.size_bytes)}</span>
          </a>
        </li>
      {/each}
    </ul>
  {/if}
</div>
