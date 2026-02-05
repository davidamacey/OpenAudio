<script lang="ts">
  import "../app.css";
  import Header from "$components/layout/Header.svelte";
  import Toast from "$components/common/Toast.svelte";

  let { children } = $props();
</script>

<div class="min-h-screen bg-gray-900 text-gray-100 flex flex-col">
  <Header />

  <main class="flex-1">
    {@render children()}
  </main>

  <footer class="border-t border-gray-800 py-6">
    <div class="container mx-auto px-4">
      <div class="flex items-center justify-between text-sm text-gray-500">
        <p>OpenAudio - Multi-track Audio Analysis Platform</p>
        <p>Built with SvelteKit + FastAPI</p>
      </div>
    </div>
  </footer>

  <Toast />
</div>
