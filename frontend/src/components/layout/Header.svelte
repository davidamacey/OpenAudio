<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import { goto } from "$app/navigation";
  import { page } from "$app/stores";
  import {
    AudioLines,
    FileStack,
    Settings,
    Menu,
    X,
    LogOut,
    User,
    Cpu,
    WifiOff,
  } from "lucide-svelte";
  import Button from "$components/common/Button.svelte";
  import AboutModal from "$components/common/AboutModal.svelte";
  import SettingsModal from "$components/common/SettingsModal.svelte";
  import { authStore } from "$lib/stores/auth.svelte";

  let mobileMenuOpen = $state(false);
  let aboutModalOpen = $state(false);
  let settingsModalOpen = $state(false);
  let userMenuOpen = $state(false);

  // System status
  let systemStatus = $state<"online" | "degraded" | "offline">("offline");
  let workerCount = $state(0);
  let gpuAvailable = $state(false);
  let statusTooltip = $state("Checking system status...");
  let statusInterval: ReturnType<typeof setInterval> | null = null;

  async function checkSystemStatus() {
    try {
      // Health endpoints live at the server root, not under /api/v1.
      // Use plain fetch so we don't depend on the API client's baseURL.
      const [health, workers] = await Promise.all([
        fetch("/health").then((r) => (r.ok ? r.json() : null)).catch(() => null),
        fetch("/health/workers").then((r) => (r.ok ? r.json() : null)).catch(() => null),
      ]);

      if (!health) {
        systemStatus = "offline";
        statusTooltip = "Cannot reach API server";
        return;
      }

      const isHealthy = health.status === "healthy";
      const isDegraded = health.status === "degraded";

      if (workers) {
        workerCount = Number(workers.total_workers ?? 0);
        gpuAvailable = Boolean(workers.gpu_available);
      }

      if (isHealthy && workerCount > 0) {
        systemStatus = "online";
        statusTooltip = `${workerCount} worker${workerCount !== 1 ? "s" : ""} online${gpuAvailable ? " (GPU)" : " (CPU)"}`;
      } else if (isHealthy || isDegraded) {
        systemStatus = "degraded";
        statusTooltip = workerCount === 0
          ? "No workers connected - tasks will queue"
          : `${workerCount} worker${workerCount !== 1 ? "s" : ""}, some services degraded`;
      } else {
        systemStatus = "offline";
        statusTooltip = "System unhealthy";
      }
    } catch {
      systemStatus = "offline";
      statusTooltip = "Cannot reach API server";
    }
  }

  onMount(() => {
    // Delay health check so it doesn't compete with page data loading
    setTimeout(checkSystemStatus, 1500);
    statusInterval = setInterval(checkSystemStatus, 30000);
  });

  onDestroy(() => {
    if (statusInterval) clearInterval(statusInterval);
  });

  async function handleLogout() {
    await authStore.logout();
    userMenuOpen = false;
    goto("/login");
  }

  function toggleUserMenu() {
    userMenuOpen = !userMenuOpen;
  }

  function closeUserMenu() {
    userMenuOpen = false;
  }

  const navItems = [
    { href: "/", label: "Home", icon: AudioLines },
    { href: "/library", label: "Library", icon: FileStack },
  ];

  const currentPath = $derived($page.url.pathname);

  function isActive(href: string): boolean {
    if (href === "/") return currentPath === "/";
    return currentPath.startsWith(href);
  }

  function toggleMobileMenu() {
    mobileMenuOpen = !mobileMenuOpen;
  }
</script>

<header
  class="sticky top-0 z-40 w-full border-b border-gray-800 bg-gray-900/95 backdrop-blur supports-[backdrop-filter]:bg-gray-900/80"
