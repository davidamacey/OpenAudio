<script lang="ts">
  import { goto } from "$app/navigation";
  import { page } from "$app/stores";
  import { authStore } from "$lib/stores/auth.svelte";

  let email = $state("");
  let password = $state("");
  let submitting = $state(false);

  const redirectUrl = $derived(
    $page.url.searchParams.get("redirect") || "/",
  );

  const justRegistered = $derived(
    $page.url.searchParams.get("registered") === "1",
  );

  // Redirect away from login when auth is disabled
  $effect(() => {
    if (authStore.authDisabled) {
      goto("/library");
    }
  });

  async function handleSubmit(e: Event) {
    e.preventDefault();
    if (submitting) return;
    submitting = true;
    authStore.clearError();

    try {
      await authStore.login(email, password);
      goto(redirectUrl);
    } catch {
      // Error is set in authStore
    } finally {
      submitting = false;
    }
  }
</script>

<svelte:head>
  <title>Sign In - OpenAudio</title>
</svelte:head>

<div class="min-h-screen bg-gray-900 flex items-center justify-center px-4">
  <div class="w-full max-w-md">
    <div class="bg-gray-800 border border-gray-700 rounded-xl p-8 shadow-2xl">
      <!-- Branding -->
      <div class="text-center mb-8">
        <div class="flex items-center justify-center gap-2 mb-2">
          <svg
            xmlns="http://www.w3.org/2000/svg"
            width="32"
            height="32"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
            class="text-blue-400"
          >
            <path d="M2 10v3" />
            <path d="M6 6v11" />
            <path d="M10 3v18" />
            <path d="M14 8v7" />
            <path d="M18 5v13" />
            <path d="M22 10v3" />
          </svg>
          <h1 class="text-2xl font-bold text-white">OpenAudio</h1>
        </div>
        <p class="text-gray-400 text-sm">Sign in to your account</p>
      </div>

      <!-- Success (after registration) -->
      {#if justRegistered}
        <div
          class="mb-6 p-3 bg-green-900/50 border border-green-700 rounded-lg text-green-300 text-sm"
        >
          Account created successfully. Sign in to continue.
        </div>
      {/if}

      <!-- Error -->
      {#if authStore.error}
        <div
          class="mb-6 p-3 bg-red-900/50 border border-red-700 rounded-lg text-red-300 text-sm"
        >
          {authStore.error}
        </div>
      {/if}

      <!-- Form -->
      <form onsubmit={handleSubmit} class="space-y-5">
        <div>
          <label
            for="email"
            class="block text-sm font-medium text-gray-300 mb-1.5"
          >
            Email address
          </label>
          <input
            id="email"
            type="email"
            bind:value={email}
            required
            autocomplete="email"
            class="w-full px-3 py-2.5 bg-gray-700 border border-gray-600 rounded-lg text-white
                   placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500
                   focus:border-transparent transition-colors"
            placeholder="you@example.com"
          />
        </div>

        <div>
          <label
            for="password"
            class="block text-sm font-medium text-gray-300 mb-1.5"
          >
            Password
          </label>
          <input
            id="password"
            type="password"
            bind:value={password}
            required
            autocomplete="current-password"
            class="w-full px-3 py-2.5 bg-gray-700 border border-gray-600 rounded-lg text-white
                   placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500
                   focus:border-transparent transition-colors"
            placeholder="Enter your password"
          />
        </div>

        <button
          type="submit"
          disabled={submitting || !email || !password}
          class="w-full py-2.5 px-4 bg-blue-600 hover:bg-blue-500 disabled:bg-blue-600/50
                 disabled:cursor-not-allowed text-white font-medium rounded-lg
                 transition-colors flex items-center justify-center gap-2"
        >
          {#if submitting}
            <svg
              class="animate-spin h-4 w-4"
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
            Signing in...
          {:else}
            Sign in
          {/if}
        </button>
      </form>

      <!-- Register link -->
      <p class="mt-6 text-center text-sm text-gray-400">
        Don't have an account?
        <a href="/register" class="text-blue-400 hover:text-blue-300 font-medium">
          Create one
        </a>
      </p>
    </div>
  </div>
</div>
