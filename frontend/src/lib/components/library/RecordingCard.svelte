<script lang="ts">
  import type { Recording } from '#lib/api/models.js';
  import { audioUrl } from '#lib/api/recordings.js';
  import { formatBytes, formatDate, formatTime } from '#lib/format.js';
  import { DERIVATION_LABEL, formatLine } from '#lib/recordings.js';
  import CardPlayer from './CardPlayer.svelte';

  let {
    recording,
    selected,
    onselect,
  }: { recording: Recording; selected: boolean; onselect: () => void } = $props();
</script>

<article class="surface flex flex-col gap-2 p-3 {selected ? 'ring-2 ring-accent' : ''}">
  <div class="flex items-start gap-2">
    <input
      type="checkbox"
      class="mt-1"
      checked={selected}
      onchange={onselect}
      aria-label="Select {recording.name}"
    />
    <h2 class="min-w-0 flex-1 text-title font-semibold">
      <a class="block truncate hover:text-accent" href="/r/{recording.id}" title={recording.name}>
        {recording.name}
      </a>
    </h2>
  </div>
  <div class="flex flex-wrap items-center gap-1.5 text-meta text-fg-3">
    {#if recording.status === 'ingesting'}
      <span class="chip chip-warn">Processing</span>
    {:else if recording.status === 'failed'}
      <span class="chip chip-danger">Failed</span>
    {/if}
    {#if recording.derivation !== 'original'}
      <span class="chip chip-accent">{DERIVATION_LABEL[recording.derivation]}</span>
    {/if}
    {#if recording.analyses.includes('diarization')}<span class="chip">Speakers</span>{/if}
    {#if recording.analyses.includes('transcription')}<span class="chip">Transcript</span>{/if}
    {#if recording.duration_s != null}<span>{formatTime(recording.duration_s)}</span>{/if}
    <span>{formatLine(recording)}</span>
    {#if recording.size_bytes != null}<span>{formatBytes(recording.size_bytes)}</span>{/if}
    <span>{formatDate(recording.created_at)}</span>
  </div>
  {#if recording.status === 'ready'}
    <CardPlayer
      src={audioUrl(recording.id)}
      label={recording.name}
      seconds={recording.duration_s ?? 0}
    />
  {:else if recording.error}
    <p class="line-clamp-2 text-meta text-danger-text">{recording.error}</p>
  {/if}
  <a aria-label="Open {recording.name}" class="btn-sm mt-auto self-start" href="/r/{recording.id}">
    Open
  </a>
</article>
