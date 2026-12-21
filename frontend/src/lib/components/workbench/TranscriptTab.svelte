<!--
  The transcript, following playback. Click a word to hear from there; Shift-click a second
  one to pick the words between them.
-->
<script lang="ts">
  import type { Annotation } from '#lib/api/models.js';
  import { analyze } from '#lib/api/recordings.js';
  import { onMount } from 'svelte';
  import { formatTimestamp } from '#lib/format.js';
  import { languageName } from '#lib/hints.js';
  import { isFinished } from '#lib/jobs.js';
  import { paletteColor, speakerName } from '#lib/speakers.js';
  import type { Workbench } from '#lib/workbench/state.svelte.js';
  import { timedWords, transcriptSegments, wordAt, wordRange } from '#lib/workbench/transcript.js';
  import Icon from '../ui/Icon.svelte';
  import OperationJob from './OperationJob.svelte';

  let { workbench, onexport }: { workbench: Workbench; onexport: () => void } = $props();

  const editor = $derived(workbench.editor);
  const player = $derived(workbench.player);
  const segments = $derived(transcriptSegments(editor.items));
  const current = $derived(
    segments.find((s) => player.time >= s.start_s && player.time < s.end_s)?.id
  );
  const job = $derived(workbench.latestJob('transcription', 'analyze'));
  const running = $derived(!!job && !isFinished(job.status));

  // Splits and merges made elsewhere move words between segments.
  onMount(() => {
    void workbench.refreshWords();
  });

  const wordsOf = (s: Annotation) => workbench.words.get(s.id) ?? [];

  let editing = $state('');
  let naming = $state('');
  let picked = $state<{ segment: string; from: number; to: number } | null>(null);

  const speakerOf = (s: Annotation) => workbench.speakers.find((p) => p.id === s.speaker_id);
  const colorOf = (s: Annotation) => {
    const at = workbench.speakers.findIndex((p) => p.id === s.speaker_id);
    return at < 0 ? 'var(--color-fg-3)' : paletteColor(at);
  };

  function pickWord(e: MouseEvent, segment: Annotation, index: number) {
    const words = wordsOf(segment);
    if (e.shiftKey && picked?.segment === segment.id) {
      picked = { ...picked, to: index };
      player.region = wordRange(words, picked.from, index);
      return;
    }
    picked = { segment: segment.id, from: index, to: index };
    player.playRange({ start: words[index].start_s, end: segment.end_s });
  }

  const isPicked = (segment: Annotation, i: number) =>
    !!player.region &&
    picked?.segment === segment.id &&
    i >= Math.min(picked.from, picked.to) &&
    i <= Math.max(picked.from, picked.to);

  // Keep the spoken line in view during playback, without moving the page while reading.
  function follow(id: string) {
    return (node: HTMLElement) => {
      if (id === current && player.playing) node.scrollIntoView({ block: 'nearest' });
    };
  }

  async function rename(speakerId: string, value: string) {
    naming = '';
    await workbench.updateSpeaker(speakerId, { display_name: value.trim() || null });
  }

  function saveText(segment: Annotation, value: string) {
    editing = '';
    if (value.trim() && value !== segment.label) {
      void editor.update(segment.id, { label: value.trim() });
    }
  }
</script>

<div class="space-y-3">
  {#if job && (running || job.status === 'failed')}
    <OperationJob {job} {workbench} next="" />
  {/if}
  {#if !segments.length}
    <div class="rounded-card border border-dashed border-line-strong p-4 text-center">
      <p class="text-title font-semibold">No transcript yet</p>
      <p class="mt-1 text-body text-fg-2">Transcribe to read along and click words to hear them.</p>
      <button
        type="button"
        class="btn btn-primary mt-3"
        aria-disabled={running}
        onclick={() =>
          !running &&
          workbench.start(() => analyze(workbench.id, ['diarization', 'transcription']))}
      >
        {running ? 'Transcribing' : 'Transcribe'}
      </button>
    </div>
  {:else}
    <div class="flex items-center justify-between gap-2">
      <p class="text-meta text-fg-3">
        Click a word to hear it. Shift-click to pick a run of words.
      </p>
      <button type="button" class="btn-sm" onclick={onexport}>
        <Icon name="download" size={14} /> Export
      </button>
    </div>
    <ol class="space-y-3">
      {#each segments as segment (segment.id)}
        {const words = $derived(timedWords(segment, wordsOf(segment)))}
        {const speaker = $derived(speakerOf(segment))}
        <li
          class="rounded-control border-l-2 py-1 pl-2 {segment.id === current
            ? 'bg-surface-2'
            : ''}"
          style="border-color: {colorOf(segment)}"
          data-testid="segment"
          {@attach follow(segment.id)}
        >
          <div class="flex flex-wrap items-center gap-2">
            {#if speaker && naming === segment.id}
              <input
                class="input w-40"
                aria-label="Speaker name"
                value={speaker.display_name ?? ''}
                placeholder={speakerName(speaker)}
                onchange={(e) => rename(speaker.id, e.currentTarget.value)}
                onkeydown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
                onblur={() => (naming = '')}
                {@attach (node: HTMLInputElement) => node.focus()}
              />
            {:else if speaker}
              <button
                type="button"
                class="chip"
                aria-label="Rename {speakerName(speaker)}"
                onclick={() => (naming = segment.id)}
              >
                {speakerName(speaker)}
                <Icon name="pencil" size={12} />
              </button>
            {/if}
            <span class="text-caption text-fg-3 tabular-nums">
              {formatTimestamp(segment.start_s)}
            </span>
            {#if typeof segment.attrs.language === 'string'}
              <span class="chip" data-testid="language">
                <Icon name="languages" size={12} />
                {languageName(segment.attrs.language)}
              </span>
            {/if}
            <span class="grow"></span>
            <button
              type="button"
              class="btn-sm btn-ghost btn-icon"
              aria-label="Correct the text at {formatTimestamp(segment.start_s)}"
              onclick={() => (editing = editing === segment.id ? '' : segment.id)}
            >
              <Icon name="pencil" size={14} />
            </button>
          </div>
          {#if editing === segment.id}
            <textarea
              class="input mt-1"
              rows="3"
              maxlength="500"
              aria-label="Transcript text"
              value={segment.label ?? ''}
              onkeydown={(e) => e.key === 'Escape' && (editing = '')}
              onchange={(e) => saveText(segment, e.currentTarget.value)}
              {@attach (node: HTMLTextAreaElement) => node.focus()}></textarea>
          {:else if words.length}
            <p class="text-body">
              {#each words as word, i (word.idx)}
                <button
                  type="button"
                  class="mr-0.5 rounded-chip px-0.5 hover:bg-surface-3 {isPicked(segment, i)
                    ? 'bg-accent-soft text-accent-text'
                    : ''} {segment.id === current && wordAt(words, player.time) === i
                    ? 'bg-accent-fill text-fg-1'
                    : ''}"
                  onclick={(e) => pickWord(e, segment, i)}
                >
                  {word.word.trim()}
                </button>
              {/each}
            </p>
          {:else}
            <button
              type="button"
              class="text-left text-body hover:text-accent-text"
              onclick={() => player.playRange({ start: segment.start_s, end: segment.end_s })}
            >
              {segment.label}
            </button>
          {/if}
        </li>
      {/each}
    </ol>
  {/if}
</div>
