<script lang="ts">
  import {
    Download,
    FileAudio,
    FileText,
    Package,
    Loader2,
  } from "lucide-svelte";
  import Modal from "$components/common/Modal.svelte";
  import Button from "$components/common/Button.svelte";
  import ProgressBar from "$components/common/ProgressBar.svelte";
  import {
    exportMixed,
    exportStems,
    exportTranscript,
    getExportResult,
    downloadExport,
    getDefaultExportOptions,
    type ExportFormat,
    type TranscriptExportOptions,
  } from "$lib/api/export";
  import { tasksStore } from "$lib/stores/tasks";
  import { TaskStatus } from "$lib/types/task";

  interface Props {
    open: boolean;
    collectionId: string;
    collectionName: string;
    hasSpeakers?: boolean;
    hasTranscript?: boolean;
    onclose?: () => void;
  }

  let {
    open = $bindable(false),
    collectionId,
    collectionName,
    hasSpeakers = false,
    hasTranscript = false,
    onclose,
  }: Props = $props();

  type ExportType = "mixed" | "stems" | "transcript";

  let exportType = $state<ExportType>("mixed");
  let audioFormat = $state<ExportFormat>("wav");
  let transcriptFormat = $state<TranscriptExportOptions["format"]>("srt");
  let separateSpeakers = $state(false);
  let includeSpeakerLabels = $state(true);
  let includeTimestamps = $state(true);
  let normalize = $state(true);
  let sampleRate = $state(44100);

  let isExporting = $state(false);
  let progress = $state(0);
  let error = $state<string | null>(null);

  const audioFormats: { value: ExportFormat; label: string }[] = [
    { value: "wav", label: "WAV (Lossless)" },
    { value: "flac", label: "FLAC (Lossless)" },
    { value: "mp3", label: "MP3 (320kbps)" },
    { value: "aac", label: "AAC (256kbps)" },
    { value: "ogg", label: "OGG (192kbps)" },
  ];

  const transcriptFormats: {
    value: TranscriptExportOptions["format"];
    label: string;
  }[] = [
    { value: "srt", label: "SRT (Subtitles)" },
    { value: "vtt", label: "WebVTT (Web)" },
    { value: "txt", label: "Plain Text" },
    { value: "json", label: "JSON (Structured)" },
  ];

  const sampleRates = [22050, 44100, 48000, 96000];

  async function startExport() {
    isExporting = true;
    progress = 0;
    error = null;

    try {
      let response;

      if (exportType === "transcript") {
        response = await exportTranscript(collectionId, {
          format: transcriptFormat,
          includeSpeakerLabels,
          includeTimestamps,
        });
      } else if (exportType === "stems") {
        response = await exportStems(collectionId, {
          format: audioFormat,
          sampleRate,
          normalize,
          separateSpeakers,
        });
      } else {
        const defaults = getDefaultExportOptions(audioFormat);
        response = await exportMixed(collectionId, {
          format: audioFormat,
          sampleRate,
          normalize,
          ...defaults,
        });
      }

      // Poll for completion
      const taskId = response.taskId;
      tasksStore.startPolling(taskId, async (task) => {
        progress = task.progress;

        if (task.status === TaskStatus.COMPLETED) {
          const result = await getExportResult(taskId);
          downloadExport(result.url, result.filename);
          isExporting = false;
          open = false;
        } else if (task.status === TaskStatus.FAILED) {
          error = task.error?.message || "Export failed";
          isExporting = false;
        }
      });
    } catch (err) {
      error = err instanceof Error ? err.message : "Export failed";
      isExporting = false;
    }
  }

  function handleClose() {
    if (!isExporting) {
      open = false;
      onclose?.();
    }
  }
</script>

<Modal
  bind:open
  title="Export Collection"
  size="lg"
  onclose={handleClose}
  closeOnBackdrop={!isExporting}
