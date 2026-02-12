<script lang="ts">
  import { ChevronDown, ChevronRight, EyeOff } from "lucide-svelte";

  interface Props {
    label: string;
    model?: string;
    color?: string;
    collapsed: boolean;
    hasSubRows: boolean;
    ontoggle?: () => void;
    onhide?: () => void;
  }

  let { label, model, color, collapsed, hasSubRows, ontoggle, onhide }: Props =
    $props();
</script>

<div
  class="group/label flex items-center gap-1.5 w-48 flex-shrink-0 px-3 py-1 text-xs truncate border-r border-gray-700/30 sticky left-0 z-10 bg-gray-900"
>
  {#if hasSubRows}
    <button
      type="button"
      class="p-0.5 rounded hover:bg-gray-700 text-gray-400 hover:text-white transition-colors"
      onclick={ontoggle}
    >
      {#if collapsed}
        <ChevronRight class="w-3 h-3" />
      {:else}
        <ChevronDown class="w-3 h-3" />
      {/if}
    </button>
  {:else}
    <span class="w-4"></span>
  {/if}

  {#if color}
    <span
      class="w-2 h-2 rounded-full flex-shrink-0"
      style="background-color: {color}"
    ></span>
  {/if}

  <span class="text-gray-300 truncate font-medium" title={model ? `${label} (${model})` : label}>{label}</span>

  {#if onhide}
    <button
      type="button"
      class="ml-auto p-0.5 rounded opacity-0 group-hover/label:opacity-100 hover:bg-gray-700 text-gray-500 hover:text-gray-300 transition-all"
      onclick={onhide}
      title="Hide {label}"
    >
      <EyeOff class="w-3 h-3" />
    </button>
  {/if}
</div>
