<!-- One question and its answer, or how far the job is. -->
<script lang="ts">
  import type { Question } from '#lib/api/models.js';
  import { formatDate, formatTime } from '#lib/format.js';
  import { STATUS_LOOK } from '#lib/jobs.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import Icon from '../ui/Icon.svelte';
  import JobProgress from '../JobProgress.svelte';

  let { question, workbench }: { question: Question; workbench: Workbench } = $props();

  const job = $derived(workbench.jobs.find((j) => j.id === question.job_id));
  const range = $derived(
    question.start_s != null && question.end_s != null
      ? { start: question.start_s, end: question.end_s }
      : null
  );
</script>

<li class="surface space-y-2 p-2" data-testid="question">
  <p class="text-body font-semibold break-words">{question.question}</p>
  <div class="flex flex-wrap items-center gap-2 text-caption text-fg-3">
    {#if range}
      <button type="button" class="chip" onclick={() => workbench.player.playRange(range)}>
        <Icon name="play" size={12} />
        {formatTime(range.start)} to {formatTime(range.end)}
      </button>
    {:else}
      <span class="chip">Whole recording</span>
    {/if}
    <span>{formatDate(question.created_at)}</span>
  </div>
  {#if question.answer}
    <div class="rounded-control border border-line bg-surface-2 p-2">
      <p class="flex items-start gap-1.5 text-caption text-accent-text">
        <Icon name="bot" size={12} class="mt-0.5" />
        {question.label}
      </p>
      <p class="mt-1 text-body break-words whitespace-pre-wrap">{question.answer}</p>
    </div>
  {:else if job}
    <JobProgress {job} downloads={false} onretried={(next) => workbench.addJob(next)} />
  {:else if question.error}
    <p class="text-meta break-words text-danger-text">{question.error}</p>
  {:else}
    <p class="text-meta text-fg-3">
      {question.status ? STATUS_LOOK[question.status].label : 'No answer was saved.'}
    </p>
  {/if}
</li>
