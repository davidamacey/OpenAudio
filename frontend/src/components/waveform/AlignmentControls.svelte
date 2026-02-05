<script lang="ts">
  import { ChevronLeft, ChevronRight, RotateCcw, Wand2 } from "lucide-svelte";
  import Button from "$components/common/Button.svelte";
  import type { TrackAlignment } from "$lib/types/collection";

  interface Props {
    alignment: TrackAlignment;
    step?: number;
    onchange?: (offset: number) => void;
    onautoalign?: () => void;
  }

  let { alignment, step = 0.01, onchange, onautoalign }: Props = $props();

  let inputValue = $state(alignment.offset.toFixed(3));

  $effect(() => {
    inputValue = alignment.offset.toFixed(3);
  });

  function nudgeLeft() {
    const newOffset = alignment.offset - step;
    onchange?.(newOffset);
  }

  function nudgeRight() {
    const newOffset = alignment.offset + step;
    onchange?.(newOffset);
  }

  function reset() {
    onchange?.(0);
  }

  function handleInputChange(event: Event) {
    const target = event.target as HTMLInputElement;
    const value = parseFloat(target.value);
    if (!isNaN(value)) {
      onchange?.(value);
    }
  }

  function handleKeyDown(event: KeyboardEvent) {
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      nudgeLeft();
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      nudgeRight();
    }
  }
</script>

<div class="flex items-center gap-2">
  <span class="text-xs text-gray-400 w-12">Offset:</span>

  <div class="flex items-center gap-1">
    <!-- Nudge Left -->
    <button
      type="button"
      class="p-1 rounded hover:bg-gray-700 text-gray-400 hover:text-white transition-colors"
      onclick={nudgeLeft}
      title="Nudge left ({step}s)"
    >
      <ChevronLeft class="w-4 h-4" />
    </button>

    <!-- Offset Input -->
    <input
      type="number"
      {step}
      value={inputValue}
      onchange={handleInputChange}
      onkeydown={handleKeyDown}
      class="w-20 px-2 py-1 text-xs text-center bg-gray-800 border border-gray-700 rounded
			       text-white focus:border-primary-500 focus:outline-none"
    />

    <!-- Nudge Right -->
    <button
      type="button"
      class="p-1 rounded hover:bg-gray-700 text-gray-400 hover:text-white transition-colors"
      onclick={nudgeRight}
      title="Nudge right ({step}s)"
    >
      <ChevronRight class="w-4 h-4" />
    </button>
  </div>

  <span class="text-xs text-gray-500">s</span>

  <!-- Reset Button -->
  <button
    type="button"
    class="p-1 rounded hover:bg-gray-700 text-gray-400 hover:text-white transition-colors"
    onclick={reset}
    title="Reset offset"
    disabled={alignment.offset === 0}
  >
    <RotateCcw class="w-4 h-4" />
  </button>

  <!-- Auto Align Button -->
  {#if onautoalign}
    <button
      type="button"
      class="flex items-center gap-1 px-2 py-1 rounded text-xs bg-gray-700 hover:bg-gray-600
			       text-gray-300 hover:text-white transition-colors"
      onclick={onautoalign}
      title="Auto-align track"
    >
      <Wand2 class="w-3 h-3" />
      Auto
    </button>
  {/if}
</div>
