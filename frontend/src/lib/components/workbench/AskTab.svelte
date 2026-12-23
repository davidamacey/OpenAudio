<!-- Captions of the audio, and questions about it for one of two engines. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { ask, listEngines, listQuestions } from '#lib/api/ask.js';
  import { errorText } from '#lib/api/client.js';
  import { isStaleCursor } from '#lib/api/paging.js';
  import type { AskEngine, AskEngineInfo, Question } from '#lib/api/models.js';
  import { analyze } from '#lib/api/recordings.js';
  import { formatTime } from '#lib/format.js';
  import { isFinished } from '#lib/jobs.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import { limitsStore } from '#lib/stores/limits.svelte.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import ErrorState from '../ui/ErrorState.svelte';
  import Icon from '../ui/Icon.svelte';
  import Segmented from '../ui/Segmented.svelte';
  import Skeleton from '../ui/Skeleton.svelte';
  import OperationJob from './OperationJob.svelte';
  import QuestionCard from './QuestionCard.svelte';

  let { workbench }: { workbench: Workbench } = $props();

  const ENGINES: { value: AskEngine; label: string; hint: string }[] = [
    { value: 'listen', label: 'Listen', hint: 'A small model hears the audio.' },
    {
      value: 'read',
      label: 'Read',
      hint: 'A language model reads the analysis; it does not hear the audio.',
    },
  ];

  const player = $derived(workbench.player);
  const captions = $derived(workbench.editor.items.filter((a) => a.layer === 'caption'));
  const job = $derived(workbench.latestJob('caption', 'analyze'));
  const describing = $derived(!!job && !isFinished(job.status));

  let engines = $state.raw<AskEngineInfo[] | null>(null);
  let engine = $state<AskEngine>('listen');
  let text = $state('');
  let sending = $state(false);

  let questions = $state.raw<Question[]>([]);
  let cursor = $state<string | null>(null);
  let loading = $state(true);
  let problem = $state('');

  const info = $derived(engines?.find((e) => e.engine === engine));
  /** Captions are heard by the listen engine; the reason it is off is shown below the question. */
  const cannotDescribe = $derived(engines?.find((e) => e.engine === 'listen')?.ready === false);
  const ready = $derived(!!text.trim() && !!info?.ready && !sending);
  /** Seconds the question is about, and whether the engine takes that many. */
  const asked = $derived(
    player.region ? player.region.end - player.region.start : workbench.recording?.duration_s
  );
  const tooLong = $derived(!!info?.max_audio_s && !!asked && asked > info.max_audio_s);

  async function readEngines() {
    try {
      engines = await listEngines();
      if (!engines.find((e) => e.engine === engine)?.ready) {
        engine = engines.find((e) => e.ready)?.engine ?? engine;
      }
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  async function load(more = false) {
    problem = '';
    try {
      const res = await listQuestions(workbench.id, more ? (cursor ?? undefined) : undefined);
      questions = more ? [...questions, ...res.items] : res.items;
      cursor = res.next_cursor ?? null;
    } catch (err) {
      if (more && isStaleCursor(err)) return await load();
      problem = errorText(err);
    } finally {
      loading = false;
    }
  }

  onMount(() => {
    void readEngines();
    void load();
    // The answer is in the list once its job ends.
    return jobStore.onFinished((done) => {
      if (done.recording_id !== workbench.id) return;
      if (done.kind === 'ask_audio' || done.kind === 'ask_text') void load();
    });
  });

  async function send() {
    if (!ready || tooLong) return;
    sending = true;
    try {
      const res = await ask(workbench.id, {
        question: text.trim(),
        engine,
        start_s: player.region?.start,
        end_s: player.region?.end,
      });
      workbench.addJob(res.job);
      questions = [res.question, ...questions.filter((q) => q.id !== res.question.id)];
      jobStore.track(res.job);
      text = '';
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      sending = false;
    }
  }
</script>

<div class="space-y-5">
  <section class="space-y-2" aria-label="Captions">
    <h3 class="text-title font-semibold">Captions</h3>
    {#if job && (describing || job.status === 'failed')}
      <OperationJob {job} {workbench} next="" />
    {/if}
    {#if captions.length}
      <ul class="space-y-1">
        {#each captions as caption (caption.id)}
          <li data-testid="caption">
            <button
              type="button"
              class="flex w-full items-start gap-2 rounded-control px-2 py-1 text-left hover:bg-surface-2"
              onclick={() => player.playRange({ start: caption.start_s, end: caption.end_s })}
            >
              <span class="shrink-0 pt-0.5 text-meta text-fg-3 tabular-nums">
                {formatTime(caption.start_s)}
              </span>
              <span class="min-w-0 text-body break-words">{caption.label}</span>
            </button>
          </li>
        {/each}
      </ul>
    {:else}
      <p class="text-meta text-fg-3">No captions yet.</p>
    {/if}
    <button
      type="button"
      class="btn w-full"
      aria-disabled={describing || cannotDescribe}
      onclick={() =>
        !describing && !cannotDescribe && workbench.start(() => analyze(workbench.id, ['caption']))}
    >
      <Icon name="message-square-text" />
      {describing ? 'Describing' : captions.length ? 'Describe again' : 'Describe the audio'}
    </button>
  </section>

  <form
    class="space-y-3"
    aria-label="Ask a question"
    onsubmit={(e) => {
      e.preventDefault();
      void send();
    }}
  >
    <h3 class="text-title font-semibold">Ask</h3>
    <label class="label">
      Question
      <textarea
        class="input mt-1"
        rows="2"
        maxlength={limitsStore.current.max_question_chars}
        placeholder="How many people speak?"
        bind:value={text}></textarea>
    </label>
    {#if engines}
      <div class="space-y-1">
        <Segmented
          label="Answer by"
          showLabel
          options={ENGINES.map((o) => ({
            value: o.value,
            label: o.label,
            disabled: !engines?.find((e) => e.engine === o.value)?.ready,
          }))}
          value={engine}
          onchange={(v) => (engine = v as AskEngine)}
        />
        <p class="text-meta text-fg-3">{ENGINES.find((o) => o.value === engine)?.hint}</p>
        {#each engines.filter((e) => !e.ready) as off (off.engine)}
          <p class="text-meta text-warn-text" data-testid="engine-off">
            {ENGINES.find((o) => o.value === off.engine)?.label} is off: {off.reason ??
              'not set up'}
          </p>
        {/each}
      </div>
    {/if}
    <p class="text-meta text-fg-3 tabular-nums">
      {player.region
        ? `About ${formatTime(player.region.start)} to ${formatTime(player.region.end)}`
        : 'About the whole recording. Pick a range to ask about part of it.'}
    </p>
    {#if tooLong && info?.max_audio_s}
      <p class="text-meta text-warn-text">
        Listen hears up to {formatTime(info.max_audio_s)} at once. Pick a shorter range.
      </p>
    {/if}
    <button type="submit" class="btn btn-primary w-full" aria-disabled={!ready || tooLong}>
      <Icon name="message-square-text" />
      {sending ? 'Sending' : 'Ask'}
    </button>
  </form>

  <section class="space-y-2" aria-label="Questions so far">
    <h3 class="text-title font-semibold">Answers</h3>
    {#if problem}
      <ErrorState message={problem} onretry={() => load()} />
    {:else if loading}
      <Skeleton count={2} height="h-20" />
    {:else if !questions.length}
      <p class="text-meta text-fg-3">Nothing asked yet.</p>
    {:else}
      <ul class="space-y-2">
        {#each questions as question (question.id)}
          <QuestionCard {question} {workbench} />
        {/each}
      </ul>
      {#if cursor}
        <button type="button" class="btn w-full" onclick={() => load(true)}>Load more</button>
      {/if}
    {/if}
  </section>
</div>
