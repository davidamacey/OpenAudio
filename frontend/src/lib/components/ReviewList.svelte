<!--
  Labels from anywhere in the library. Space plays, F fixes the text, Delete removes, up and
  down move. In the review queue A also accepts, and a settled label leaves the list; search
  results stay, since they still match.
-->
<script lang="ts">
  import {
    bulkAccept,
    createAnnotation,
    deleteAnnotation,
    patchAnnotation,
  } from '#lib/api/annotations.js';
  import { errorText } from '#lib/api/client.js';
  import type { ReviewItem } from '#lib/api/models.js';
  import { audioUrl } from '#lib/api/recordings.js';
  import { LAYER_LABEL } from '#lib/exports.js';
  import { formatTimestamp, plural } from '#lib/format.js';
  import { typingTarget } from '#lib/keys.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import { fieldsOf } from '#lib/workbench/history.js';
  import { ignoresShortcut } from '#lib/workbench/shortcuts.js';
  import Icon from './ui/Icon.svelte';
  import Kbd from './ui/Kbd.svelte';

  let {
    items = $bindable(),
    review,
    onempty,
  }: { items: ReviewItem[]; review: boolean; onempty: () => void } = $props();

  let index = $state(0);
  let fixing = $state(false);
  let playing = $state('');
  let audio = $state<HTMLAudioElement>();
  let stopAt = 0;

  const current = $derived(items[Math.min(index, items.length - 1)]);

  function play(item: ReviewItem) {
    if (!audio) return;
    if (playing === item.annotation.id) return audio.pause();
    stopAt = item.annotation.end_s;
    // The media fragment starts playback there without waiting for metadata.
    audio.src = `${audioUrl(item.recording.id)}#t=${item.annotation.start_s}`;
    playing = item.annotation.id;
    void audio.play().catch(() => (playing = ''));
  }

  function settle(id: string) {
    items = items.filter((i) => i.annotation.id !== id);
    index = Math.min(index, Math.max(0, items.length - 1));
    fixing = false;
    if (!items.length) onempty();
  }

  async function act(run: () => Promise<unknown>, id: string) {
    try {
      await run();
      settle(id);
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  const accept = (item: ReviewItem) =>
    act(() => bulkAccept([item.annotation.id]), item.annotation.id);

  async function remove(item: ReviewItem) {
    const a = item.annotation;
    await act(async () => {
      await deleteAnnotation(a.id);
      toast.success('Label deleted', {
        label: 'Undo',
        run: () =>
          void createAnnotation(a.recording_id, fieldsOf(a)).catch((err) =>
            toast.error(errorText(err))
          ),
      });
    }, a.id);
  }

  async function fix(item: ReviewItem, text: string) {
    const id = item.annotation.id;
    if (text.trim() === (item.annotation.label ?? '')) return void (fixing = false);
    try {
      const annotation = await patchAnnotation(id, { label: text.trim() || null });
      if (review) return settle(id);
      items = items.map((i) => (i.annotation.id === id ? { ...i, annotation } : i));
      fixing = false;
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  async function acceptAll() {
    const ids = items.map((i) => i.annotation.id);
    try {
      await bulkAccept(ids);
      toast.success(`${plural(ids.length, 'label')} accepted`);
      items = [];
      onempty();
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  function onkeydown(e: KeyboardEvent) {
    if (!current || e.ctrlKey || e.metaKey || e.altKey) return;
    if (typingTarget(e.target) || ignoresShortcut(e.target, e.key)) return;
    const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    const run = {
      ArrowDown: () => (index = Math.min(items.length - 1, index + 1)),
      ArrowUp: () => (index = Math.max(0, index - 1)),
      ' ': () => play(current),
      a: review ? () => void accept(current) : undefined,
      f: () => (fixing = true),
      Delete: () => void remove(current),
      Backspace: () => void remove(current),
    }[key];
    if (!run) return;
    e.preventDefault();
    run();
  }

  function keepInView(active: boolean) {
    return (node: HTMLElement) => {
      if (active) node.scrollIntoView({ block: 'nearest' });
    };
  }
</script>

<svelte:window {onkeydown} />

<audio
  bind:this={audio}
  ontimeupdate={() => audio && audio.currentTime >= stopAt && audio.pause()}
  onpause={() => (playing = '')}
></audio>

<div class="mb-3 flex flex-wrap items-center gap-2 text-meta text-fg-3">
  <span><Kbd combo="space" /> hear</span>
  {#if review}<span><Kbd combo="a" /> accept</span>{/if}
  <span><Kbd combo="f" /> fix</span>
  <span><Kbd combo="delete" /> delete</span>
  <span class="grow"></span>
  {#if review}
    <button type="button" class="btn-sm" onclick={acceptAll}>
      <Icon name="check" size={14} /> Accept all {items.length}
    </button>
  {/if}
</div>

<ul class="space-y-2" aria-label="Labels to review">
  {#each items as item, i (item.annotation.id)}
    {const a = $derived(item.annotation)}
    {const active = $derived(i === index)}
    <li
      class="surface flex flex-wrap items-center gap-2 p-3 {active ? 'ring-2 ring-accent' : ''}"
      data-testid="review-row"
      aria-current={active ? 'true' : undefined}
      onfocusin={() => (index = i)}
      {@attach keepInView(active)}
    >
      <button
        type="button"
        class="btn btn-icon"
        aria-label="{playing === a.id ? 'Stop' : 'Hear'} {a.label ?? LAYER_LABEL[a.layer]}"
        onclick={() => {
          index = i;
          play(item);
        }}
      >
        <Icon name={playing === a.id ? 'pause' : 'play'} />
      </button>
      <div class="min-w-40 flex-1">
        {#if active && fixing}
          <input
            class="input"
            aria-label="Corrected text"
            value={a.label ?? ''}
            maxlength="500"
            onkeydown={(e) => {
              if (e.key === 'Enter') fix(item, e.currentTarget.value);
              if (e.key === 'Escape') fixing = false;
            }}
            {@attach (node: HTMLInputElement) => node.focus()}
          />
        {:else}
          <p class="text-body break-words">{a.label ?? LAYER_LABEL[a.layer]}</p>
        {/if}
        <p class="text-meta text-fg-3">
          <a class="text-accent-text underline" href="/r/{item.recording.id}?tab=labels">
            {item.recording.name}
          </a>
          at {formatTimestamp(a.start_s)} to {formatTimestamp(a.end_s)}
        </p>
      </div>
      <span class="chip">{LAYER_LABEL[a.layer]}</span>
      {#if a.confidence != null}
        <span class="chip {a.confidence < 0.6 ? 'chip-warn' : ''}">
          {Math.round(a.confidence * 100)}%
        </span>
      {/if}
      <div class="flex gap-1.5">
        {#if review}
          <button
            type="button"
            class="btn-sm {active ? 'btn-primary' : ''}"
            onclick={() => accept(item)}
          >
            <Icon name="check" size={14} /> Accept
          </button>
        {/if}
        <button
          type="button"
          class="btn-sm"
          onclick={() => {
            index = i;
            fixing = true;
          }}
        >
          <Icon name="pencil" size={14} /> Fix
        </button>
        <button
          type="button"
          class="btn-sm btn-ghost btn-icon"
          aria-label="Delete {a.label ?? LAYER_LABEL[a.layer]}"
          onclick={() => remove(item)}
        >
          <Icon name="trash-2" size={14} />
        </button>
      </div>
    </li>
  {/each}
</ul>
