<!-- Actions on the ticked labels. -->
<script lang="ts">
  import type { LabelClass, Speaker } from '#lib/api/models.js';
  import { plural } from '#lib/format.js';
  import { speakerName } from '#lib/speakers.js';
  import type { AnnotationEditor } from '#lib/workbench/editor.svelte.js';
  import ConfirmDialog from '../ConfirmDialog.svelte';
  import Icon from '../ui/Icon.svelte';

  let {
    editor,
    classes,
    speakers,
  }: { editor: AnnotationEditor; classes: LabelClass[]; speakers: Speaker[] } = $props();

  let text = $state('');
  let confirming = $state(false);
  const ids = $derived([...editor.checked]);
  const oneLayer = $derived(
    new Set(editor.items.filter((a) => editor.checked.has(a.id)).map((a) => a.layer)).size === 1
  );
  const mergeable = $derived(ids.length > 1 && oneLayer);

  function pick(select: HTMLSelectElement, field: 'label_class_id' | 'speaker_id') {
    if (select.value) void editor.bulkSet(ids, { [field]: select.value });
    select.value = '';
  }
</script>

<div
  class="space-y-2 rounded-control border border-accent-line bg-surface-3 p-2"
  role="group"
  aria-label="Ticked labels"
>
  <div class="flex flex-wrap items-center gap-2">
    <span class="text-body">{ids.length} ticked</span>
    <button type="button" class="btn-sm btn-ghost" onclick={() => editor.checked.clear()}>
      Clear
    </button>
    <span class="grow"></span>
    <button
      type="button"
      class="btn-sm"
      aria-disabled={!mergeable}
      title={mergeable ? undefined : 'Tick two or more labels of one layer'}
      onclick={() => mergeable && editor.merge(ids)}
    >
      <Icon name="combine" size={14} /> Merge
    </button>
    <button type="button" class="btn-sm btn-danger" onclick={() => (confirming = true)}>
      <Icon name="trash-2" size={14} /> Delete
    </button>
  </div>
  <div class="grid grid-cols-2 gap-2">
    <select
      class="select"
      aria-label="Set the class of the ticked labels"
      onchange={(e) => pick(e.currentTarget, 'label_class_id')}
    >
      <option value="">Set class</option>
      {#each classes as c (c.id)}
        <option value={c.id}>{c.name}</option>
      {/each}
    </select>
    <select
      class="select"
      aria-label="Set the speaker of the ticked labels"
      onchange={(e) => pick(e.currentTarget, 'speaker_id')}
    >
      <option value="">Set speaker</option>
      {#each speakers as s (s.id)}
        <option value={s.id}>{speakerName(s)}</option>
      {/each}
    </select>
  </div>
  <form
    class="flex gap-2"
    onsubmit={(e) => {
      e.preventDefault();
      if (text.trim()) void editor.bulkSet(ids, { label: text.trim() });
      text = '';
    }}
  >
    <input class="input" aria-label="New text for the ticked labels" bind:value={text} />
    <button type="submit" class="btn-sm shrink-0" aria-disabled={!text.trim()}>Set text</button>
  </form>
</div>

{#if confirming}
  <ConfirmDialog
    title="Delete {plural(ids.length, 'label')}?"
    message="You can bring them back with Undo."
    onconfirm={() => {
      confirming = false;
      void editor.remove(ids);
    }}
    oncancel={() => (confirming = false)}
  />
{/if}
