<script lang="ts">
  import { STEPS } from '#lib/analysis.js';
  import type { EngineInfo } from '#lib/api/models.js';
  import { kindLabel } from '#lib/jobs.js';

  let { engines }: { engines: EngineInfo[] } = $props();

  const label = (work: EngineInfo['serves'][number]): string =>
    work === 'enhance' || work === 'separation'
      ? kindLabel(work)
      : (STEPS.find((step) => step.value === work)?.label ?? work);

  const title = (engine: EngineInfo): string => {
    if (engine.name === 'sound') return 'Second engine, for Clean and Extract';
    if (engine.shared) return "OpenTranscribe's engine, shared with this app";
    return engines.length > 1 ? 'First engine' : 'Engine';
  };

  const work = (engine: EngineInfo): string => {
    if (engine.serves.length) return engine.serves.map(label).join(', ');
    return engine.shared ? 'No model for this app is installed.' : 'No model is installed.';
  };
</script>

<section class="surface p-3">
  <h3 class="mb-2 text-body font-semibold">Audio engines</h3>
  <ul class="space-y-2">
    {#each engines as engine (engine.name)}
      <li>
        <span class="flex flex-wrap items-center gap-2">
          <span class="chip {engine.answers ? 'chip-success' : 'chip-warn'}">
            {engine.answers ? 'Answers' : 'No answer'}
          </span>
          <span class="text-body">{title(engine)}</span>
        </span>
        <span class="block text-meta text-fg-3">
          {#if !engine.answers}
            {engine.problem}. Its jobs wait for up to 15 minutes, then fail.
          {:else}
            {work(engine)}
            <span class="block">
              {engine.card ?? 'No card'}{engine.memory_total_mb
                ? `, ${(engine.memory_total_mb / 1024).toFixed(1)} GB`
                : ''}; {engine.queued} waiting; version {engine.version}
            </span>
            {#if engine.loaded_models.length}
              <span class="block break-words">Loaded: {engine.loaded_models.join(', ')}</span>
            {/if}
          {/if}
          {#if engine.shared}
            <span class="block">
              OpenTranscribe installs, removes and pauses its models, in its model library
              (Settings, Transcription). Nothing can be changed here.
            </span>
          {/if}
        </span>
      </li>
    {:else}
      <li class="text-meta text-fg-3">Not set up on this install.</li>
    {/each}
  </ul>
</section>
