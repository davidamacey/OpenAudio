<script lang="ts">
  import { goto } from "$app/navigation";
  import { register, getPasswordPolicy, type PasswordPolicyResponse } from "$lib/api/auth";
  import { authStore } from "$lib/stores/auth.svelte";

  let email = $state("");
  let password = $state("");
  let confirmPassword = $state("");
  let fullName = $state("");
  let submitting = $state(false);
  let error = $state<string | null>(null);
  let policy = $state<PasswordPolicyResponse | null>(null);

  // Redirect away from register when auth is disabled
  $effect(() => {
    if (authStore.authDisabled) {
      goto("/library");
    }
  });

  // Load password policy on mount
  $effect(() => {
    getPasswordPolicy()
      .then((p) => (policy = p))
      .catch(() => {});
  });

  const passwordMismatch = $derived(
    confirmPassword.length > 0 && password !== confirmPassword,
  );

  function validatePassword(pw: string): string | null {
    if (!policy) return null;
    if (pw.length < policy.min_length)
      return `Password must be at least ${policy.min_length} characters`;
    if (policy.require_uppercase && !/[A-Z]/.test(pw))
      return "Password must contain an uppercase letter";
    if (policy.require_lowercase && !/[a-z]/.test(pw))
      return "Password must contain a lowercase letter";
    if (policy.require_digit && !/\d/.test(pw))
      return "Password must contain a digit";
    if (policy.require_special && !/[!@#$%^&*()_+\-=\[\]{};':"\\|,.<>\/?]/.test(pw))
      return "Password must contain a special character";
    return null;
  }

  const passwordError = $derived(password.length > 0 ? validatePassword(password) : null);
  const canSubmit = $derived(
    email.length > 0 &&
      password.length > 0 &&
      confirmPassword.length > 0 &&
      !passwordMismatch &&
      !passwordError &&
      !submitting,
  );

  async function handleSubmit(e: Event) {
    e.preventDefault();
    if (!canSubmit) return;
    submitting = true;
    error = null;

    try {
      await register(email, password, fullName || undefined);
      goto("/login?registered=1");
    } catch (err: any) {
      error = err?.message || "Registration failed. Please try again.";
    } finally {
      submitting = false;
    }
  }
</script>

<svelte:head>
  <title>Register - OpenAudio</title>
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
        <p class="text-gray-400 text-sm">Create your account</p>
      </div>

      <!-- Error -->
      {#if error}
        <div
          class="mb-6 p-3 bg-red-900/50 border border-red-700 rounded-lg text-red-300 text-sm"
        >
          {error}
        </div>
      {/if}

      <!-- Form -->
      <form onsubmit={handleSubmit} class="space-y-5">
        <div>
          <label
            for="fullName"
            class="block text-sm font-medium text-gray-300 mb-1.5"
          >
            Full name <span class="text-gray-500">(optional)</span>
          </label>
          <input
            id="fullName"
            type="text"
            bind:value={fullName}
            autocomplete="name"
            class="w-full px-3 py-2.5 bg-gray-700 border border-gray-600 rounded-lg text-white
                   placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500
                   focus:border-transparent transition-colors"
            placeholder="Your name"
          />
        </div>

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
            autocomplete="new-password"
            class="w-full px-3 py-2.5 bg-gray-700 border border-gray-600 rounded-lg text-white
                   placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500
                   focus:border-transparent transition-colors"
            class:border-red-500={passwordError}
            placeholder="Create a password"
          />
          {#if passwordError}
            <p class="mt-1 text-xs text-red-400">{passwordError}</p>
          {/if}
          {#if policy && !passwordError && password.length === 0}
            <p class="mt-1 text-xs text-gray-500">
              Min {policy.min_length} chars, uppercase, lowercase, digit, special character
            </p>
          {/if}
        </div>

        <div>
          <label
            for="confirmPassword"
            class="block text-sm font-medium text-gray-300 mb-1.5"
          >
            Confirm password
          </label>
          <input
            id="confirmPassword"
            type="password"
            bind:value={confirmPassword}
            required
            autocomplete="new-password"
            class="w-full px-3 py-2.5 bg-gray-700 border border-gray-600 rounded-lg text-white
                   placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-blue-500
                   focus:border-transparent transition-colors"
            class:border-red-500={passwordMismatch}
            placeholder="Confirm your password"
          />
          {#if passwordMismatch}
            <p class="mt-1 text-xs text-red-400">Passwords do not match</p>
          {/if}
        </div>

        <button
          type="submit"
          disabled={!canSubmit}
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
            Creating account...
          {:else}
            Create account
          {/if}
        </button>
      </form>

      <!-- Login link -->
      <p class="mt-6 text-center text-sm text-gray-400">
        Already have an account?
        <a href="/login" class="text-blue-400 hover:text-blue-300 font-medium">
          Sign in
        </a>
      </p>
    </div>
  </div>
</div>
