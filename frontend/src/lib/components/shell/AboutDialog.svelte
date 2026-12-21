<script lang="ts">
  import { onMount } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import type { ModelInfo } from '#lib/api/models.js';
  import { listModels } from '#lib/api/system.js';
  import Modal from '../Modal.svelte';
  import { JOBS, shortName } from '#lib/modelJobs.js';
  import type { IconName } from '../ui/iconRegistry.js';
  import Icon from '../ui/Icon.svelte';
  import ErrorState from '../ui/ErrorState.svelte';
  import Skeleton from '../ui/Skeleton.svelte';

  let { onclose }: { onclose: () => void } = $props();

  const STEPS: { name: string; text: string; icon: IconName }[] = [
    { name: 'Add audio', icon: 'upload', text: 'Upload or record. Video works too.' },
    {
      name: 'Clean or extract',
      icon: 'wand-sparkles',
      text: 'Remove noise or pull out one sound.',
    },
    { name: 'Analyze', icon: 'audio-waveform', text: 'Speakers, sounds, emotion and words.' },
    { name: 'Label', icon: 'tag', text: 'Fix any mark. Your edits are kept.' },
    { name: 'Export', icon: 'download', text: 'Labels or audio, or use it from chat.' },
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

  const jobs = $derived(
    Object.entries(JOBS)
      .map(([task, job]) => ({ ...job, models: models?.filter((m) => m.task === task) ?? [] }))
      .filter((job) => job.models.length)
  );
</script>

<Modal title="About OpenAudio" wide {onclose}>
  <div class="space-y-5 text-body text-fg-2">
    <div class="flex items-center gap-4 rounded-card border border-accent-line bg-accent-soft p-4">
      <img src="/favicon.svg" alt="" class="size-14 shrink-0" />
      <div>
        <p class="text-title font-semibold text-fg-1">Clean, extract and label audio</p>
        <p>Open models on your own hardware. Nothing is sent to a cloud service.</p>
      </div>
    </div>

    <section class="space-y-2">
      <h3 class="font-semibold text-fg-1">How it works</h3>
      <ol class="grid gap-2 sm:grid-cols-5">
        {#each STEPS as step, i (step.name)}
          <li class="rounded-card border border-line bg-surface-2 p-3">
            <div class="mb-2 flex items-center justify-between text-accent-text">
              <Icon name={step.icon} size={20} />
              <span class="text-meta text-fg-3 tabular-nums">{i + 1}</span>
            </div>
            <p class="font-medium text-fg-1">{step.name}</p>
            <p class="text-meta text-fg-3">{step.text}</p>
          </li>
        {/each}
      </ol>
    </section>

    <section class="space-y-2">
      <h3 class="font-semibold text-fg-1">Models in use</h3>
      {#if problem}
        <ErrorState message={problem} onretry={load} />
      {:else if !models}
        <Skeleton count={3} />
      {:else}
        <ul class="grid gap-2 sm:grid-cols-2">
          {#each jobs as job (job.name)}
            <li class="flex gap-3 rounded-card border border-line bg-surface-2 p-3">
              <span
                class="flex size-9 shrink-0 items-center justify-center rounded-control {job.tint}"
              >
                <Icon name={job.icon} size={18} />
              </span>
              <div class="min-w-0">
                <p class="font-medium text-fg-1">{job.name}</p>
                {#each job.models as m (m.key)}
                  <p class="text-meta break-words text-fg-3" title="{m.key} · {m.licence}">
                    <span class="text-fg-2">{shortName(m.key)}</span>
                    · {m.licence}
                  </p>
                {/each}
              </div>
            </li>
          {/each}
        </ul>
        <p class="text-meta text-fg-3">
          The GPU runs one job at a time. A model loads when first needed, which can take a minute.
        </p>
      {/if}
    </section>

    <p class="border-t border-line pt-3 text-meta text-fg-3">
      OpenAudio is licensed AGPL-3.0; each model keeps its own licence. Interface styling from
      OpenSpeakers and Cropwright (AGPL-3.0). Icons by Lucide (ISC). Fonts Inter and JetBrains Mono
      (OFL-1.1).
      <a class="text-accent-text underline" href="/docs" target="_blank" rel="noopener">
        API documentation
      </a>
    </p>
  </div>
</Modal>
