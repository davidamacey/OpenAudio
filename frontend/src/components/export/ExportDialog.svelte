<script lang="ts">
  import {
    Download,
    FileAudio,
    Package,
    Users,
    Layers,
  } from "lucide-svelte";
  import Modal from "$components/common/Modal.svelte";
  import Button from "$components/common/Button.svelte";
  import ProgressBar from "$components/common/ProgressBar.svelte";
  import {
    exportRegion,
    exportCollection,
    exportSpeaker,
    exportMultiRegion,
    downloadExport,
    type ExportFormat,
  } from "$lib/api/export";
  import { tasksStore } from "$lib/stores/tasks.svelte";
  import { selectionStore } from "$lib/stores/selection.svelte";
  import { formatDuration } from "$lib/utils/time";
  import { TaskStatus } from "$lib/types/task";
  import type { AudioFile } from "$lib/types/collection";

  interface Props {
    open: boolean;
    collectionId: string;
    collectionName: string;
    files?: AudioFile[];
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
    files = [],
    fileIds = [],
    speakerIds = [],
    hasSpeakers = false,
    hasTranscript = false,
    onclose,
  }: Props = $props();

  type ExportType = "region" | "collection" | "speakers";

  const hasRegionSelection = $derived(selectionStore.hasSelection);
  const selectedTrackIds = $derived(selectionStore.trackIds);
  const hasMultiTrackSelection = $derived(
    hasRegionSelection && selectedTrackIds.length > 1,
  );

  let exportType = $state<ExportType>("collection");
  let audioFormat = $state<ExportFormat>("wav");
  let sampleRate = $state(44100);
  let multiTrackMode = $state<"separate" | "mix">("separate");

  // Track selection for multi-track export
  let selectedFileIds = $state<Set<string>>(new Set());

  // Initialize selected files from selection store when dialog opens
  $effect(() => {
    if (open && hasMultiTrackSelection) {
      selectedFileIds = new Set(selectedTrackIds);
      exportType = "region";
    }
  });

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

  const effectiveFileIds = $derived(
    fileIds.length > 0 ? fileIds : files.map((f) => f.id),
  );

  function toggleFileSelection(fileId: string) {
    const next = new Set(selectedFileIds);
    if (next.has(fileId)) {
      next.delete(fileId);
    } else {
      next.add(fileId);
    }
    selectedFileIds = next;
  }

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
        const regionFileIds = selectedFileIds.size > 0
          ? Array.from(selectedFileIds)
          : selectedTrackIds.length > 0
            ? selectedTrackIds
            : [effectiveFileIds[0]];

        if (regionFileIds.length > 1) {
          // Multi-track region export
          const response = await exportMultiRegion(regionFileIds, {
            startTime: selectionStore.start,
            endTime: selectionStore.end,
            format: audioFormat,
            mode: multiTrackMode,
            sampleRate,
          });
          taskId = response.task_id;
        } else {
          // Single-track region export
          const targetFileId = regionFileIds[0];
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
        }
      } else if (exportType === "speakers" && speakerIds.length > 0) {
        const response = await exportSpeaker(speakerIds[0], {
          format: audioFormat,
          sampleRate,
          mergeSegments: true,
        });
        taskId = response.task_id;
      } else {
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

    <!-- Multi-track options (only for region export with multiple files) -->
    {#if exportType === "region" && files.length > 1}
      <div class="space-y-3">
        <h3 class="text-sm font-medium text-gray-300">Tracks to Export</h3>
        <div class="space-y-1 max-h-32 overflow-y-auto">
          {#each files as file (file.id)}
            <label
              class="flex items-center gap-2 px-3 py-1.5 rounded hover:bg-gray-800/50 cursor-pointer"
            >
              <input
                type="checkbox"
                checked={selectedFileIds.has(file.id)}
                onchange={() => toggleFileSelection(file.id)}
                class="rounded border-gray-600"
                disabled={isExporting}
              />
              <FileAudio class="w-3.5 h-3.5 text-gray-500" />
              <span class="text-sm text-gray-300 truncate">{file.filename}</span>
            </label>
          {/each}
        </div>

        {#if selectedFileIds.size > 1}
          <div>
            <label class="block text-sm text-gray-400 mb-2" for="multiTrackMode">
              Export Mode
            </label>
            <div class="grid grid-cols-2 gap-2">
              <button
                type="button"
                class="flex items-center justify-center gap-2 p-2.5 rounded-lg border text-sm transition-colors
                       {multiTrackMode === 'separate'
                  ? 'border-primary-500 bg-primary-500/10 text-white'
                  : 'border-gray-700 text-gray-400 hover:border-gray-600'}"
                onclick={() => (multiTrackMode = "separate")}
                disabled={isExporting}
              >
                <Package class="w-4 h-4" />
                Individual Files (ZIP)
              </button>
              <button
                type="button"
                class="flex items-center justify-center gap-2 p-2.5 rounded-lg border text-sm transition-colors
                       {multiTrackMode === 'mix'
                  ? 'border-primary-500 bg-primary-500/10 text-white'
                  : 'border-gray-700 text-gray-400 hover:border-gray-600'}"
                onclick={() => (multiTrackMode = "mix")}
                disabled={isExporting}
              >
                <Layers class="w-4 h-4" />
                Mixed Together
              </button>
            </div>
          </div>
        {/if}
      </div>
    {/if}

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
