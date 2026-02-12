<script lang="ts">
  import { Check, X, Edit3 } from "lucide-svelte";

  interface Props {
    speakerId: string;
    currentLabel: string;
    onsave?: (speakerId: string, newLabel: string) => void;
  }

  let { speakerId, currentLabel, onsave }: Props = $props();

  let isEditing = $state(false);
  let editValue = $state(currentLabel);

  function startEdit() {
    editValue = currentLabel;
    isEditing = true;
  }

  function save() {
    if (editValue.trim() && editValue !== currentLabel) {
      onsave?.(speakerId, editValue.trim());
    }
    isEditing = false;
  }

  function cancel() {
    editValue = currentLabel;
    isEditing = false;
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === "Enter") {
      event.preventDefault();
      save();
    } else if (event.key === "Escape") {
      event.preventDefault();
      cancel();
    }
  }
</script>

{#if isEditing}
  <div class="flex items-center gap-1">
    <input
      type="text"
      bind:value={editValue}
      onkeydown={handleKeyDown}
      class="px-1.5 py-0.5 text-xs bg-gray-700 border border-gray-600 rounded text-white w-24 focus:outline-none focus:border-primary-500"
      autofocus
    />
    <button
      type="button"
      class="p-0.5 text-green-400 hover:text-green-300 transition-colors"
      onclick={save}
      title="Save"
    >
      <Check class="w-3 h-3" />
    </button>
    <button
      type="button"
      class="p-0.5 text-red-400 hover:text-red-300 transition-colors"
      onclick={cancel}
      title="Cancel"
    >
      <X class="w-3 h-3" />
    </button>
  </div>
{:else}
  <button
    type="button"
    class="flex items-center gap-1 text-xs text-gray-300 hover:text-white transition-colors group"
    onclick={startEdit}
    title="Click to edit speaker name"
  >
    <span class="truncate max-w-[80px]">{currentLabel}</span>
    <Edit3 class="w-3 h-3 opacity-0 group-hover:opacity-100 transition-opacity" />
  </button>
{/if}
