<script lang="ts">
  import { page } from '$app/state';
  import WorkbenchView from '#lib/components/workbench/WorkbenchView.svelte';
</script>

{#key page.params.id}
  <WorkbenchView id={page.params.id!} />
{/key}
