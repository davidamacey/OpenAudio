<!-- A recording made from this one: listen, name it, open it, take it away. -->
<script lang="ts">
  import { errorText } from '#lib/api/client.js';
  import type { Recording } from '#lib/api/models.js';
  import { audioUrl, deleteRecording, getPeaks, renameRecording } from '#lib/api/recordings.js';
  import { formatDate, formatTime } from '#lib/format.js';
  import { DERIVATION_LABEL } from '#lib/recordings.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import AudioPlayer from '../AudioPlayer.svelte';
  import ConfirmDialog from '../ConfirmDialog.svelte';
  import ExportDialog from '../export/ExportDialog.svelte';
  import Icon from '../ui/Icon.svelte';

  let {
    recording,
    workbench,
    player = true,
  }: { recording: Recording; workbench: Workbench; player?: boolean } = $props();

  let dialog = $state<'' | 'export' | 'delete'>('');

  async function rename(input: HTMLInputElement) {
    const name = input.value.trim();
    if (!name || name === recording.name) return void (input.value = recording.name);
    try {
      await renameRecording(recording.id, name);
      await workbench.refreshVersions();
      toast.success('Name saved');
    } catch (err) {
      input.value = recording.name;
      toast.error(errorText(err));
    }
  }

  async function remove() {
    dialog = '';
    try {
      await deleteRecording(recording.id);
      await workbench.refreshVersions();
      toast.success('Deleted');
    } catch (err) {
      toast.error(errorText(err));
    }
  }
</script>

<article class="surface space-y-2 p-2" data-testid="result">
  <div class="flex items-center gap-2">
    <span class="chip chip-accent">{DERIVATION_LABEL[recording.derivation]}</span>
    <input
      class="input min-w-0 flex-1"
      aria-label="Name of {recording.name}"
      value={recording.name}
      maxlength="200"
      onchange={(e) => rename(e.currentTarget)}
    />
  </div>
  <p class="text-meta text-fg-3">
    Saved in your library {formatDate(recording.created_at)}{recording.duration_s == null
      ? ''
      : `, ${formatTime(recording.duration_s)}`}
  </p>
  {#if player}
    <!-- With server peaks the player streams a long file instead of decoding all of it. -->
    {#await getPeaks(recording.id)}
      <div class="h-14 animate-pulse rounded-control bg-surface-2"></div>
    {:then peaks}
      <AudioPlayer
        src={audioUrl(recording.id)}
        label={recording.name}
        peaks={peaks.peaks}
        length={peaks.duration_s}
        downloadable={false}
      />
    {:catch}
      <AudioPlayer src={audioUrl(recording.id)} label={recording.name} downloadable={false} />
    {/await}
  {/if}
  <div class="flex flex-wrap gap-2">
    <a
      aria-label="Open and label {recording.name}"
      class="btn-sm btn-primary"
      href="/r/{recording.id}"
    >
      <Icon name="tag" size={14} /> Open and label
    </a>
    <a
      aria-label="Download {recording.name}"
      class="btn-sm"
      href={audioUrl(recording.id)}
      download="{recording.name}.flac"
    >
      <Icon name="download" size={14} /> Download
    </a>
    <button
      aria-label="Export {recording.name}"
      type="button"
      class="btn-sm"
      onclick={() => (dialog = 'export')}
    >
      Export
    </button>
    <span class="grow"></span>
    <button
      type="button"
      class="btn-sm btn-ghost btn-icon"
      aria-label="Delete {recording.name}"
      onclick={() => (dialog = 'delete')}
    >
      <Icon name="trash-2" size={14} />
    </button>
  </div>
</article>

{#if dialog === 'export'}
  <ExportDialog recordingIds={[recording.id]} initialKind="audio" onclose={() => (dialog = '')} />
{:else if dialog === 'delete'}
  <ConfirmDialog
    title="Delete {recording.name}?"
    message="This version, its own versions and their labels are deleted. The recording it was made from stays."
    onconfirm={remove}
    oncancel={() => (dialog = '')}
  />
{/if}
