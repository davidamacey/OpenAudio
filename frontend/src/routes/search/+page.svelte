<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import ClipSearch from '#lib/components/search/ClipSearch.svelte';
  import DescribeSearch from '#lib/components/search/DescribeSearch.svelte';
  import PageHeader from '#lib/components/ui/PageHeader.svelte';
  import PageShell from '#lib/components/ui/PageShell.svelte';
  import Segmented from '#lib/components/ui/Segmented.svelte';
  import { excerptPlayer } from '#lib/stores/excerpt.svelte.js';

  const mode = $derived(page.url.searchParams.get('mode') === 'clip' ? 'clip' : 'describe');

  onMount(() => () => excerptPlayer.stop());
</script>

<PageShell title="Search">
  <PageHeader title="Search" description="Find recordings by how they sound, or by a clip of them.">
    {#snippet actions()}
      <Segmented
        label="Search by"
        options={[
          { value: 'describe', label: 'Describe' },
          { value: 'clip', label: 'Clip' },
        ]}
        value={mode}
        onchange={(v) =>
          void goto(v === 'clip' ? '/search?mode=clip' : '/search', { reset: false })}
      />
    {/snippet}
  </PageHeader>

  {#if mode === 'clip'}
    <ClipSearch />
  {:else}
    <DescribeSearch />
  {/if}
</PageShell>
