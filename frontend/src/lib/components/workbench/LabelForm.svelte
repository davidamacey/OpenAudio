<!-- The fields of one label. Each change is saved as soon as it is made. -->
<script lang="ts">
  import type { Annotation, LabelClass, Layer, Speaker } from '#lib/api/models.js';
  import { LAYERS } from '#lib/exports.js';
  import { formatTimestamp, parseTimestamp } from '#lib/format.js';
  import { speakerName } from '#lib/speakers.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import type { AnnotationEditor } from '#lib/workbench/editor.svelte.js';
  import type { Player } from '#lib/workbench/player.svelte.js';
  import Icon from '../ui/Icon.svelte';
  import Kbd from '../ui/Kbd.svelte';
  import SyntheticHint from '../SyntheticHint.svelte';

  let {
    annotation,
    editor,
    player,
    classes,
    speakers,
  }: {
    annotation: Annotation;
    editor: AnnotationEditor;
    player: Player;
    classes: LabelClass[];
    speakers: Speaker[];
  } = $props();

  const splittable = $derived(
    player.time > annotation.start_s + 0.02 && player.time < annotation.end_s - 0.02
  );

  function setTime(side: 'start_s' | 'end_s', input: HTMLInputElement) {
    const value = parseTimestamp(input.value);
    const next = { start_s: annotation.start_s, end_s: annotation.end_s, [side]: value };
    if (value === null || next.start_s >= next.end_s || value > player.duration + 0.001) {
      toast.error('Enter a time inside the recording, with the start before the end.');
      input.value = formatTimestamp(annotation[side]);
      return;
    }
    if (value !== annotation[side]) void editor.update(annotation.id, { [side]: value });
  }

  function commit(e: KeyboardEvent) {
    // Enter saves and gives the keys back to the page.
    if (e.key === 'Enter') (e.currentTarget as HTMLElement).blur();
  }
</script>

<div class="space-y-2 rounded-control border border-accent-line bg-surface-2 p-2">
  {#if annotation.layer === 'synthetic' && annotation.confidence != null}
    <SyntheticHint score={annotation.confidence} />
  {/if}
  <label class="label mb-0">
    Text
    <input
      id="label-text"
      class="input mt-1"
      value={annotation.label ?? ''}
      maxlength="2000"
      onkeydown={commit}
      onchange={(e) => editor.update(annotation.id, { label: e.currentTarget.value || null })}
    />
  </label>
  <div class="grid grid-cols-2 gap-2">
    <label class="label mb-0">
      Start
      <input
        class="input mt-1 tabular-nums"
        value={formatTimestamp(annotation.start_s)}
        onkeydown={commit}
        onchange={(e) => setTime('start_s', e.currentTarget)}
      />
    </label>
    <label class="label mb-0">
      End
      <input
        class="input mt-1 tabular-nums"
        value={formatTimestamp(annotation.end_s)}
        onkeydown={commit}
        onchange={(e) => setTime('end_s', e.currentTarget)}
      />
    </label>
    <label class="label mb-0">
      Class
      <select
        class="select mt-1"
        value={annotation.label_class_id ?? ''}
        onchange={(e) =>
          editor.update(annotation.id, { label_class_id: e.currentTarget.value || null })}
      >
        <option value="">None</option>
        {#each classes as c (c.id)}
          <option value={c.id}>{c.name}</option>
        {/each}
      </select>
    </label>
    <label class="label mb-0">
      Speaker
      <select
        class="select mt-1"
        value={annotation.speaker_id ?? ''}
        onchange={(e) =>
          editor.update(annotation.id, { speaker_id: e.currentTarget.value || null })}
      >
        <option value="">None</option>
        {#each speakers as s (s.id)}
          <option value={s.id}>{speakerName(s)}</option>
        {/each}
      </select>
    </label>
    <label class="label col-span-2 mb-0">
      Layer
      <select
        class="select mt-1"
        value={annotation.layer}
        onchange={(e) => editor.update(annotation.id, { layer: e.currentTarget.value as Layer })}
      >
        {#each LAYERS as layer (layer.value)}
          <option value={layer.value}>{layer.label}</option>
        {/each}
      </select>
    </label>
  </div>
  <div class="flex flex-wrap gap-2">
    <button
      type="button"
      class="btn-sm"
      onclick={() => player.playRange({ start: annotation.start_s, end: annotation.end_s })}
    >
      <Icon name="play" size={14} /> Play
    </button>
    <button
      type="button"
      class="btn-sm"
      aria-disabled={!splittable}
      title={splittable ? undefined : 'Move the playhead inside this label first'}
      onclick={() => splittable && editor.split(annotation.id, player.time)}
    >
      <Icon name="split" size={14} /> Split at playhead <Kbd combo="s" />
    </button>
    <span class="grow"></span>
    <button
      type="button"
      class="btn-sm btn-ghost text-danger-text"
      onclick={() => editor.remove([annotation.id])}
    >
      <Icon name="trash-2" size={14} /> Delete
    </button>
  </div>
</div>