>
  <div class="container mx-auto px-4">
    <div class="flex h-16 items-center justify-between">
      <!-- Logo - opens About modal -->
      <button
        type="button"
        class="flex items-center gap-2 text-white hover:text-primary-400 transition-colors"
        onclick={() => (aboutModalOpen = true)}
      >
        <AudioLines class="w-8 h-8 text-primary-500" />
        <span class="text-xl font-bold">OpenAudio</span>
      </button>

      <!-- Desktop Navigation -->
      <nav class="hidden md:flex items-center gap-1">
        {#each navItems as item}
          {@const Icon = item.icon}
          <a
            href={item.href}
            class="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors
						       {isActive(item.href)
              ? 'bg-gray-800 text-white'
              : 'text-gray-400 hover:bg-gray-800/50 hover:text-white'}"
          >
            <Icon class="w-4 h-4" />
            {item.label}
          </a>
        {/each}
      </nav>

      <!-- Desktop Actions -->
      <div class="hidden md:flex items-center gap-3">
        <!-- System Status Indicator -->
        <div
          class="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium
                 {systemStatus === 'online' ? 'bg-green-500/10 text-green-400' :
                  systemStatus === 'degraded' ? 'bg-yellow-500/10 text-yellow-400' :
                  'bg-red-500/10 text-red-400'}"
          title={statusTooltip}
        >
          <div class="relative flex h-2 w-2">
            {#if systemStatus === "online"}
              <span class="animate-ping absolute inline-flex h-full w-full rounded-full bg-green-400 opacity-75"></span>
            {/if}
            <span class="relative inline-flex rounded-full h-2 w-2
                         {systemStatus === 'online' ? 'bg-green-400' :
                          systemStatus === 'degraded' ? 'bg-yellow-400' :
                          'bg-red-400'}"></span>
          </div>
          {#if systemStatus === "online"}
            {#if gpuAvailable}
              <Cpu class="w-3 h-3" />
            {/if}
            <span>{workerCount}W</span>
          {:else if systemStatus === "degraded"}
            <span>Degraded</span>
          {:else}
            <WifiOff class="w-3 h-3" />
          {/if}
        </div>

        <button
          type="button"
          class="p-2 text-gray-400 hover:text-white hover:bg-gray-800 rounded-lg transition-colors"
          aria-label="Settings"
          onclick={() => (settingsModalOpen = true)}
        >
          <Settings class="w-5 h-5" />
        </button>

        {#if authStore.isAuthenticated && !authStore.authDisabled}
          <!-- User Menu -->
          <div class="relative">
            <button
              type="button"
              class="flex items-center gap-2 px-3 py-1.5 text-sm text-gray-300 hover:text-white
                     hover:bg-gray-800 rounded-lg transition-colors"
              onclick={toggleUserMenu}
              aria-label="User menu"
              aria-expanded={userMenuOpen}
            >
              <User class="w-4 h-4" />
              <span class="max-w-[150px] truncate">{authStore.user?.email ?? ""}</span>
            </button>

            {#if userMenuOpen}
              <!-- Backdrop -->
              <!-- svelte-ignore a11y_no_static_element_interactions -->
              <div
                class="fixed inset-0 z-40"
                onclick={closeUserMenu}
                onkeydown={(e) => { if (e.key === "Escape") closeUserMenu(); }}
              ></div>

              <!-- Dropdown -->
              <div
                class="absolute right-0 mt-2 w-56 bg-gray-800 border border-gray-700 rounded-lg shadow-xl z-50 py-1"
              >
                <div class="px-4 py-3 border-b border-gray-700">
                  <p class="text-sm text-white font-medium truncate">
                    {authStore.user?.full_name || authStore.user?.email}
                  </p>
                  {#if authStore.user?.full_name}
                    <p class="text-xs text-gray-400 truncate mt-0.5">
                      {authStore.user.email}
                    </p>
                  {/if}
                  <p class="text-xs text-gray-500 mt-1 capitalize">
                    {authStore.user?.role ?? "user"}
                  </p>
                </div>

                <button
                  type="button"
                  class="flex items-center gap-3 w-full px-4 py-2.5 text-sm text-gray-300
                         hover:bg-gray-700 hover:text-white transition-colors"
                  onclick={handleLogout}
                >
                  <LogOut class="w-4 h-4" />
                  Sign out
                </button>
              </div>
            {/if}
          </div>
        {/if}
      </div>

      <!-- Mobile Menu Button -->
      <button
        type="button"
        class="md:hidden p-2 text-gray-400 hover:text-white hover:bg-gray-800 rounded-lg transition-colors"
        onclick={toggleMobileMenu}
        aria-label="Toggle menu"
        aria-expanded={mobileMenuOpen}
      >
        {#if mobileMenuOpen}
          <X class="w-6 h-6" />
        {:else}
          <Menu class="w-6 h-6" />
        {/if}
      </button>
    </div>
  </div>

  <!-- Mobile Navigation -->
  {#if mobileMenuOpen}
    <div class="md:hidden border-t border-gray-800 bg-gray-900">
      <nav class="container mx-auto px-4 py-4 space-y-1">
        {#each navItems as item}
          {@const Icon = item.icon}
          <a
            href={item.href}
            class="flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium transition-colors
						       {isActive(item.href)
              ? 'bg-gray-800 text-white'
              : 'text-gray-400 hover:bg-gray-800/50 hover:text-white'}"
            onclick={() => (mobileMenuOpen = false)}
          >
            <Icon class="w-5 h-5" />
            {item.label}
          </a>
        {/each}

        <div class="pt-4 border-t border-gray-800">
          <button
            type="button"
            class="flex items-center gap-3 w-full px-4 py-3 rounded-lg text-sm font-medium text-gray-400 hover:bg-gray-800/50 hover:text-white transition-colors"
            onclick={() => {
              settingsModalOpen = true;
              mobileMenuOpen = false;
            }}
          >
            <Settings class="w-5 h-5" />
            Settings
          </button>

          {#if authStore.isAuthenticated && !authStore.authDisabled}
            <div class="mt-2 px-4 py-2">
              <p class="text-xs text-gray-500 truncate">
                {authStore.user?.email ?? ""}
              </p>
            </div>
            <button
              type="button"
              class="flex items-center gap-3 w-full px-4 py-3 rounded-lg text-sm font-medium text-gray-400 hover:bg-gray-800/50 hover:text-white transition-colors"
              onclick={() => {
                mobileMenuOpen = false;
                handleLogout();
              }}
            >
              <LogOut class="w-5 h-5" />
              Sign out
            </button>
          {/if}
        </div>
      </nav>
    </div>
  {/if}
</header>

<AboutModal bind:open={aboutModalOpen} />
<SettingsModal bind:open={settingsModalOpen} />
