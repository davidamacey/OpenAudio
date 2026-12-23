<!-- Where the picked stretch occurs elsewhere, and which recordings share audio with this one. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import type { RecordingMatch } from '#lib/api/models.js';
  import { analyze } from '#lib/api/recordings.js';
  import { findClip, listMatches } from '#lib/api/search.js';
  import { formatTime } from '#lib/format.js';
  import { isFinished } from '#lib/jobs.js';
  import { MATCH_KIND } from '#lib/matches.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import { limitsStore } from '#lib/stores/limits.svelte.js';
  import { excerptPlayer } from '#lib/stores/excerpt.svelte.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import ClipResults from '../search/ClipResults.svelte';
  import RangeChip from '../search/RangeChip.svelte';
  import ErrorState from '../ui/ErrorState.svelte';
  import Icon from '../ui/Icon.svelte';
  import Skeleton from '../ui/Skeleton.svelte';
  import OperationJob from './OperationJob.svelte';

  let { workbench }: { workbench: Workbench } = $props();

  const player = $derived(workbench.player);
  const region = $derived(player.region);
  const maxClipS = limitsStore.current.max_clip_s;
  const tooLong = $derived(!!region && region.end - region.start > maxClipS);

  const search = $derived(workbench.latestJob('find_clip'));
  const searching = $derived(!!search && !isFinished(search.status));
  const check = $derived(workbench.latestJob('fingerprint', 'analyze'));
  const checking = $derived(!!check && !isFinished(check.status));

  let matches = $state.raw<RecordingMatch[] | null>(null);
  /** Matches past the server's limit, which the list does not hold. */
  let omitted = $state(0);
  let problem = $state('');

  async function load() {
    problem = '';
    try {
      ({ items: matches, omitted } = await listMatches(workbench.id));
    } catch (err) {
      problem = errorText(err);
    }
  }

  onMount(() => {
    void load();
    const stop = jobStore.onFinished((done) => {
      if (done.kind === 'fingerprint' || done.kind === 'analyze') void load();
    });
    return () => {
      stop();
      excerptPlayer.stop();
    };
  });

  function find() {
    if (!region || tooLong || searching) return;
    const range = region;
    void workbench.start(() => findClip(workbench.id, range));
  }
</script>

<div class="space-y-5">
  <section class="space-y-2" aria-label="Find the selection">
    <h3 class="text-title font-semibold">Find this selection</h3>
    <p class="text-meta text-fg-3">
      Looks for the same audio in your other recordings, up to {maxClipS} seconds of it.
    </p>
    <button
      type="button"
      class="btn btn-primary w-full"
      aria-disabled={!region || tooLong || searching}
      onclick={find}
    >
      <Icon name="fingerprint-pattern" />
      {searching ? 'Searching' : 'Find this selection'}
    </button>
    {#if !region}
      <p class="text-meta text-fg-3">Pick a range on the waveform first.</p>
    {:else if tooLong}
      <p class="text-meta text-warn-text">
        The range is too long. Pick {maxClipS} seconds or less.
      </p>
    {/if}
    {#if search}
      <ClipResults job={search} onretried={(job) => workbench.addJob(job)} />
    {/if}
  </section>

  <section class="space-y-2" aria-label="Duplicates and shared stretches">
    <h3 class="text-title font-semibold">Duplicates and shared audio</h3>
    {#if check && (checking || check.status === 'failed')}
      <OperationJob job={check} {workbench} next="" />
    {/if}
    {#if problem}
      <ErrorState message={problem} onretry={load} />
    {:else if !matches}
      <Skeleton count={2} height="h-20" />
    {:else if !matches.length}
      <p class="text-meta text-fg-3">No other recording shares audio with this one.</p>
    {:else}
      <ul class="space-y-2">
        {#each matches as match (`${match.other.id}-${match.start_s}`)}
          {const kind = $derived(MATCH_KIND[match.kind])}
          <li class="surface space-y-2 p-2" data-testid="match">
            <div class="flex items-center gap-2">
              <span class="chip {kind.chip}">{kind.label}</span>
              <a
                class="min-w-0 flex-1 truncate text-body font-semibold hover:text-accent"
                href="/r/{match.other.id}?t={match.other_start_s}&tab=find"
                title={match.other.name}
              >
                {match.other.name}
              </a>
            </div>
            <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
              <span class="inline-flex items-center gap-1">
                <span class="text-meta text-fg-3">Here</span>
                <button
                  type="button"
                  class="btn-sm tabular-nums"
                  onclick={() => player.playRange({ start: match.start_s, end: match.end_s })}
                >
                  <Icon name="play" size={14} />
                  {formatTime(match.start_s)} to {formatTime(match.end_s)}
                </button>
              </span>
              <span class="inline-flex items-center gap-1">
                <span class="text-meta text-fg-3">There</span>
                <RangeChip
                  recordingId={match.other.id}
                  name={match.other.name}
                  start={match.other_start_s}
                  end={match.other_end_s}
                />
              </span>
            </div>
          </li>
        {/each}
      </ul>
      {#if omitted}
        <p class="text-meta text-fg-3" data-testid="matches-omitted">
          {omitted} more {omitted === 1 ? 'match is' : 'matches are'} not shown.
        </p>
      {/if}
    {/if}
    <button
      type="button"
      class="btn w-full"
      aria-disabled={checking}
      onclick={() => !checking && workbench.start(() => analyze(workbench.id, ['fingerprint']))}
    >
      <Icon name="refresh-cw" />
      {checking ? 'Checking' : 'Check for duplicates'}
    </button>
  </section>
</div>
