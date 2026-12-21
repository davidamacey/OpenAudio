<!-- One person: rename once, mark as checked, and hear every recording they are in. -->
<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import type { Appearance, Identity } from '#lib/api/models.js';
  import { appearances, updateIdentity } from '#lib/api/speakers.js';
  import { formatTime } from '#lib/format.js';
  import { speakerName } from '#lib/speakers.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import Modal from '../Modal.svelte';
  import ErrorState from '../ui/ErrorState.svelte';
  import Skeleton from '../ui/Skeleton.svelte';

  let {
    identity,
    onchange,
    ondelete,
    onclose,
  }: {
    identity: Identity;
    onchange: (identity: Identity) => void;
    ondelete: () => void;
    onclose: () => void;
  } = $props();

  let name = $state(untrack(() => identity.name));
  let notes = $state(untrack(() => identity.notes ?? ''));
  let seen = $state<Appearance[] | null>(null);
  let problem = $state('');

  async function load() {
    problem = '';
    try {
      seen = await appearances(identity.id);
    } catch (err) {
      problem = errorText(err);
    }
  }

  onMount(() => {
    void load();
  });

  async function save(body: { name?: string; notes?: string | null; verified?: boolean }) {
    try {
      onchange(await updateIdentity(identity.id, body));
      toast.success('Saved');
    } catch (err) {
      toast.error(errorText(err));
    }
  }
</script>

<Modal title={identity.name} side {onclose}>
  <div class="space-y-4">
    <label class="label">
      Name
      <input
        class="input mt-1"
        bind:value={name}
        maxlength="200"
        onchange={() => name.trim() && save({ name: name.trim() })}
      />
    </label>
    <label class="label">
      Notes
      <textarea
        class="input mt-1"
        rows="3"
        bind:value={notes}
        maxlength="2000"
        onchange={() => save({ notes: notes.trim() || null })}></textarea>
    </label>
    <label class="flex items-center gap-2 text-body">
      <input
        type="checkbox"
        checked={identity.verified}
        onchange={(e) => save({ verified: e.currentTarget.checked })}
      />
      I have checked that this is one person
    </label>
    <section>
      <h3 class="mb-2 text-title font-semibold">Heard in</h3>
      {#if problem}
        <ErrorState message={problem} onretry={load} />
      {:else if !seen}
        <Skeleton count={1} height="h-12" />
      {:else}
        <ul class="space-y-1">
          {#each seen as a (a.speaker.id)}
            <li class="flex items-center gap-2 text-body">
              <a
                class="min-w-0 flex-1 truncate text-accent-text"
                href="/r/{a.recording.id}?tab=speakers"
              >
                {a.recording.name}
              </a>
              <span class="text-meta text-fg-3">
                {speakerName(a.speaker)}, {formatTime(a.speaker.speech_s)}
              </span>
            </li>
          {:else}
            <li class="text-body text-fg-3">
              Not linked to any recording yet. Link a speaker from a recording's Speakers tab.
            </li>
          {/each}
        </ul>
      {/if}
    </section>
    <button type="button" class="btn-sm btn-ghost text-danger-text" onclick={ondelete}>
      Delete person
    </button>
  </div>
</Modal>
