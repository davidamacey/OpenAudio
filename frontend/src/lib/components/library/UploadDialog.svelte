<!-- Upload files (audio or video; the server transcodes) or import from a URL. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { untrack } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import type { Collection, IngestAccepted, Recording } from '#lib/api/models.js';
  import { importUrl, uploadRecording } from '#lib/api/recordings.js';
  import { getSettings } from '#lib/api/system.js';
  import { formatBytes, plural } from '#lib/format.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import Modal from '../Modal.svelte';
  import FilePicker from '../ui/FilePicker.svelte';
  import Icon from '../ui/Icon.svelte';

  let {
    collections = [],
    collectionId = '',
    onuploaded,
    onclose,
  }: {
    collections?: Collection[];
    collectionId?: string;
    onuploaded: (recording: Recording) => void;
    onclose: () => void;
  } = $props();

  interface Item {
    id: number;
    file: File;
    progress: number;
    state: 'waiting' | 'uploading' | 'done' | 'failed';
    error: string;
    recordingId: string;
  }

  let target = $state(untrack(() => collectionId));
  let items = $state<Item[]>([]);
  let url = $state('');
  /** Undefined until the saved default is known; the server then decides. */
  let analyze = $state<boolean | undefined>();
  let importing = $state(false);
  let over = $state(false);
  let sending = false;
  let nextId = 0;

  onMount(() => {
    getSettings().then(
      (s) => (analyze ??= s.auto_analyze),
      () => {}
    );
  });

  const done = $derived(items.filter((i) => i.state === 'done').length);

  function add(files: File[]) {
    items.push(
      ...files.map((file) => ({
        id: ++nextId,
        file,
        progress: 0,
        state: 'waiting' as const,
        error: '',
        recordingId: '',
      }))
    );
    void send();
  }

  function finished({ recording, job }: IngestAccepted) {
    jobStore.track(job);
    if (recording) onuploaded(recording);
  }

  // One file at a time: large uploads in parallel only slow each other down.
  async function send() {
    if (sending) return;
    sending = true;
    for (let item = next(); item; item = next()) {
      const current = item;
      current.state = 'uploading';
      try {
        const res = await uploadRecording(
          current.file,
          { collectionId: target || undefined, analyze },
          (p) => (current.progress = p)
        );
        current.state = 'done';
        current.recordingId = res.recording?.id ?? '';
        finished(res);
      } catch (err) {
        current.state = 'failed';
        current.error = errorText(err);
        toast.error(`${current.file.name}: ${current.error}`);
      }
    }
    sending = false;
  }

  const next = () => items.find((i) => i.state === 'waiting');

  function again(item: Item) {
    item.state = 'waiting';
    item.error = '';
    item.progress = 0;
    void send();
  }

  async function fromUrl() {
    if (!url.trim() || importing) return;
    importing = true;
    try {
      finished(await importUrl(url.trim(), { collectionId: target || undefined, analyze }));
      toast.success('Import started; it appears in the library when the download ends.');
      url = '';
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      importing = false;
    }
  }
</script>

<Modal title="Add audio" wide {onclose}>
  <div class="space-y-4">
    {#if collections.length}
      <label class="label">
        Add to collection
        <select class="select mt-1" bind:value={target}>
          <option value="">None</option>
          {#each collections as c (c.id)}
            <option value={c.id}>{c.name}</option>
          {/each}
        </select>
      </label>
    {/if}

    <label class="flex items-center gap-2 text-body">
      <input
        type="checkbox"
        checked={analyze ?? false}
        onchange={(e) => (analyze = e.currentTarget.checked)}
      />
      Analyze after upload
    </label>

    <!-- Dropping is a shortcut; the file button below does the same from the keyboard. -->
    <div
      role="group"
      aria-label="Files"
      class="rounded-card border border-dashed p-4 {over
        ? 'border-accent bg-accent-soft'
        : 'border-line-strong'}"
      ondragover={(e) => {
        e.preventDefault();
        over = true;
      }}
      ondragleave={() => (over = false)}
      ondrop={(e) => {
        e.preventDefault();
        over = false;
        add(Array.from(e.dataTransfer?.files ?? []));
      }}
    >
      <FilePicker
        label="Audio or video files (drop them here, or choose)"
        buttonLabel="Choose files"
        multiple
        accept="audio/*,video/*,.wav,.flac,.mp3,.ogg,.opus,.m4a,.aac,.mp4,.mkv,.webm,.mov"
        onchange={add}
      />
    </div>

    {#if items.length}
      <ul class="space-y-2" aria-label="Uploads">
        {#each items as item (item.id)}
          <li class="surface space-y-1 p-2">
            <div class="flex items-center gap-2">
              <span class="min-w-0 flex-1 truncate text-body">{item.file.name}</span>
              <span class="text-meta text-fg-3">{formatBytes(item.file.size)}</span>
              {#if item.state === 'done'}
                <span class="chip chip-success">Uploaded</span>
                {#if item.recordingId}
                  <a aria-label="Open {item.file.name}" class="btn-sm" href="/r/{item.recordingId}">
                    Open
                  </a>
                {/if}
              {:else if item.state === 'failed'}
                <span class="chip chip-danger">Failed</span>
                <button
                  aria-label="Retry {item.file.name}"
                  type="button"
                  class="btn-sm"
                  onclick={() => again(item)}
                >
                  Retry
                </button>
              {:else}
                <span class="chip">{item.state === 'waiting' ? 'Waiting' : 'Uploading'}</span>
              {/if}
            </div>
            {#if item.state === 'uploading'}
              <progress
                class="progress"
                max="1"
                value={item.progress}
                aria-label="Upload of {item.file.name}"
              ></progress>
            {/if}
            {#if item.error}<p class="text-meta text-danger-text">{item.error}</p>{/if}
          </li>
        {/each}
      </ul>
      <p class="text-meta text-fg-3" role="status">
        {done} of {plural(items.length, 'file')} uploaded
      </p>
    {/if}

    <form
      class="flex flex-wrap items-end gap-2"
      onsubmit={(e) => {
        e.preventDefault();
        void fromUrl();
      }}
    >
      <label class="label mb-0 min-w-0 flex-1">
        Or import from a URL
        <input class="input mt-1" type="url" bind:value={url} placeholder="https://" />
      </label>
      <button type="submit" class="btn" aria-disabled={importing || !url.trim()}>
        <Icon name="link-2" /> Import
      </button>
    </form>

    <div class="flex justify-end">
      <button type="button" class="btn" onclick={onclose}>Done</button>
    </div>
  </div>
</Modal>
