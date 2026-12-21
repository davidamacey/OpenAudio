<script lang="ts">
  import { page } from '$app/state';
  import CollectionView from '#lib/components/collections/CollectionView.svelte';
</script>

{#key page.params.id}
  <CollectionView id={page.params.id!} />
{/key}
