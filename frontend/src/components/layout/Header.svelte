<script lang="ts">
  import { page } from "$app/stores";
  import { AudioLines, FolderOpen, Settings, Menu, X } from "lucide-svelte";
  import Button from "$components/common/Button.svelte";

  let mobileMenuOpen = $state(false);

  const navItems = [
    { href: "/", label: "Home", icon: AudioLines },
    { href: "/collections", label: "Collections", icon: FolderOpen },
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
      <!-- Logo -->
      <a
        href="/"
        class="flex items-center gap-2 text-white hover:text-primary-400 transition-colors"
      >
        <AudioLines class="w-8 h-8 text-primary-500" />
        <span class="text-xl font-bold">OpenAudio</span>
      </a>

      <!-- Desktop Navigation -->
      <nav class="hidden md:flex items-center gap-1">
        {#each navItems as item}
          <a
            href={item.href}
            class="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors
						       {isActive(item.href)
              ? 'bg-gray-800 text-white'
              : 'text-gray-400 hover:bg-gray-800/50 hover:text-white'}"
          >
            <svelte:component this={item.icon} class="w-4 h-4" />
            {item.label}
          </a>
        {/each}
      </nav>

      <!-- Desktop Actions -->
      <div class="hidden md:flex items-center gap-3">
        <button
          type="button"
          class="p-2 text-gray-400 hover:text-white hover:bg-gray-800 rounded-lg transition-colors"
          aria-label="Settings"
        >
          <Settings class="w-5 h-5" />
        </button>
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
          <a
            href={item.href}
            class="flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium transition-colors
						       {isActive(item.href)
              ? 'bg-gray-800 text-white'
              : 'text-gray-400 hover:bg-gray-800/50 hover:text-white'}"
            onclick={() => (mobileMenuOpen = false)}
          >
            <svelte:component this={item.icon} class="w-5 h-5" />
            {item.label}
          </a>
        {/each}

        <div class="pt-4 border-t border-gray-800">
          <a
            href="/settings"
            class="flex items-center gap-3 px-4 py-3 rounded-lg text-sm font-medium text-gray-400 hover:bg-gray-800/50 hover:text-white transition-colors"
            onclick={() => (mobileMenuOpen = false)}
          >
            <Settings class="w-5 h-5" />
            Settings
          </a>
        </div>
      </nav>
    </div>
  {/if}
</header>
