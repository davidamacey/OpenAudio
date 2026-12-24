<!-- Clean or analyze several recordings as one batch job with its own progress. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { ALL_STEPS } from '#lib/analysis.js';
  import type { AnalysisStep, BatchOperation, CleanSettings, Job } from '#lib/api/models.js';
  import { runBatch } from '#lib/api/recordings.js';
  import { plural } from '#lib/format.js';
  import { startJob } from '#lib/jobActions.js';
  import { soundToolsStore } from '#lib/stores/soundTools.svelte.js';
  import CleanOptions from '../CleanOptions.svelte';
  import JobProgress from '../JobProgress.svelte';
  import Modal from '../Modal.svelte';
  import StepPicker from '../StepPicker.svelte';
  import SoundToolOff from '../workbench/SoundToolOff.svelte';

  let {
    operation,
    recordingIds,
    onclose,
  }: { operation: BatchOperation; recordingIds: string[]; onclose: () => void } = $props();

  let cleanOptions = $state<CleanSettings>({
    strength: 0.7,
    normalize_lufs: -16,
    score_quality: true,
  });
  let steps = $state<AnalysisStep[]>([...ALL_STEPS]);
  let job = $state<Job | null>(null);
  let busy = $state(false);

  const off = $derived(operation === 'clean' ? soundToolsStore.off('enhance') : '');
  const nothing = $derived(!!off || (operation === 'analyze' && !steps.length));
  const verb = $derived(operation === 'clean' ? 'Clean' : 'Analyze');

  onMount(() => void soundToolsStore.refresh());

  async function run() {
    if (busy || nothing) return;
    busy = true;
    job = await startJob(() =>
      runBatch(recordingIds, operation, operation === 'clean' ? cleanOptions : { steps })
    );
    busy = false;
  }
</script>

<Modal title="{verb} {plural(recordingIds.length, 'recording')}" {onclose}>
  {#if job}
    <div class="space-y-3">
      <JobProgress {job} title="{verb} batch" onretried={(next) => (job = next)} />
      <p class="text-meta text-fg-3">
        This keeps running if you close the dialog. Follow it on the
        <a class="text-accent-text underline" href="/jobs">Jobs page</a>.
      </p>
      <div class="flex justify-end">
        <button type="button" class="btn btn-primary" onclick={onclose}>Done</button>
      </div>
    </div>
  {:else}
    <form
      class="space-y-4"
      onsubmit={(e) => {
        e.preventDefault();
        void run();
      }}
    >
      {#if off}
        <SoundToolOff id="batch-off" name="Cleaning" reason={off} />
      {/if}
      {#if operation === 'clean'}
        <p class="text-body text-fg-2">
          Each recording gets a cleaned copy. The originals stay as they are.
        </p>
        <CleanOptions bind:value={cleanOptions} />
      {:else}
        <StepPicker bind:value={steps} />
      {/if}
      <div class="flex justify-end gap-2">
        <button type="button" class="btn" onclick={onclose}>Cancel</button>
        <button type="submit" class="btn btn-primary" aria-disabled={busy || nothing}>
          {verb}
        </button>
      </div>
    </form>
  {/if}
</Modal>