>
  <div class="space-y-6">
    <!-- Export Type -->
    <div>
      <h3 class="text-sm font-medium text-gray-300 mb-3">Export Type</h3>
      <div class="grid grid-cols-3 gap-3">
        <button
          type="button"
          class="flex flex-col items-center gap-2 p-4 rounded-lg border transition-colors
					       {exportType === 'mixed'
            ? 'border-primary-500 bg-primary-500/10'
            : 'border-gray-700 hover:border-gray-600'}"
          onclick={() => (exportType = "mixed")}
          disabled={isExporting}
        >
          <FileAudio
            class="w-6 h-6 {exportType === 'mixed'
              ? 'text-primary-400'
              : 'text-gray-400'}"
          />
          <span
            class="text-sm {exportType === 'mixed'
              ? 'text-white'
              : 'text-gray-300'}">Mixed Audio</span
          >
        </button>

        <button
          type="button"
          class="flex flex-col items-center gap-2 p-4 rounded-lg border transition-colors
					       {exportType === 'stems'
            ? 'border-primary-500 bg-primary-500/10'
            : 'border-gray-700 hover:border-gray-600'}
					       {!hasSpeakers ? 'opacity-50 cursor-not-allowed' : ''}"
          onclick={() => hasSpeakers && (exportType = "stems")}
          disabled={isExporting || !hasSpeakers}
        >
          <Package
            class="w-6 h-6 {exportType === 'stems'
              ? 'text-primary-400'
              : 'text-gray-400'}"
          />
          <span
            class="text-sm {exportType === 'stems'
              ? 'text-white'
              : 'text-gray-300'}">Stems</span
          >
        </button>

        <button
          type="button"
          class="flex flex-col items-center gap-2 p-4 rounded-lg border transition-colors
					       {exportType === 'transcript'
            ? 'border-primary-500 bg-primary-500/10'
            : 'border-gray-700 hover:border-gray-600'}
					       {!hasTranscript ? 'opacity-50 cursor-not-allowed' : ''}"
          onclick={() => hasTranscript && (exportType = "transcript")}
          disabled={isExporting || !hasTranscript}
        >
          <FileText
            class="w-6 h-6 {exportType === 'transcript'
              ? 'text-primary-400'
              : 'text-gray-400'}"
          />
          <span
            class="text-sm {exportType === 'transcript'
              ? 'text-white'
              : 'text-gray-300'}">Transcript</span
          >
        </button>
      </div>
    </div>

    <!-- Format Options -->
    {#if exportType !== "transcript"}
      <div class="grid grid-cols-2 gap-4">
        <div>
          <label class="block text-sm text-gray-400 mb-2" for="audioFormat">
            Audio Format
          </label>
          <select
            id="audioFormat"
            bind:value={audioFormat}
            class="input"
            disabled={isExporting}
          >
            {#each audioFormats as format}
              <option value={format.value}>{format.label}</option>
            {/each}
          </select>
        </div>

        <div>
          <label class="block text-sm text-gray-400 mb-2" for="sampleRate">
            Sample Rate
          </label>
          <select
            id="sampleRate"
            bind:value={sampleRate}
            class="input"
            disabled={isExporting}
          >
            {#each sampleRates as rate}
              <option value={rate}>{rate} Hz</option>
            {/each}
          </select>
        </div>
      </div>

      <div class="space-y-3">
        <label class="flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            bind:checked={normalize}
            class="w-4 h-4 rounded border-gray-600 bg-gray-700 text-primary-500"
            disabled={isExporting}
          />
          <span class="text-sm text-gray-300">Normalize audio levels</span>
        </label>

        {#if exportType === "stems" && hasSpeakers}
          <label class="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              bind:checked={separateSpeakers}
              class="w-4 h-4 rounded border-gray-600 bg-gray-700 text-primary-500"
              disabled={isExporting}
            />
            <span class="text-sm text-gray-300">Separate by speaker</span>
          </label>
        {/if}
      </div>
    {:else}
      <div>
        <label class="block text-sm text-gray-400 mb-2" for="transcriptFormat">
          Format
        </label>
        <select
          id="transcriptFormat"
          bind:value={transcriptFormat}
          class="input"
          disabled={isExporting}
        >
          {#each transcriptFormats as format}
            <option value={format.value}>{format.label}</option>
          {/each}
        </select>
      </div>

      <div class="space-y-3">
        <label class="flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            bind:checked={includeSpeakerLabels}
            class="w-4 h-4 rounded border-gray-600 bg-gray-700 text-primary-500"
            disabled={isExporting}
          />
          <span class="text-sm text-gray-300">Include speaker labels</span>
        </label>

        <label class="flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            bind:checked={includeTimestamps}
            class="w-4 h-4 rounded border-gray-600 bg-gray-700 text-primary-500"
            disabled={isExporting}
          />
          <span class="text-sm text-gray-300">Include timestamps</span>
        </label>
      </div>
    {/if}

    <!-- Progress -->
    {#if isExporting}
      <div class="p-4 bg-gray-800 rounded-lg">
        <div class="flex items-center justify-between mb-2">
          <span class="text-sm text-white">Exporting...</span>
          <span class="text-sm text-gray-400">{progress}%</span>
        </div>
        <ProgressBar value={progress} />
      </div>
    {/if}

    <!-- Error -->
    {#if error}
      <div class="p-4 bg-red-500/10 border border-red-500/50 rounded-lg">
        <p class="text-sm text-red-400">{error}</p>
      </div>
    {/if}
  </div>

  {#snippet footer()}
    <Button variant="secondary" onclick={handleClose} disabled={isExporting}>
      Cancel
    </Button>
    <Button variant="primary" onclick={startExport} loading={isExporting}>
      {#snippet icon()}
        <Download class="w-4 h-4" />
      {/snippet}
      Export
    </Button>
  {/snippet}
</Modal>
