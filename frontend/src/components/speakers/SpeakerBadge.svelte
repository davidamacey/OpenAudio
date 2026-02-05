<script lang="ts">
  import { User } from "lucide-svelte";
  import type { Speaker } from "$lib/types/speaker";

  interface Props {
    speaker: Speaker;
    size?: "sm" | "md" | "lg";
    showLabel?: boolean;
    interactive?: boolean;
    selected?: boolean;
    onclick?: () => void;
  }

  let {
    speaker,
    size = "md",
    showLabel = true,
    interactive = false,
    selected = false,
    onclick,
  }: Props = $props();

  const sizeClasses = {
    sm: "h-6 text-xs gap-1.5",
    md: "h-8 text-sm gap-2",
    lg: "h-10 text-base gap-2",
  };

  const iconSizes = {
    sm: "w-3 h-3",
    md: "w-4 h-4",
    lg: "w-5 h-5",
  };

  const dotSizes = {
    sm: "w-2 h-2",
    md: "w-3 h-3",
    lg: "w-4 h-4",
  };
</script>

{#if interactive}
  <button
    type="button"
    class="inline-flex items-center px-2 rounded-full transition-all
		       {sizeClasses[size]}
		       {selected
      ? 'ring-2 ring-offset-2 ring-offset-gray-900'
      : 'hover:opacity-80'}"
    style="background-color: {speaker.color}20; color: {speaker.color}; {selected
      ? `--tw-ring-color: ${speaker.color}`
      : ''}"
    {onclick}
  >
    <span
      class="rounded-full {dotSizes[size]}"
      style="background-color: {speaker.color}"
    ></span>
    {#if showLabel}
      <span class="font-medium truncate max-w-24">{speaker.label}</span>
    {/if}
  </button>
{:else}
  <div
    class="inline-flex items-center px-2 rounded-full {sizeClasses[size]}"
    style="background-color: {speaker.color}20; color: {speaker.color}"
  >
    <span
      class="rounded-full {dotSizes[size]}"
      style="background-color: {speaker.color}"
    ></span>
    {#if showLabel}
      <span class="font-medium truncate max-w-24">{speaker.label}</span>
    {/if}
  </div>
{/if}
