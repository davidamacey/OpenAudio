<!-- The label vocabulary: names, colours and one-key shortcuts. -->
<script lang="ts">
  import { createLabelClass, deleteLabelClass, updateLabelClass } from '#lib/api/annotations.js';
  import { errorText } from '#lib/api/client.js';
  import type { LabelClass, LabelClassInput } from '#lib/api/models.js';
  import { paletteColor } from '#lib/speakers.js';
  import { labelClassStore } from '#lib/stores/labelClasses.svelte.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import { hotkeyProblem } from '#lib/workbench/shortcuts.js';
  import ConfirmDialog from '../ConfirmDialog.svelte';
  import Modal from '../Modal.svelte';
  import Icon from '../ui/Icon.svelte';

  let { onclose }: { onclose: () => void } = $props();

  let draft = $state<Required<LabelClassInput>>({
    name: '',
    description: null,
    color_index: 0,
    hotkey: null,
  });
  let removing = $state<LabelClass | null>(null);

  async function save(input: LabelClassInput, id?: string): Promise<boolean> {
    input = { ...input, hotkey: input.hotkey?.toLowerCase() ?? null };
    const clash = hotkeyProblem(input.hotkey, labelClassStore.list, id);
    if (clash) {
      toast.error(clash);
      return false;
    }
    try {
      if (id) await updateLabelClass(id, input);
      else await createLabelClass(input);
      await labelClassStore.refresh();
      return true;
    } catch (err) {
      toast.error(errorText(err));
      return false;
    }
  }

  async function add() {
    if (!draft.name.trim()) return;
    if (await save({ ...draft, name: draft.name.trim() })) {
      const next = (draft.color_index + 1) % 8;
      draft = { name: '', description: null, color_index: next, hotkey: null };
    }
  }

  async function remove() {
    const target = removing;
    removing = null;
    if (!target) return;
    try {
      await deleteLabelClass(target.id);
      await labelClassStore.refresh();
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  const fields = (c: LabelClass, change: Partial<LabelClassInput>): LabelClassInput => ({
    name: c.name,
    description: c.description,
    color_index: c.color_index,
    hotkey: c.hotkey,
    ...change,
  });
</script>

{#snippet colors(value: number, onpick: (index: number) => void, name: string)}
  <select
    class="select w-24"
    aria-label="Colour of {name}"
    value={String(value % 8)}
    onchange={(e) => onpick(Number(e.currentTarget.value))}
    style="border-left: 0.5rem solid {paletteColor(value)}"
  >
    {#each { length: 8 } as _, i (i)}
      <option value={String(i)}>Colour {i + 1}</option>
    {/each}
  </select>
{/snippet}

<Modal title="Label classes" wide {onclose}>
  <p class="mb-3 text-meta text-fg-2">
    A class with a key labels the selected range, or relabels the selected label, with one press.
  </p>
  <ul class="space-y-2">
    {#each labelClassStore.list as c (c.id)}
      <li class="flex flex-wrap items-center gap-2">
        <input
          class="input min-w-40 flex-1"
          aria-label="Name of {c.name}"
          value={c.name}
          maxlength="100"
          onchange={(e) => save(fields(c, { name: e.currentTarget.value.trim() || c.name }), c.id)}
        />
        {@render colors(c.color_index, (i) => save(fields(c, { color_index: i }), c.id), c.name)}
        <input
          class="input w-16 text-center"
          aria-label="Key for {c.name}"
          placeholder="Key"
          maxlength="1"
          value={c.hotkey ?? ''}
          onchange={(e) => save(fields(c, { hotkey: e.currentTarget.value || null }), c.id)}
        />
        <button
          type="button"
          class="btn-sm btn-ghost btn-icon"
          aria-label="Delete class {c.name}"
          onclick={() => (removing = c)}
        >
          <Icon name="trash-2" size={14} />
        </button>
      </li>
    {:else}
      <li class="text-body text-fg-3">No classes yet.</li>
    {/each}
  </ul>
  <form
    class="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4"
    onsubmit={(e) => {
      e.preventDefault();
      void add();
    }}
  >
    <input
      class="input min-w-40 flex-1"
      aria-label="New class name"
      placeholder="New class, such as Cough"
      bind:value={draft.name}
      maxlength="100"
    />
    {@render colors(draft.color_index, (i) => (draft.color_index = i), 'the new class')}
    <input
      class="input w-16 text-center"
      aria-label="Key for the new class"
      placeholder="Key"
      maxlength="1"
      value={draft.hotkey ?? ''}
      oninput={(e) => (draft.hotkey = e.currentTarget.value || null)}
    />
    <button type="submit" class="btn" aria-disabled={!draft.name.trim()}>
      <Icon name="plus" /> Add
    </button>
  </form>
</Modal>

{#if removing}
  <ConfirmDialog
    title="Delete the class {removing.name}?"
    message="Labels of this class stay, without a class."
    onconfirm={remove}
    oncancel={() => (removing = null)}
  />
{/if}
