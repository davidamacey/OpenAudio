<script lang="ts">
  import JobList from '#lib/components/jobs/JobList.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import PageHeader from '#lib/components/ui/PageHeader.svelte';
  import PageShell from '#lib/components/ui/PageShell.svelte';
</script>

<PageShell title="Exports">
  <PageHeader title="Exports" description="Files you asked for, ready to download." />
  <JobList only="export">
    {#snippet empty()}
      <EmptyState
        icon="download"
        title="No exports yet"
        description="Select recordings in the library, or open one, and choose Export."
      >
        {#snippet action()}
          <a href="/library" class="btn btn-primary">Go to the library</a>
        {/snippet}
      </EmptyState>
    {/snippet}
  </JobList>
</PageShell>
