<script lang="ts">
  interface Props {
    value: number;
    max?: number;
    size?: "sm" | "md" | "lg";
    variant?: "primary" | "success" | "warning" | "danger";
    showLabel?: boolean;
    indeterminate?: boolean;
    class?: string;
  }

  let {
    value = 0,
    max = 100,
    size = "md",
    variant = "primary",
    showLabel = false,
    indeterminate = false,
    class: className = "",
  }: Props = $props();

  const percentage = $derived(Math.min(100, Math.max(0, (value / max) * 100)));

  const sizeClasses = {
    sm: "h-1",
    md: "h-2",
    lg: "h-3",
  };

  const variantClasses = {
    primary: "bg-primary-500",
    success: "bg-green-500",
    warning: "bg-yellow-500",
    danger: "bg-red-500",
  };
</script>

<div class="w-full {className}">
  {#if showLabel}
    <div class="flex justify-between text-xs text-gray-400 mb-1">
      <span>Progress</span>
      <span>{percentage.toFixed(0)}%</span>
    </div>
  {/if}

  <div
    class="w-full bg-gray-700 rounded-full overflow-hidden {sizeClasses[size]}"
  >
    {#if indeterminate}
      <div
        class="h-full {variantClasses[variant]} rounded-full animate-shimmer"
        style="width: 50%; animation: indeterminate 1.5s ease-in-out infinite;"
      ></div>
    {:else}
      <div
        class="h-full {variantClasses[
          variant
        ]} rounded-full transition-all duration-300 ease-out"
        style="width: {percentage}%"
        role="progressbar"
        aria-valuenow={value}
        aria-valuemin={0}
        aria-valuemax={max}
      ></div>
    {/if}
  </div>
</div>

<style>
  @keyframes indeterminate {
    0% {
      transform: translateX(-100%);
    }
    100% {
      transform: translateX(300%);
    }
  }
</style>
