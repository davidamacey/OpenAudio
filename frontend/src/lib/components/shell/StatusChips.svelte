<!-- The server's state at a glance: API, workers, GPU memory and running jobs. -->
<script lang="ts">
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import { systemStore } from '#lib/stores/system.svelte.js';

  const failing = $derived(
    Object.entries(systemStore.health?.checks ?? {})
      .filter(([, check]) => check.status !== 'ok')
      .map(([name]) => name)
  );
  const gpus = $derived(systemStore.info?.gpus ?? []);
  const gb = (mb: number) => (mb / 1024).toFixed(1);
  const running = $derived(jobStore.active.length);
</script>

{#if running}
  <a href="/jobs" class="chip chip-accent">{running} job{running === 1 ? '' : 's'} active</a>
{/if}
{#if systemStore.error}
  <a href="/models" class="chip chip-danger">API unreachable</a>
{:else if systemStore.health}
  <a href="/models" class="chip {failing.length ? 'chip-warn' : 'chip-success'}">
    {failing.length ? `Not ready: ${failing.join(', ')}` : 'Ready'}
  </a>
  {#if systemStore.info}
    <a href="/models" class="chip {systemStore.info.workers.length ? '' : 'chip-warn'}">
      {systemStore.info.workers.length} worker{systemStore.info.workers.length === 1 ? '' : 's'}
    </a>
  {/if}
  {#each gpus as gpu (gpu.index)}
    <a href="/models" class="chip" title={gpu.name}>
      GPU {gb(gpu.memory_used_mb)} / {gb(gpu.memory_total_mb)} GB
    </a>
  {/each}
{:else}
  <span class="chip">Checking server</span>
{/if}
