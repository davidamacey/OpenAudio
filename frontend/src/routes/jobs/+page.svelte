<script lang="ts">
  import JobList from '#lib/components/jobs/JobList.svelte';
  import EmptyState from '#lib/components/ui/EmptyState.svelte';
  import PageHeader from '#lib/components/ui/PageHeader.svelte';
  import PageShell from '#lib/components/ui/PageShell.svelte';
</script>

<PageShell title="Jobs">
  <PageHeader title="Jobs" description="What is running, what finished and what failed." />
  <JobList>
    {#snippet empty()}
      <EmptyState
        icon="list-checks"
        title="No jobs yet"
        description="Uploads, cleaning, extraction, analysis and exports show up here."
      >
        {#snippet action()}
          <a href="/library" class="btn btn-primary">Go to the library</a>
        {/snippet}
      </EmptyState>
    {/snippet}
  </JobList>
</PageShell>
