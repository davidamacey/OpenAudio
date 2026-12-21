<!-- Bring labels in from a file made elsewhere. -->
<script lang="ts">
  import { importLabels } from '#lib/api/annotations.js';
  import { errorText } from '#lib/api/client.js';
  import type { ImportFormat, Layer } from '#lib/api/models.js';
  import { LAYERS } from '#lib/exports.js';
  import { plural } from '#lib/format.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import Modal from '../Modal.svelte';
  import FilePicker from '../ui/FilePicker.svelte';

  let { workbench, onclose }: { workbench: Workbench; onclose: () => void } = $props();

  let format = $state<ImportFormat>('rttm');
  let layer = $state<Layer | ''>('');
  let file = $state<File | null>(null);
  let busy = $state(false);
  let problem = $state('');

  async function run() {
    if (!file || busy) return;
    busy = true;
    problem = '';
    try {
      const result = await importLabels(workbench.id, format, file, layer || undefined);
      await workbench.editor.load();
      toast.success(`${plural(result.imported, 'label')} imported`);
      onclose();
    } catch (err) {
      problem = errorText(err);
      busy = false;
    }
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
        <option value="srt">SRT</option>
        <option value="vtt">VTT</option>
        <option value="textgrid">TextGrid</option>
      </select>
    </label>
    <label class="label">
      Into layer
      <select class="select mt-1" bind:value={layer}>
        <option value="">As the file says</option>
        {#each LAYERS as l (l.value)}
          <option value={l.value}>{l.label}</option>
        {/each}
      </select>
    </label>
    <FilePicker label="Label file" onchange={(files) => (file = files[0] ?? null)} />
    {#if problem}<p class="text-body text-danger-text" role="alert">{problem}</p>{/if}
    <div class="flex justify-end gap-2">
      <button type="button" class="btn" onclick={onclose}>Cancel</button>
      <button type="submit" class="btn btn-primary" aria-disabled={!file || busy}>
        {busy ? 'Importing' : 'Import'}
      </button>
    </div>
  </form>
</Modal>
