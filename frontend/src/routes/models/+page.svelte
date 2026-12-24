<script lang="ts">
  import { onMount } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import type { ModelInfo, ModelState } from '#lib/api/models.js';
  import { listModels } from '#lib/api/system.js';
  import EngineCard from '#lib/components/EngineCard.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import PageHeader from '#lib/components/ui/PageHeader.svelte';
  import PageShell from '#lib/components/ui/PageShell.svelte';
  import Skeleton from '#lib/components/ui/Skeleton.svelte';
  import Icon from '#lib/components/ui/Icon.svelte';
  import { formatBytes } from '#lib/format.js';
  import { shortName, withJobs } from '#lib/modelJobs.js';
  import { systemStore } from '#lib/stores/system.svelte.js';

  const STATE: Record<ModelState, { chip: string; label: string }> = {
    absent: { chip: 'chip-danger', label: 'Weights missing' },
    idle: { chip: '', label: 'Not loaded' },
    loading: { chip: 'chip-warn', label: 'Loading' },
    loaded: { chip: 'chip-success', label: 'Loaded' },
  };

  const CHECK = {
    ok: { chip: 'chip-success', label: 'OK' },
    degraded: { chip: 'chip-warn', label: 'Limited' },
    fail: { chip: 'chip-danger', label: 'Failing' },
  };

  let models = $state<ModelInfo[] | null>(null);
  let problem = $state('');

  async function load() {
    try {
      models = await listModels();
      problem = '';
    } catch (err) {
      problem = errorText(err);
    }
  }

  onMount(() => {
    void load();
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') void load();
    }, 5000);
    return () => clearInterval(timer);
  });

  const info = $derived(systemStore.info);
  const checks = $derived(Object.entries(systemStore.health?.checks ?? {}));
  const mb = (value: number) => `${(value / 1024).toFixed(1)} GB`;
</script>

<PageShell title="Models">
  <PageHeader
    title="Models"
    description="A model is loaded into GPU memory on first use and unloaded when idle."
  />

  {#if problem}
    <ErrorState message={problem} onretry={load} />
  {/if}
  {#if !models}
    {#if !problem}<Skeleton count={6} />{/if}
  {:else if !models.length}
    <EmptyState icon="cpu" title="No models registered" />
  {:else}
    <div class="card-grid">
      {#each withJobs(models) as m (m.key + m.task)}
        <article class="surface flex gap-3 p-3">
          <span
            class="flex size-9 shrink-0 items-center justify-center rounded-control {m.job.tint}"
          >
            <Icon name={m.job.icon} size={18} />
          </span>
          <div class="min-w-0 space-y-1">
            <h2 class="text-body font-semibold">{m.job.name}</h2>
            <p class="text-meta break-words text-fg-2" title={m.key}>{shortName(m.key)}</p>
            <!-- An outside service has no weights here; absent means nobody configured it. -->
            {#if m.key === 'text-llm' && m.state === 'absent'}
              <span class="chip">Not set up</span>
            {:else}
              <span class="chip {STATE[m.state].chip}">{STATE[m.state].label}</span>
            {/if}
            <p class="text-meta text-fg-3">
              {m.vram_gb ? `${m.vram_gb} GB VRAM` : 'Runs on the CPU'} · {m.licence}
            </p>
            {#if m.revision}
              <p class="text-meta text-fg-3" title={m.revision}>
                Revision <code>{m.revision.slice(0, 12)}</code>
              </p>
            {/if}
          </div>
        </article>
      {/each}
    </div>
  {/if}

  <h2 class="mt-6 mb-2 text-title font-semibold">Server</h2>
  {#if systemStore.error}
    <ErrorState message={systemStore.error} onretry={() => systemStore.refresh()} />
  {:else if !info}
    <Skeleton count={3} />
  {:else}
    <div class="card-grid">
      <section class="surface p-3">
        <h3 class="mb-2 text-body font-semibold">Health</h3>
        <ul class="space-y-1">
          {#each checks as [name, check] (name)}
            <li class="flex flex-wrap items-center gap-2">
              <span class="chip {CHECK[check.status].chip}">{CHECK[check.status].label}</span>
              <span class="text-body">{name}</span>
              {#if check.detail}<span class="text-meta text-fg-3">{check.detail}</span>{/if}
            </li>
          {/each}
        </ul>
        <p class="mt-2 text-meta text-fg-3">Version {info.version}</p>
      </section>
      <EngineCard engines={info.engines} />
      <section class="surface p-3">
        <h3 class="mb-2 text-body font-semibold">Workers</h3>
        <ul class="space-y-1 text-body">
          {#each info.workers as worker (worker.name)}
            <li>
              <span class="break-all">{worker.name}</span>
              <span class="block text-meta text-fg-3">
                Queues {worker.queues.join(', ')}; {worker.active} active
              </span>
            </li>
          {:else}
            <li class="text-warn-text">No worker is answering. Jobs stay queued.</li>
          {/each}
        </ul>
      </section>
      <section class="surface p-3">
        <h3 class="mb-2 text-body font-semibold">GPU and disk</h3>
        <ul class="space-y-2 text-meta">
          {#each info.gpus as gpu (gpu.index)}
            <li>
              <span class="text-body">{gpu.name}</span>
              <progress
                class="progress"
                max={gpu.memory_total_mb}
                value={gpu.memory_used_mb}
                aria-label="Memory of {gpu.name}"
              ></progress>
              <span class="text-fg-3">
                {mb(gpu.memory_used_mb)} of {mb(gpu.memory_total_mb)} used
              </span>
            </li>
          {:else}
            <li class="text-fg-3">
              GPU memory is not reported here; the GPU worker holds the card.
            </li>
          {/each}
          {#each info.disks as disk (disk.path)}
            <li class="text-fg-2">
              {disk.path}: {formatBytes(disk.free_bytes)} free of {formatBytes(disk.total_bytes)}
            </li>
          {/each}
        </ul>
      </section>
    </div>
  {/if}
</PageShell>
