<script lang="ts">
  import { goto } from "$app/navigation";
  import { page } from "$app/stores";
  import { authStore } from "$lib/stores/auth.svelte";
  import type { Snippet } from "svelte";

  let { children }: { children: Snippet } = $props();

  const PUBLIC_ROUTES = ["/login", "/register"];

  let isPublicRoute = $derived(
    PUBLIC_ROUTES.some((route) => $page.url.pathname.startsWith(route)),
  );

  $effect(() => {
    if (!authStore.ready) return;
    if (!authStore.isAuthenticated && !isPublicRoute) {
      const redirect = encodeURIComponent($page.url.pathname + $page.url.search);
      goto(`/login?redirect=${redirect}`);
    }
  });
</script>

{#if !authStore.ready}
  <div class="min-h-screen bg-gray-900 flex items-center justify-center">
    <div class="flex flex-col items-center gap-3">
      <svg
        class="animate-spin h-8 w-8 text-blue-400"
        xmlns="http://www.w3.org/2000/svg"
        fill="none"
        viewBox="0 0 24 24"
      >
        <circle
          class="opacity-25"
          cx="12"
          cy="12"
          r="10"
          stroke="currentColor"
          stroke-width="4"
        />
        <path
          class="opacity-75"
          fill="currentColor"
          d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
        />
      </svg>
      <p class="text-gray-400 text-sm">Loading...</p>
    </div>
  </div>
{:else if authStore.isAuthenticated || isPublicRoute}
  {@render children()}
{/if}
