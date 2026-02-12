<script lang="ts" module>
  import {
    X,
    CheckCircle,
    AlertCircle,
    AlertTriangle,
    Info,
  } from "lucide-svelte";

  export type ToastType = "success" | "error" | "warning" | "info";

  export interface ToastMessage {
    id: string;
    type: ToastType;
    title: string;
    message?: string;
    duration?: number;
  }

  const toasts = $state<ToastMessage[]>([]);

  export function showToast(
    type: ToastType,
    title: string,
    message?: string,
    duration = 5000,
  ): string {
    const id = (typeof crypto !== "undefined" && crypto.randomUUID)
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
    toasts.push({ id, type, title, message, duration });

    if (duration > 0) {
      setTimeout(() => dismissToast(id), duration);
    }

    return id;
  }

  export function dismissToast(id: string) {
    const index = toasts.findIndex((t) => t.id === id);
    if (index !== -1) {
      toasts.splice(index, 1);
    }
  }

  export function clearAllToasts() {
    toasts.length = 0;
  }

  export const toast = {
    success: (title: string, message?: string) =>
      showToast("success", title, message),
    error: (title: string, message?: string) =>
      showToast("error", title, message),
    warning: (title: string, message?: string) =>
      showToast("warning", title, message),
    info: (title: string, message?: string) =>
      showToast("info", title, message),
  };
</script>

<script lang="ts">
  const typeConfig = {
    success: {
      icon: CheckCircle,
      bgColor: "bg-green-900/50",
      borderColor: "border-green-500",
      iconColor: "text-green-400",
    },
    error: {
      icon: AlertCircle,
      bgColor: "bg-red-900/50",
      borderColor: "border-red-500",
      iconColor: "text-red-400",
    },
    warning: {
      icon: AlertTriangle,
      bgColor: "bg-yellow-900/50",
      borderColor: "border-yellow-500",
      iconColor: "text-yellow-400",
    },
    info: {
      icon: Info,
      bgColor: "bg-blue-900/50",
      borderColor: "border-blue-500",
      iconColor: "text-blue-400",
    },
  };
</script>

{#if toasts.length > 0}
  <div class="fixed bottom-4 right-4 z-50 flex flex-col gap-3 max-w-sm">
    {#each toasts as toast (toast.id)}
      {@const config = typeConfig[toast.type]}
      {@const Icon = config.icon}
      <div
        class="flex items-start gap-3 p-4 rounded-lg border backdrop-blur-sm shadow-lg animate-slide-up {config.bgColor} {config.borderColor}"
        role="alert"
      >
        <Icon
          class="w-5 h-5 flex-shrink-0 {config.iconColor}"
        />

        <div class="flex-1 min-w-0">
          <p class="font-medium text-white">{toast.title}</p>
          {#if toast.message}
            <p class="mt-1 text-sm text-gray-300">{toast.message}</p>
          {/if}
        </div>

        <button
          type="button"
          class="p-1 text-gray-400 hover:text-white rounded transition-colors"
          onclick={() => dismissToast(toast.id)}
          aria-label="Dismiss"
        >
          <X class="w-4 h-4" />
        </button>
      </div>
    {/each}
  </div>
{/if}
