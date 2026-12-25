<!-- Pull one sound out: say what, say where, choose the quality, compare by ear. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { announce } from '#lib/announce.svelte.js';
  import { separate } from '#lib/api/recordings.js';
  import type { FindSpans, Preset } from '#lib/api/models.js';
  import { formatDate, formatTimestamp } from '#lib/format.js';
  import { isFinished } from '#lib/jobs.js';
  import { soundToolsStore } from '#lib/stores/soundTools.svelte.js';
  import {
    extractions,
    findChoices,
    formOf,
    looksForeign,
    PRESETS,
    problemOf,
    requestOf,
    type Extraction,
  } from '#lib/workbench/separation.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import Icon from '../ui/Icon.svelte';
  import Segmented from '../ui/Segmented.svelte';
  import ABCompare from './ABCompare.svelte';
  import OperationJob from './OperationJob.svelte';
  import RangeFields from './RangeFields.svelte';
  import ResultItem from './ResultItem.svelte';
  import SeparationDetails from './SeparationDetails.svelte';
  import SoundToolOff from './SoundToolOff.svelte';
  import SpanList from './SpanList.svelte';

  let { workbench }: { workbench: Workbench } = $props();
  const uid = $props.id();

  const EXAMPLES = [
    'speech',
    'a dog barking',
    'music',
    'a car horn',
    'applause',
    'keyboard typing',
  ];

  let starting = $state(false);
  let problem = $state('');
  let chosen = $state('');
  let advanced = $state(false);
  let promptField = $state<HTMLInputElement>();

  const form = $derived(workbench.separation);
  const player = $derived(workbench.player);
  const region = $derived(player.region);
  const duration = $derived(workbench.recording?.duration_s ?? player.duration);
  const off = $derived(soundToolsStore.off('separation'));
  const tool = $derived(soundToolsStore.value?.separation);
  const served = $derived(tool?.find_spans ?? []);
  const finding = $derived(findChoices(served));
  const job = $derived(workbench.latestJob('separation'));
  const running = $derived(starting || (!!job && !isFinished(job.status)));
  // What was asked for comes before what was left over.
  const results = $derived(
    extractions([...workbench.results('stem'), ...workbench.results('residual')])
  );
  const result = $derived(results.find((r) => r.key === chosen) ?? results[0]);

  onMount(() => void soundToolsStore.refresh());

  function sourcesOf(one: Extraction) {
    const sources = workbench.recording
      ? [
          {
            recording: workbench.recording,
            label: 'Original',
            // A result starts where the part it was made from starts.
            offset: one.made?.separated?.start_s ?? 0,
          },
        ]
      : [];
    if (one.sound) sources.push({ recording: one.sound, label: 'The sound', offset: 0 });
    if (one.rest) sources.push({ recording: one.rest, label: 'The rest', offset: 0 });
    return sources;
  }

  const nameOf = (one: Extraction) =>
    `${one.made?.separated?.prompt ?? (one.sound ?? one.rest)?.name}, ${formatDate((one.sound ?? one.rest)!.created_at)}`;

  async function run() {
    if (off || running) return;
    problem = problemOf(form, duration, tool);
    if (problem) return;
    starting = true;
    const made = await workbench.start(() =>
      separate(workbench.id, requestOf(form, duration, served))
    );
    if (made) {
      announce('Extracting started');
      // The newest result is the one to compare.
      chosen = '';
    } else {
      // A refusal may be news about the engine.
      void soundToolsStore.refresh();
    }
    starting = false;
  }

  function reuse(one: Extraction) {
    const again = formOf(one.made, duration);
    if (!again) return;
    workbench.separation = again;
    problem = '';
    advanced = true;
    promptField?.focus();
    announce('The form has the settings of this result. Change what you like, then extract.');
  }
</script>

