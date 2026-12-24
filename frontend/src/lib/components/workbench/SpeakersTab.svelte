<!-- Who is in this recording: name once, link to a person, merge, export their voice. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import type { Identity, Matches, Speaker } from '#lib/api/models.js';
  import { allPages } from '#lib/api/paging.js';
  import {
    createIdentity,
    deleteSpeaker,
    listIdentities,
    mergeSpeakers,
    speakerMatches,
  } from '#lib/api/speakers.js';
  import { formatTime, plural } from '#lib/format.js';
  import { paletteColor, speakerName } from '#lib/speakers.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import ConfirmDialog from '../ConfirmDialog.svelte';
  import Icon from '../ui/Icon.svelte';

  let {
    workbench,
    onanalyze,
    onclips,
  }: { workbench: Workbench; onanalyze: () => void; onclips: () => void } = $props();

  let identities = $state<Identity[]>([]);
  let matches = $state<Record<string, Matches>>({});
  let merging = $state<{ source: Speaker; target: Speaker } | null>(null);
  async function readIdentities() {
    try {
      identities = await allPages(listIdentities);
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  onMount(() => void readIdentities());

  async function newPerson(speaker: Speaker) {
    try {
      const identity = await createIdentity(speakerName(speaker));
      await workbench.updateSpeaker(speaker.id, { identity_id: identity.id });
      await readIdentities();
      toast.success(`${identity.name} added to Speakers`);
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  async function findMatches(speaker: Speaker) {
    try {
      matches[speaker.id] = await speakerMatches(speaker.id);
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  async function merge() {
    const pair = merging;
    merging = null;
    if (!pair) return;
    try {
      await mergeSpeakers([pair.source.id], pair.target.id);
      await Promise.all([workbench.refreshSpeakers(), workbench.editor.load()]);
      toast.success('Speakers merged');
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  async function remove(speaker: Speaker) {
    try {
      await deleteSpeaker(speaker.id);
      await workbench.refreshSpeakers();
      toast.success(`${speakerName(speaker)} removed`);
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  function hear(speaker: Speaker) {
    const turn = workbench.editor.items.find(
      (a) => a.layer === 'speaker' && a.speaker_id === speaker.id
    );
    if (turn) workbench.player.playRange({ start: turn.start_s, end: turn.end_s });
    else toast.info('This speaker has no turn to play.');
  }

  function mergeInto(select: HTMLSelectElement, source: Speaker) {
    const target = workbench.speakers.find((s) => s.id === select.value);
    if (target) merging = { source, target };
    select.value = '';
  }
</script>

<div class="space-y-3">
  {#if !workbench.speakers.length}
    <div class="rounded-card border border-dashed border-line-strong p-4 text-center">
      <p class="text-title font-semibold">No speakers yet</p>
      <p class="mt-1 text-body text-fg-2">Analyze the recording to find who speaks when.</p>
      <button type="button" class="btn mt-3" onclick={onanalyze}>Run full analysis</button>
    </div>
  {:else}
    <button type="button" class="btn w-full" onclick={onclips}>
      <Icon name="download" /> Export voice clips
    </button>
    <ul class="space-y-2">
      {#each workbench.speakers as speaker, i (speaker.id)}
        <li class="surface space-y-2 p-2" data-testid="speaker">
          <div class="flex items-center gap-2">
            <span
              class="size-3 shrink-0 rounded-full"
              style="background-color: {paletteColor(i)}"
              aria-hidden="true"
            ></span>
            <input
              class="input min-w-0 flex-1"
              aria-label="Name of {speakerName(speaker)}"
              placeholder={speakerName(speaker)}
              value={speaker.display_name ?? ''}
              maxlength="200"
              onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
              onchange={(e) =>
                workbench.updateSpeaker(speaker.id, {
                  display_name: e.currentTarget.value.trim() || null,
                })}
            />
            <button
              type="button"
              class="btn-sm btn-icon"
              aria-label="Hear {speakerName(speaker)}"
              onclick={() => hear(speaker)}
            >
              <Icon name="play" size={14} />
            </button>
          </div>
          {#if speaker.segment_count}
            <p class="text-meta text-fg-3">
              {formatTime(speaker.speech_s)} of speech in {plural(speaker.segment_count, 'turn')}
            </p>
          {:else}
            <p class="text-body text-fg-2" data-testid="not-heard">
              Has no turns: the latest analysis did not find this speaker. The name and the link are
              kept. Merge into the speaker who talks now, or remove.
            </p>
          {/if}
          <label class="label mb-0">
            Person across recordings
            <select
              class="select mt-1"
              value={speaker.identity?.id ?? ''}
              onchange={(e) =>
                workbench.updateSpeaker(speaker.id, {
                  identity_id: e.currentTarget.value || null,
                })}
            >
              <option value="">Not linked</option>
              {#each identities as identity (identity.id)}
                <option value={identity.id}>{identity.name}</option>
              {/each}
            </select>
          </label>
          <div class="flex flex-wrap gap-2">
            {#if !speaker.identity}
              <button type="button" class="btn-sm" onclick={() => newPerson(speaker)}>
                <Icon name="user-plus" size={14} /> New person
              </button>
            {/if}
            <button type="button" class="btn-sm" onclick={() => findMatches(speaker)}>
              <Icon name="search" size={14} /> Find matches
            </button>
            {#if !speaker.segment_count}
              <button
                type="button"
                class="btn-sm"
                aria-label="Remove {speakerName(speaker)}"
                onclick={() => remove(speaker)}
              >
                <Icon name="trash-2" size={14} /> Remove
              </button>
            {/if}
            {#if workbench.speakers.length > 1}
              <select
                class="select w-36"
                aria-label="Merge {speakerName(speaker)} into"
                onchange={(e) => mergeInto(e.currentTarget, speaker)}
              >
                <option value="">Merge into</option>
                {#each workbench.speakers.filter((s) => s.id !== speaker.id) as s (s.id)}
                  <option value={s.id}>{speakerName(s)}</option>
                {/each}
              </select>
            {/if}
          </div>
          {#if matches[speaker.id]}
            {const found = $derived(matches[speaker.id])}
            <ul class="space-y-1" aria-label="Matches for {speakerName(speaker)}">
              {#each found.identities as match (match.identity.id)}
                <li class="flex items-center gap-2 text-body">
                  <span class="min-w-0 flex-1 truncate">{match.identity.name}</span>
                  <span class="chip {match.similarity >= 0.5 ? 'chip-success' : 'chip-warn'}">
                    {match.similarity.toFixed(2)}
                  </span>
                  <button
                    aria-label="Link {match.identity.name}"
                    type="button"
                    class="btn-sm"
                    onclick={() =>
                      workbench.updateSpeaker(speaker.id, { identity_id: match.identity.id })}
                  >
                    Link
                  </button>
                </li>
              {/each}
              {#each found.speakers as match (match.speaker.id)}
                <li class="flex items-center gap-2 text-body">
                  <a
                    class="min-w-0 flex-1 truncate text-accent-text"
                    href="/r/{match.recording.id}"
                  >
                    {speakerName(match.speaker)} in {match.recording.name}
                  </a>
                  <span class="chip {match.similarity >= 0.5 ? 'chip-success' : 'chip-warn'}">
                    {match.similarity.toFixed(2)}
                  </span>
                </li>
              {/each}
              {#if !found.identities.length && !found.speakers.length}
                <li class="text-meta text-fg-3">No similar voice found.</li>
              {/if}
            </ul>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</div>

{#if merging}
  <ConfirmDialog
    title="Merge {speakerName(merging.source)} into {speakerName(merging.target)}?"
    message="All their turns and words move to {speakerName(merging.target)}, who keeps the name and
      the link, or gets these ones if there are none. This cannot be undone."
    confirmLabel="Merge"
    onconfirm={merge}
    oncancel={() => (merging = null)}
  />
{/if}
