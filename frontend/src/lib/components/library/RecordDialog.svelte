<!-- Record from the microphone, listen back, and add the take to the library. -->
<script lang="ts">
  import { errorText } from '#lib/api/client.js';
  import type { Recording } from '#lib/api/models.js';
  import { uploadRecording } from '#lib/api/recordings.js';
  import { formatTime } from '#lib/format.js';
  import { pickRecordingType, takeName } from '#lib/recorder.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import Modal from '../Modal.svelte';
  import Icon from '../ui/Icon.svelte';

  let {
    collectionId,
    onuploaded,
    onclose,
  }: {
    collectionId?: string;
    onuploaded: (recording: Recording) => void;
    onclose: () => void;
  } = $props();

  type Phase = 'idle' | 'starting' | 'recording' | 'review' | 'uploading';

  // Browsers offer the microphone only to secure pages (HTTPS or localhost).
  const supported = typeof MediaRecorder !== 'undefined' && !!navigator.mediaDevices?.getUserMedia;

  let phase = $state<Phase>('idle');
  let problem = $state('');
  let seconds = $state(0);
  let level = $state(0);
  let name = $state('');
  let take = $state<{ blob: Blob; url: string; extension: string } | null>(null);

  let recorder: MediaRecorder | null = null;
  let release = () => {};

  async function start() {
    problem = '';
    phase = 'starting';
    try {
      const type = pickRecordingType((m) => MediaRecorder.isTypeSupported(m));
      if (!type) throw new Error('This browser cannot record audio.');
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const context = new AudioContext();
      const analyser = context.createAnalyser();
      context.createMediaStreamSource(stream).connect(analyser);
      const samples = new Uint8Array(analyser.fftSize);
      const began = performance.now();
      const meter = setInterval(() => {
        analyser.getByteTimeDomainData(samples);
        level = Math.max(...samples.map((v) => Math.abs(v - 128))) / 128;
        seconds = (performance.now() - began) / 1000;
      }, 100);
      release = () => {
        clearInterval(meter);
        stream.getTracks().forEach((t) => t.stop());
        void context.close();
        release = () => {};
      };

      const chunks: Blob[] = [];
      recorder = new MediaRecorder(stream, { mimeType: type.mime });
      recorder.ondataavailable = (e) => chunks.push(e.data);
      recorder.onstop = () => {
        const blob = new Blob(chunks, { type: type.mime });
        take = { blob, url: URL.createObjectURL(blob), extension: type.extension };
        name = takeName(new Date());
        phase = 'review';
        release();
      };
      recorder.start(1000);
      seconds = 0;
      phase = 'recording';
    } catch (err) {
      release();
      phase = 'idle';
      problem =
        err instanceof DOMException && err.name === 'NotAllowedError'
          ? 'The browser blocked the microphone. Allow it in the address bar and try again.'
          : errorText(err);
    }
  }

  function discard() {
    if (take) URL.revokeObjectURL(take.url);
    take = null;
    seconds = 0;
    phase = 'idle';
  }

  async function upload() {
    if (!take || !name.trim()) return;
    phase = 'uploading';
    try {
      const file = new File([take.blob], `${name.trim()}.${take.extension}`, {
        type: take.blob.type,
      });
      const res = await uploadRecording(file, { collectionId });
      jobStore.track(res.job);
      if (res.recording) onuploaded(res.recording);
      toast.success('Recording added');
      onclose();
    } catch (err) {
      problem = errorText(err);
      phase = 'review';
    }
  }

  $effect(() => () => {
    if (recorder && recorder.state !== 'inactive') {
      recorder.onstop = null;
      recorder.stop();
    }
    release();
    if (take) URL.revokeObjectURL(take.url);
  });
</script>

<Modal title="Record audio" {onclose}>
  <div class="space-y-4">
    {#if !supported}
      <p class="text-body text-fg-2">
        Recording needs a secure page. Open OpenAudio over HTTPS or on localhost, or upload a file.
      </p>
    {:else}
      {#if problem}<p class="text-body text-danger-text" role="alert">{problem}</p>{/if}
      {#if phase === 'idle' || phase === 'starting'}
        <p class="text-body text-fg-2">Press record, speak, then stop to listen back.</p>
        <button
          type="button"
          class="btn btn-primary w-full"
          aria-disabled={phase === 'starting'}
          onclick={() => phase === 'idle' && start()}
        >
          <Icon name="mic" /> Record
        </button>
      {:else if phase === 'recording'}
        <p class="text-center text-h1 tabular-nums" role="timer">{formatTime(seconds)}</p>
        <meter class="h-3 w-full" min="0" max="1" value={level} aria-label="Input level"></meter>
        <button type="button" class="btn btn-danger w-full" onclick={() => recorder?.stop()}>
          <Icon name="square" /> Stop
        </button>
      {:else if take}
        <audio controls src={take.url} aria-label="Take" class="w-full"></audio>
        <label class="label">
          Name
          <input class="input mt-1" bind:value={name} maxlength="200" />
        </label>
        <div class="flex flex-wrap justify-end gap-2">
          <button type="button" class="btn" disabled={phase === 'uploading'} onclick={discard}>
            Discard and record again
          </button>
          <button
            type="button"
            class="btn btn-primary"
            aria-disabled={phase === 'uploading' || !name.trim()}
            onclick={() => phase === 'review' && upload()}
          >
            {phase === 'uploading' ? 'Adding' : 'Add to library'}
          </button>
        </div>
      {/if}
    {/if}
  </div>
</Modal>
