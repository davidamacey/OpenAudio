<!-- Bring labels in from a file made elsewhere. -->
<script lang="ts">
  import { importLabels } from '#lib/api/annotations.js';
  import type { ImportFormat, Job } from '#lib/api/models.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import JobProgress from '../JobProgress.svelte';
  import Modal from '../Modal.svelte';
  import FilePicker from '../ui/FilePicker.svelte';

  let { workbench, onclose }: { workbench: Workbench; onclose: () => void } = $props();

  let format = $state<ImportFormat>('rttm');
  let file = $state<File | null>(null);
  let job = $state<Job | null>(null);
  let busy = $state(false);

  async function run() {
    if (!file || busy) return;
    busy = true;
    const chosen = file;
    job = await workbench.start(() => importLabels(workbench.id, format, chosen));
    busy = false;
  }
</script>

<Modal title="Import labels" {onclose}>
  <form
    class="space-y-3"
    onsubmit={(e) => {
      e.preventDefault();
      void run();
    }}
  >
    <label class="label">
      Format
      <select class="select mt-1" bind:value={format}>
        <option value="rttm">RTTM</option>
        <option value="audacity">Audacity label track</option>
        <option value="csv">CSV</option>
        <option value="json">JSON</option>
      </select>
    </label>
    <FilePicker label="Label file" onchange={(files) => (file = files[0] ?? null)} />
    {#if job}<JobProgress {job} onretried={(next) => (job = next)} />{/if}
    <div class="flex justify-end gap-2">
      <button type="button" class="btn" onclick={onclose}>Close</button>
      <button type="submit" class="btn btn-primary" aria-disabled={!file || busy}>Import</button>
    </div>
  </form>
</Modal>
