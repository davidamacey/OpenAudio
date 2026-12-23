<script lang="ts">
  import '../app.css';
  import { onMount, type Snippet } from 'svelte';
  import { listJobs } from '#lib/api/jobs.js';
  import Announcer from '#lib/components/Announcer.svelte';
  import AppSidebar from '#lib/components/shell/AppSidebar.svelte';
  import StatusChips from '#lib/components/shell/StatusChips.svelte';
  import Toasts from '#lib/components/Toasts.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import Skeleton from '#lib/components/ui/Skeleton.svelte';
  import { KIND_LABEL } from '#lib/jobs.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import { limitsStore } from '#lib/stores/limits.svelte.js';
  import { systemStore } from '#lib/stores/system.svelte.js';
  import { toast } from '#lib/stores/toast.svelte.js';

  let { children }: { children: Snippet } = $props();

  onMount(() => {
    const stop = systemStore.watch();
    void limitsStore.load();
    // A long job ends while you are somewhere else: say so.
    const unsubscribe = jobStore.onFinished((job) => {
      const name = KIND_LABEL[job.kind];
      if (job.status === 'failed') toast.error(`${name} failed: ${job.error ?? 'no reason given'}`);
      else if (job.status === 'succeeded') toast.success(`${name} finished`);
    });
    // Jobs that were already running when the page opened.
    for (const status of ['queued', 'running'] as const) {
      // A failure shows in the status chips and on the Jobs page.
      void listJobs({ status, limit: 50 })
        .then((res) => res.items.forEach((job) => jobStore.track(job)))
        .catch(() => {});
    }
    return () => {
      stop();
      unsubscribe();
      jobStore.stop();
    };
  });
</script>

<a
  href="#main"
  class="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-control focus:bg-surface-3 focus:px-3 focus:py-2"
>
  Skip to content
</a>
<div class="min-h-dvh md:flex">
  <AppSidebar />
  <div class="min-w-0 flex-1">
    <header
      class="flex flex-wrap items-center justify-end gap-2 border-b border-line px-4 py-2 md:px-6"
    >
      <StatusChips />
    </header>
    <main id="main" tabindex="-1">
      {#if limitsStore.value}
        {@render children()}
      {:else if limitsStore.error}
        <ErrorState message={limitsStore.error} onretry={() => limitsStore.load()} />
      {:else}
        <Skeleton count={3} />
      {/if}
    </main>
  </div>
</div>

<Toasts />
<Announcer />
