<script lang="ts">
  import { onMount } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import type { ModelInfo } from '#lib/api/models.js';
  import { listModels } from '#lib/api/system.js';
  import Modal from '../Modal.svelte';
  import ErrorState from '../ui/ErrorState.svelte';
  import Skeleton from '../ui/Skeleton.svelte';

  let { onclose }: { onclose: () => void } = $props();

  // What each job does, in the reader's words. Which model does it comes from the server.
  const JOBS: Record<ModelInfo['task'], string> = {
    enhance: 'Noise removal',
    vad: 'Finding speech',
    diarization: 'Who spoke when',
    embedding: 'Recognising a voice',
    events: 'Naming sounds',
    emotion: 'Emotion',
    transcription: 'Words and timestamps',
    separation: 'Extracting a sound',
    features: 'Loudness and tempo',
  };

  const STEPS = [
    ['Add audio', 'Upload a file or record one. Video works too; the original is kept untouched.'],
    [
      'Clean or extract',
      'Remove noise, or describe a sound to pull out. Each result is a new copy.',
    ],
    ['Analyze', 'Models mark speakers, speech, sounds, emotion and words on the timeline.'],
    ['Label and correct', 'Edit any mark by hand. Your edits survive a new analysis.'],
    ['Export', 'Take labels or audio with you, or call the same jobs from a chat tool.'],
  ];

  let models = $state<ModelInfo[] | null>(null);
  let problem = $state('');

  async function load() {
    try {
      models = (await listModels()).filter((m) => m.state !== 'absent');
      problem = '';
    } catch (err) {
      problem = errorText(err);
    }
  }

  onMount(() => void load());
</script>

<Modal title="About OpenAudio" wide {onclose}>
  <div class="space-y-4 text-body text-fg-2">
    <p>
      OpenAudio cleans, extracts, analyzes and labels audio with open models on your own hardware.
      Nothing is sent to a cloud service.
    </p>

    <section class="space-y-2">
      <h3 class="font-semibold text-fg-1">How it works</h3>
      <ol class="list-decimal space-y-1 pl-5">
        {#each STEPS as [name, text] (name)}
          <li><span class="font-medium text-fg-1">{name}.</span> {text}</li>
        {/each}
      </ol>
      <p class="text-meta text-fg-3">
        Jobs run one at a time on the GPU. A model loads the first time it is needed, which can take
        a minute, and unloads when idle.
      </p>
    </section>

    <section class="space-y-2">
      <h3 class="font-semibold text-fg-1">Models in use</h3>
      {#if problem}
        <ErrorState message={problem} onretry={load} />
      {:else if !models}
        <Skeleton count={3} />
      {:else}
        <ul class="divide-y divide-line">
          {#each models as m (m.key + m.task)}
            <li class="flex flex-wrap items-baseline justify-between gap-x-3 py-1.5">
              <span class="font-medium text-fg-1">{JOBS[m.task]}</span>
              <span class="min-w-0 text-meta break-all text-fg-3">{m.key} · {m.licence}</span>
            </li>
          {/each}
        </ul>
      {/if}
    </section>

    <p class="text-meta text-fg-3">
      OpenAudio is licensed AGPL-3.0; each model keeps its own licence. Interface styling from
      OpenSpeakers and Cropwright (AGPL-3.0). Icons by Lucide (ISC). Fonts Inter and JetBrains Mono
      (OFL-1.1).
      <a class="text-accent-text underline" href="/docs" target="_blank" rel="noopener">
        API documentation
      </a>
    </p>
  </div>
</Modal>
