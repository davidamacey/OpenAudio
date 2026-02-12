<script lang="ts">
  import {
    Download,
    FileAudio,
    FileText,
    Package,
    Users,
  } from "lucide-svelte";
  import Modal from "$components/common/Modal.svelte";
  import Button from "$components/common/Button.svelte";
  import ProgressBar from "$components/common/ProgressBar.svelte";
  import {
    exportRegion,
    exportCollection,
    exportSpeaker,
    downloadExport,
    type ExportFormat,
  } from "$lib/api/export";
  import { tasksStore } from "$lib/stores/tasks.svelte";
  import { selectionStore } from "$lib/stores/selection.svelte";
  import { formatDuration } from "$lib/utils/time";
  import { TaskStatus } from "$lib/types/task";

  interface Props {
    open: boolean;
    collectionId: string;
    collectionName: string;
    fileIds?: string[];
    speakerIds?: string[];
    hasSpeakers?: boolean;
    hasTranscript?: boolean;
    onclose?: () => void;
  }

  let {
    open = $bindable(false),
    collectionId,
    collectionName,
    fileIds = [],
    speakerIds = [],
    hasSpeakers = false,
    hasTranscript = false,
    onclose,
  }: Props = $props();

  type ExportType = "region" | "collection" | "speakers";

  const hasRegionSelection = $derived(selectionStore.hasSelection);

  let exportType = $state<ExportType>("collection");
  let audioFormat = $state<ExportFormat>("wav");
  let sampleRate = $state(44100);

  let isExporting = $state(false);
  let progress = $state(0);
  let error = $state<string | null>(null);

  const audioFormats: { value: ExportFormat; label: string }[] = [
    { value: "wav", label: "WAV (Lossless)" },
    { value: "flac", label: "FLAC (Lossless)" },
    { value: "mp3", label: "MP3 (320kbps)" },
    { value: "ogg", label: "OGG (192kbps)" },
  ];

  const sampleRates = [22050, 44100, 48000, 96000];

  async function startExport() {
    isExporting = true;
    progress = 0;
    error = null;

    try {
      let taskId: string;

      if (
        exportType === "region" &&
        selectionStore.start != null &&
        selectionStore.end != null
      ) {
        // Region export: use selected track IDs or first file
        const targetFileId =
          selectionStore.trackIds.length > 0
            ? selectionStore.trackIds[0]
            : fileIds[0];

        if (!targetFileId) {
          error = "No file available for region export";
          isExporting = false;
          return;
        }

        const response = await exportRegion(targetFileId, {
          startTime: selectionStore.start,
          endTime: selectionStore.end,
          format: audioFormat,
          sampleRate,
        });
        taskId = response.task_id;
      } else if (exportType === "speakers" && speakerIds.length > 0) {
        // Speaker export: export first speaker (TODO: batch)
        const response = await exportSpeaker(speakerIds[0], {
          format: audioFormat,
          sampleRate,
          mergeSegments: true,
        });
        taskId = response.task_id;
      } else {
        // Collection export
        const response = await exportCollection(collectionId, {
          format: audioFormat,
          includeAnalysis: true,
        });
        taskId = response.task_id;
      }

      // Poll for completion
      tasksStore.startPolling(taskId, async (task) => {
        progress = task.progress ?? 0;

        if (task.status === TaskStatus.COMPLETED) {
          const filename =
            (task.result?.data?.filename as string) ??
            `${collectionName}-export.${audioFormat}`;
          downloadExport(taskId, filename);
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
        <!-- Region Export (shown first if selection exists) -->
        {#if hasRegionSelection}
          <button
            type="button"
            class="flex flex-col items-center gap-2 p-4 rounded-lg border transition-colors
                   {exportType === 'region'
              ? 'border-primary-500 bg-primary-500/10'
              : 'border-amber-700/50 hover:border-amber-600'}"
            onclick={() => (exportType = "region")}
            disabled={isExporting}
          >
            <Download
              class="w-6 h-6 {exportType === 'region'
                ? 'text-primary-400'
                : 'text-amber-400'}"
            />
            <span
              class="text-sm {exportType === 'region'
                ? 'text-white'
                : 'text-amber-300'}">Selected Region</span
            >
            <span class="text-[10px] text-gray-500">
              {formatDuration(selectionStore.start ?? 0)} - {formatDuration(selectionStore.end ?? 0)}
            </span>
          </button>
        {/if}

        <button
          type="button"
          class="flex flex-col items-center gap-2 p-4 rounded-lg border transition-colors
                 {exportType === 'collection'
            ? 'border-primary-500 bg-primary-500/10'
            : 'border-gray-700 hover:border-gray-600'}"
          onclick={() => (exportType = "collection")}
          disabled={isExporting}
        >
          <FileAudio
            class="w-6 h-6 {exportType === 'collection'
              ? 'text-primary-400'
              : 'text-gray-400'}"
          />
          <span
            class="text-sm {exportType === 'collection'
              ? 'text-white'
              : 'text-gray-300'}">Full Collection</span
          >
        </button>

        <button
          type="button"
          class="flex flex-col items-center gap-2 p-4 rounded-lg border transition-colors
                 {exportType === 'speakers'
            ? 'border-primary-500 bg-primary-500/10'
            : 'border-gray-700 hover:border-gray-600'}
                 {!hasSpeakers ? 'opacity-50 cursor-not-allowed' : ''}"
          onclick={() => hasSpeakers && (exportType = "speakers")}
          disabled={isExporting || !hasSpeakers}
        >
          <Users
            class="w-6 h-6 {exportType === 'speakers'
              ? 'text-primary-400'
              : 'text-gray-400'}"
          />
          <span
            class="text-sm {exportType === 'speakers'
              ? 'text-white'
              : 'text-gray-300'}">By Speaker</span
          >
        </button>
      </div>
    </div>

    <!-- Format Options -->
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
