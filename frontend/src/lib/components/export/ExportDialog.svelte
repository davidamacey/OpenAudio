<!-- Every export in one place: choose what and which format, watch the job, download. -->
<script lang="ts">
  import { untrack } from 'svelte';
  import { createExport } from '#lib/api/jobs.js';
  import type { ExportFormat, ExportKind, Job, Layer, Speaker } from '#lib/api/models.js';
  import { FORMATS, KINDS, LAYERS, layersFor } from '#lib/exports.js';
  import { formatTimestamp, plural } from '#lib/format.js';
  import { startJob } from '#lib/jobActions.js';
  import { speakerName } from '#lib/speakers.js';
  import JobProgress from '../JobProgress.svelte';
  import Modal from '../Modal.svelte';
  import Segmented from '../ui/Segmented.svelte';

  let {
    recordingIds,
    region = null,
    speakers = [],
    initialKind = 'labels',
    onclose,
  }: {
    recordingIds: string[];
    region?: { start: number; end: number } | null;
    speakers?: Speaker[];
    initialKind?: ExportKind;
    onclose: () => void;
  } = $props();

  // The dialog is mounted fresh each time it opens, so the first values are the ones wanted.
  let kind = $state<ExportKind>(untrack(() => initialKind));
  let chosen = $state<ExportFormat | ''>('');
  let layers = $state<Layer[]>(LAYERS.map((l) => l.value));
  let onlyRegion = $state(untrack(() => !!region));
  let speakerIds = $state<string[]>(untrack(() => speakers.map((s) => s.id)));
  let job = $state<Job | null>(null);
  let busy = $state(false);

  const single = $derived(recordingIds.length === 1);
  const kinds = $derived(KINDS.filter((k) => k.value !== 'speaker_clips' || single));
  const format = $derived(
    FORMATS[kind].find((f) => f.value === chosen)?.value ?? FORMATS[kind][0].value
  );
  const offered = $derived(layersFor(format));
  const usable = $derived(layers.filter((l) => offered.includes(l)));
  const rangeAllowed = $derived(single && !!region && (kind === 'audio' || kind === 'labels'));
  const nothing = $derived(
    (kind === 'labels' && !usable.length) ||
      (kind === 'speaker_clips' && speakers.length > 0 && !speakerIds.length)
  );

  async function run() {
    if (busy || nothing) return;
    busy = true;
    job = await startJob(() =>
      createExport({
        recording_ids: recordingIds,
        kind,
        format,
        layers: kind === 'labels' ? usable : undefined,
        start_s: rangeAllowed && onlyRegion ? region?.start : undefined,
        end_s: rangeAllowed && onlyRegion ? region?.end : undefined,
        speaker_ids: kind === 'speaker_clips' && speakers.length ? speakerIds : undefined,
      })
    );
    busy = false;
  }
</script>

<Modal title="Export {plural(recordingIds.length, 'recording')}" wide {onclose}>
  <form
    class="space-y-4"
    onsubmit={(e) => {
      e.preventDefault();
      void run();
    }}
  >
    <fieldset class="space-y-2">
      <legend class="label">What</legend>
      {#each kinds as k (k.value)}
        <label class="flex items-start gap-2">
          <input type="radio" class="mt-1" bind:group={kind} value={k.value} />
          <span>
            <span class="block text-body">{k.label}</span>
            <span class="block text-meta text-fg-3">{k.hint}</span>
          </span>
        </label>
      {/each}
    </fieldset>

    <Segmented
      label="Format"
      showLabel
      options={FORMATS[kind]}
      value={format}
      onchange={(v) => (chosen = v as ExportFormat)}
    />

    {#if kind === 'labels'}
      <fieldset>
        <legend class="label">Layers</legend>
        <div class="flex flex-wrap gap-x-4 gap-y-1">
          {#each LAYERS.filter((l) => offered.includes(l.value)) as layer (layer.value)}
            <label class="flex items-center gap-2 text-body">
              <input type="checkbox" bind:group={layers} value={layer.value} />
              {layer.label}
            </label>
          {/each}
        </div>
      </fieldset>
    {/if}

    {#if kind === 'speaker_clips' && speakers.length}
      <fieldset>
        <legend class="label">Speakers</legend>
        <div class="flex flex-wrap gap-x-4 gap-y-1">
          {#each speakers as speaker (speaker.id)}
            <label class="flex items-center gap-2 text-body">
              <input type="checkbox" bind:group={speakerIds} value={speaker.id} />
              {speakerName(speaker)}
            </label>
          {/each}
        </div>
      </fieldset>
    {/if}

    {#if rangeAllowed && region}
      <label class="flex items-center gap-2 text-body">
        <input type="checkbox" bind:checked={onlyRegion} />
        Only the selected range ({formatTimestamp(region.start)} to {formatTimestamp(region.end)})
      </label>
    {/if}

    <div class="flex justify-end gap-2">
      <button type="button" class="btn" onclick={onclose}>Close</button>
      <button type="submit" class="btn btn-primary" aria-disabled={busy || nothing}>
        {job ? 'Export again' : 'Export'}
      </button>
    </div>
  </form>

  {#if job}
    <div class="mt-4 border-t border-line pt-4">
      <JobProgress {job} onretried={(next) => (job = next)} />
    </div>
  {/if}
</Modal>
