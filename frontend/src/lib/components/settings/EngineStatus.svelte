<!-- Whether the two question engines are ready, and why not. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { listEngines } from '#lib/api/ask.js';
  import { errorText } from '#lib/api/client.js';
  import type { AskEngineInfo } from '#lib/api/models.js';
  import { shortName } from '#lib/modelJobs.js';
  import ErrorState from '../ui/ErrorState.svelte';
  import Skeleton from '../ui/Skeleton.svelte';

  const ABOUT = {
    listen: { name: 'Listen', text: 'A small model on this server hears the audio.' },
    read: {
      name: 'Read',
      text: 'A language model reads the analysis; it does not hear the audio. Set TEXT_LLM_URL to turn it on.',
    },
  };

  let engines = $state.raw<AskEngineInfo[] | null>(null);
  let problem = $state('');

  async function load() {
    problem = '';
    try {
      engines = await listEngines();
    } catch (err) {
      problem = errorText(err);
    }
  }

  onMount(() => void load());
</script>

<section class="surface space-y-3 p-4">
  <h2 class="text-title font-semibold">Questions about audio</h2>
  {#if problem}
    <ErrorState message={problem} onretry={load} />
  {:else if !engines}
    <Skeleton count={2} height="h-16" />
  {:else}
    <ul class="space-y-2">
      {#each engines as engine (engine.engine)}
        <li class="rounded-control border border-line p-3" data-testid="engine">
          <div class="flex flex-wrap items-center gap-2">
            <span class="text-body font-semibold">{ABOUT[engine.engine].name}</span>
            <span class="chip {engine.ready ? 'chip-success' : 'chip-warn'}">
              {engine.ready ? 'Ready' : 'Off'}
            </span>
            {#if engine.model_key}
              <span class="text-meta break-all text-fg-3" title={engine.model_key}>
                {shortName(engine.model_key)}
              </span>
            {/if}
          </div>
          <p class="mt-1 text-meta text-fg-2">{ABOUT[engine.engine].text}</p>
          {#if !engine.ready && engine.reason}
            <p class="text-meta text-warn-text">{engine.reason}</p>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</section>
