<!-- Upload a short clip and find the recordings that contain it. -->
<script lang="ts">
  import { findClipFile } from '#lib/api/search.js';
  import type { Job } from '#lib/api/models.js';
  import { isFinished } from '#lib/jobs.js';
  import { startJob } from '#lib/jobActions.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import { limitsStore } from '#lib/stores/limits.svelte.js';
  import EmptyState from '../ui/EmptyState.svelte';
  import FilePicker from '../ui/FilePicker.svelte';
  import Icon from '../ui/Icon.svelte';
  import ClipResults from './ClipResults.svelte';

  const maxClipS = limitsStore.current.max_clip_s;

  let file = $state.raw<File | null>(null);
  let job = $state.raw<Job | null>(null);
  let sending = $state(false);

  const current = $derived(job && (jobStore.get(job.id) ?? job));
  const searching = $derived(sending || (!!current && !isFinished(current.status)));

  async function run() {
    if (!file || searching) return;
    const clip = file;
    sending = true;
    job = await startJob(() => findClipFile(clip));
    sending = false;
  }
</script>

<form
  class="surface mb-4 flex max-w-xl flex-col gap-3 p-4"
  onsubmit={(e) => {
    e.preventDefault();
    void run();
  }}
>
  <FilePicker
    label="Clip to look for"
    accept="audio/*,video/*"
    onchange={(files) => (file = files[0] ?? null)}
  />
  <p class="text-meta text-fg-3">
    Up to {maxClipS} seconds. It finds the same audio, even re-encoded or with some noise, not a new take
    of the same words.
  </p>
  <button type="submit" class="btn btn-primary self-start" aria-disabled={!file || searching}>
    <Icon name="fingerprint-pattern" />
    {searching ? 'Searching' : 'Find this clip'}
  </button>
</form>

{#if job}
  <ClipResults {job} onretried={(next) => (job = next)} />
{:else}
  <EmptyState
    icon="fingerprint-pattern"
    title="Find where a clip comes from"
    description="Results list each recording that contains the clip, and where."
  />
{/if}
