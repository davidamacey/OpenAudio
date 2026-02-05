<script lang="ts">
  import type { Snippet } from "svelte";
  import { X } from "lucide-svelte";

  interface Props {
    open: boolean;
    title?: string;
    size?: "sm" | "md" | "lg" | "xl" | "full";
    closeOnBackdrop?: boolean;
    closeOnEscape?: boolean;
    showCloseButton?: boolean;
    onclose?: () => void;
    children: Snippet;
    footer?: Snippet;
  }

  let {
    open = $bindable(false),
    title = "",
    size = "md",
    closeOnBackdrop = true,
    closeOnEscape = true,
    showCloseButton = true,
    onclose,
    children,
    footer,
  }: Props = $props();

  const sizeClasses = {
    sm: "max-w-sm",
    md: "max-w-md",
    lg: "max-w-lg",
    xl: "max-w-xl",
    full: "max-w-4xl",
  };

  function handleClose() {
    open = false;
    onclose?.();
  }

  function handleBackdropClick(event: MouseEvent) {
    if (closeOnBackdrop && event.target === event.currentTarget) {
      handleClose();
    }
  }

  function handleKeydown(event: KeyboardEvent) {
    if (closeOnEscape && event.key === "Escape") {
      handleClose();
    }
  }

  $effect(() => {
    if (open) {
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }

    return () => {
      document.body.style.overflow = "";
    };
  });
</script>

<svelte:window onkeydown={handleKeydown} />

{#if open}
  <div
    class="fixed inset-0 z-50 flex items-center justify-center p-4"
    role="dialog"
    aria-modal="true"
    aria-labelledby={title ? "modal-title" : undefined}
  >
    <!-- Backdrop -->
    <div
      class="absolute inset-0 bg-black/70 backdrop-blur-sm animate-fade-in"
      onclick={handleBackdropClick}
      onkeydown={(e) =>
        e.key === "Enter" && handleBackdropClick(e as unknown as MouseEvent)}
      role="button"
      tabindex="-1"
    ></div>

    <!-- Modal content -->
    <div
      class="relative w-full {sizeClasses[
        size
      ]} bg-gray-800 rounded-xl shadow-2xl border border-gray-700 animate-slide-up"
    >
      <!-- Header -->
      {#if title || showCloseButton}
        <div
          class="flex items-center justify-between px-6 py-4 border-b border-gray-700"
        >
          {#if title}
            <h2 id="modal-title" class="text-lg font-semibold text-white">
              {title}
            </h2>
          {:else}
            <div></div>
          {/if}

          {#if showCloseButton}
            <button
              type="button"
              class="p-1 text-gray-400 hover:text-white hover:bg-gray-700 rounded-lg transition-colors"
              onclick={handleClose}
              aria-label="Close modal"
            >
              <X class="w-5 h-5" />
            </button>
          {/if}
        </div>
      {/if}

      <!-- Body -->
      <div class="px-6 py-4 max-h-[70vh] overflow-y-auto">
        {@render children()}
      </div>

      <!-- Footer -->
      {#if footer}
        <div
          class="px-6 py-4 border-t border-gray-700 flex items-center justify-end gap-3"
        >
          {@render footer()}
        </div>
      {/if}
    </div>
  </div>
{/if}