<div class="space-y-5">
  {#if off}
    <SoundToolOff id="{uid}-off" name="Extracting" reason={off} />
  {/if}
  <form
    class="space-y-5"
    onsubmit={(e) => {
      e.preventDefault();
      void run();
    }}
  >
    <section class="space-y-2" aria-labelledby="{uid}-what">
      <h3 id="{uid}-what" class="text-title font-semibold">1. Describe it</h3>
      <label class="label">
        What should be pulled out?
        <input
          bind:this={promptField}
          class="input mt-1"
          bind:value={form.prompt}
          maxlength="200"
          placeholder="a dog barking"
          aria-describedby="{uid}-english"
        />
      </label>
      <p
        id="{uid}-english"
        class="text-meta {looksForeign(form.prompt) ? 'text-warn-text' : 'text-fg-3'}"
        role="status"
      >
        {looksForeign(form.prompt)
          ? 'This does not look like English. The model knows English only, so describe the sound in English.'
          : 'In English: the model knows no other language.'}
      </p>
      <div class="flex flex-wrap gap-1.5" role="group" aria-label="Examples">
        {#each EXAMPLES as example (example)}
          <button type="button" class="chip" onclick={() => (form.prompt = example)}>
            {example}
          </button>
        {/each}
      </div>
    </section>

    <section class="space-y-3" aria-labelledby="{uid}-where">
      <h3 id="{uid}-where" class="text-title font-semibold">2. Where</h3>
      <fieldset class="space-y-1">
        <legend class="label">Work on</legend>
        <label class="flex items-center gap-2 text-body">
          <input type="radio" name="{uid}-work" value={false} bind:group={form.part} />
          The whole recording
        </label>
        <label class="flex items-center gap-2 text-body">
          <input type="radio" name="{uid}-work" value={true} bind:group={form.part} />
          Only a part
        </label>
        {#if form.part}
          <RangeFields bind:from={form.from} bind:to={form.to} name="the part to work on" />
        {/if}
        {#if region}
          <button type="button" class="btn-sm" onclick={() => workbench.workOnPicked()}>
            <Icon name="square-dashed" size={14} /> Work on {formatTimestamp(region.start)} to
            {formatTimestamp(region.end)}
          </button>
        {/if}
      </fieldset>
      <SpanList bind:spans={form.spans} {player} />
      {#if finding.length}
        <div class="space-y-1">
          <Segmented
            label="Find the sound for me"
            showLabel
            options={finding}
            value={form.findSpans}
            onchange={(v) => (form.findSpans = v as FindSpans)}
          />
          <p class="text-meta text-fg-3">
            A model listens for the sound and works on the places where it hears it. Places you
            marked are used too.
          </p>
        </div>
      {:else if !off && tool?.find_spans_reason}
        <div class="space-y-1">
          <p class="label">Find the sound for me</p>
          <p class="text-meta text-fg-3">Not available: {tool.find_spans_reason}.</p>
        </div>
      {/if}
    </section>

    <section class="space-y-2" aria-labelledby="{uid}-quality">
      <h3 id="{uid}-quality" class="text-title font-semibold">3. Quality</h3>
      <div class="flex flex-col gap-1">
        <Segmented
          label="Quality"
          options={PRESETS}
          value={form.preset}
          onchange={(v) => (form.preset = v as Preset)}
        />
        <p class="text-meta text-fg-3" role="status">
          {PRESETS.find((p) => p.value === form.preset)?.hint}
        </p>
      </div>
      <details class="rounded-control border border-line px-3 py-2" bind:open={advanced}>
        <summary class="cursor-pointer text-control">Advanced</summary>
        <div class="mt-2 space-y-3">
          <label class="flex items-center gap-2 text-body">
            <input type="checkbox" bind:checked={form.keepRest} />
            Also keep everything else (the rest)
          </label>
          <label class="label">
            Seed
            <input
              class="input mt-1 tabular-nums"
              bind:value={form.seed}
              inputmode="numeric"
              autocomplete="off"
              placeholder="A new one each time"
              aria-describedby="{uid}-seed"
            />
          </label>
          <p id="{uid}-seed" class="text-meta text-fg-3">
            The same seed with the same settings gives the same result again.
          </p>
        </div>
      </details>
    </section>

    {#if problem}
      <p class="text-body text-danger-text" role="alert">{problem}</p>
    {/if}
    <button
      type="submit"
      class="btn btn-primary w-full"
      aria-disabled={!!off || running || !form.prompt.trim()}
      aria-describedby={off ? `${uid}-off` : undefined}
    >
      <Icon name="audio-lines" />
      {running ? 'Extracting' : 'Extract'}
    </button>
  </form>

  <section class="space-y-2" aria-label="Progress">
    <h3 class="text-title font-semibold">Progress</h3>
    {#if job}
      <OperationJob {job} {workbench} next="Done. Compare it below." />
    {:else}
      <p class="text-meta text-fg-3">Progress shows here once you start.</p>
    {/if}
  </section>

  <section class="space-y-3" aria-label="Compare and keep">
    <h3 class="text-title font-semibold">Compare and keep</h3>
    {#if result}
      {#if results.length > 1}
        <label class="label">
          Result
          <select
            class="select mt-1"
            value={result.key}
            onchange={(e) => (chosen = e.currentTarget.value)}
          >
            {#each results as one (one.key)}
              <option value={one.key}>{nameOf(one)}</option>
            {/each}
          </select>
        </label>
      {/if}
      {#key [result.sound?.id, result.rest?.id].join()}
        <ABCompare sources={sourcesOf(result)} level />
        {#each [result.sound, result.rest] as recording (recording?.id)}
          {#if recording}
            <ResultItem {recording} {workbench} player={false} />
          {/if}
        {/each}
      {/key}
      {#if result.made}
        <SeparationDetails made={result.made} {duration} onreuse={() => reuse(result)} />
      {/if}
    {:else}
      <p class="text-meta text-fg-3">
        Nothing extracted yet. The result appears here next to the original, which is never changed.
      </p>
    {/if}
  </section>
</div>
