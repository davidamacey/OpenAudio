<script lang="ts">
  import "../app.css";
  import { onMount } from "svelte";
  import Header from "$components/layout/Header.svelte";
  import Toast from "$components/common/Toast.svelte";
  import AuthGuard from "$components/auth/AuthGuard.svelte";
  import { authStore } from "$lib/stores/auth.svelte";

  let { children } = $props();

  onMount(() => {
    authStore.init();
  });
</script>

{#snippet appShell()}
  <div class="min-h-screen bg-gray-900 text-gray-100 flex flex-col">
    <Header />

    <main class="flex-1">
      {@render children()}
    </main>

    <footer class="flex-shrink-0 border-t border-gray-800 py-2">
      <div class="container mx-auto px-4">
        <div class="flex items-center justify-between text-xs text-gray-500">
          <p>&copy; 2026 OpenAudio. All rights reserved.</p>
          <p>Built with SvelteKit + FastAPI</p>
        </div>
      </div>
    </footer>

    <Toast />
  </div>
{/snippet}

{#if authStore.authDisabled}
  {@render appShell()}
{:else if !authStore.ready}
  <!-- Wait for auth status check before rendering -->
  <div class="min-h-screen bg-gray-900 flex items-center justify-center">
    <Toast />
  </div>
{:else}
  <AuthGuard>
    {@render appShell()}
  </AuthGuard>
{/if}
