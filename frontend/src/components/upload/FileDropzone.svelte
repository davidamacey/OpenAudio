<script lang="ts">
  import { Upload, FileAudio, X, Loader2 } from "lucide-svelte";
  import { formatFileSize, formatDuration } from "$lib/utils/time";
  import Button from "$components/common/Button.svelte";
  import ProgressBar from "$components/common/ProgressBar.svelte";

  interface Props {
    accept?: string;
    multiple?: boolean;
    maxSize?: number;
    maxFiles?: number;
    disabled?: boolean;
    onfiles?: (files: File[]) => void;
    onupload?: (files: File[]) => Promise<void>;
  }

  let {
    accept = "audio/*,video/*",
    multiple = true,
    maxSize = 500 * 1024 * 1024,
    maxFiles = 10,
    disabled = false,
    onfiles,
    onupload,
  }: Props = $props();

  interface FilePreview {
    file: File;
    id: string;
    preview?: string;
    duration?: number;
    error?: string;
    progress: number;
    uploading: boolean;
  }

  let files = $state<FilePreview[]>([]);
  let isDragOver = $state(false);
  let isUploading = $state(false);
  let inputElement: HTMLInputElement;

  const totalSize = $derived(files.reduce((sum, f) => sum + f.file.size, 0));
  const hasErrors = $derived(files.some((f) => f.error));
  const canUpload = $derived(files.length > 0 && !hasErrors && !isUploading);

  function handleDragEnter(event: DragEvent) {
    event.preventDefault();
    if (!disabled) isDragOver = true;
  }

  function handleDragLeave(event: DragEvent) {
    event.preventDefault();
    isDragOver = false;
  }

  function handleDragOver(event: DragEvent) {
    event.preventDefault();
  }

  function handleDrop(event: DragEvent) {
    event.preventDefault();
    isDragOver = false;

    if (disabled) return;

    const droppedFiles = Array.from(event.dataTransfer?.files || []);
    processFiles(droppedFiles);
  }

  function handleInputChange(event: Event) {
    const input = event.target as HTMLInputElement;
    const selectedFiles = Array.from(input.files || []);
    processFiles(selectedFiles);
    input.value = "";
  }

  function processFiles(newFiles: File[]) {
    const validFiles: FilePreview[] = [];

    for (const file of newFiles) {
      if (files.length + validFiles.length >= maxFiles) {
        break;
      }

      const preview: FilePreview = {
        file,
        id: crypto.randomUUID(),
        progress: 0,
        uploading: false,
      };

      if (file.size > maxSize) {
        preview.error = `File too large (max ${formatFileSize(maxSize)})`;
      } else if (
        !file.type.startsWith("audio/") &&
        !file.type.startsWith("video/")
      ) {
        preview.error = "Invalid file type";
      }

      if (!preview.error && file.type.startsWith("audio/")) {
        loadAudioDuration(preview);
      }

      validFiles.push(preview);
    }

    files = [...files, ...validFiles];
    onfiles?.(files.filter((f) => !f.error).map((f) => f.file));
  }

  async function loadAudioDuration(preview: FilePreview) {
    try {
      const audio = new Audio();
      audio.src = URL.createObjectURL(preview.file);

      await new Promise<void>((resolve, reject) => {
        audio.onloadedmetadata = () => {
          preview.duration = audio.duration;
          resolve();
        };
        audio.onerror = () => reject(new Error("Failed to load audio"));
      });

      URL.revokeObjectURL(audio.src);
    } catch {
      // Duration loading failed, but file is still valid
    }
  }

  function removeFile(id: string) {
    files = files.filter((f) => f.id !== id);
    onfiles?.(files.filter((f) => !f.error).map((f) => f.file));
  }

  function clearAll() {
    files = [];
    onfiles?.([]);
  }

  async function startUpload() {
    if (!onupload || !canUpload) return;

    isUploading = true;
    const validFiles = files.filter((f) => !f.error).map((f) => f.file);

    try {
      await onupload(validFiles);
      files = [];
    } catch (error) {
      console.error("Upload failed:", error);
    } finally {
      isUploading = false;
    }
  }

  function openFilePicker() {
    inputElement?.click();
  }
</script>

<div class="w-full space-y-4">
  <!-- Dropzone -->
  <div
    class="relative border-2 border-dashed rounded-xl p-8 transition-all duration-200 cursor-pointer
		       {isDragOver
      ? 'border-primary-500 bg-primary-500/10'
      : 'border-gray-700 hover:border-gray-600 bg-gray-800/50'}
		       {disabled ? 'opacity-50 cursor-not-allowed' : ''}"
    ondragenter={handleDragEnter}
    ondragleave={handleDragLeave}
    ondragover={handleDragOver}
    ondrop={handleDrop}
    onclick={openFilePicker}
    onkeydown={(e) => e.key === "Enter" && openFilePicker()}
    role="button"
    tabindex={disabled ? -1 : 0}
  >
    <input
      bind:this={inputElement}
      type="file"
      {accept}
      {multiple}
      {disabled}
      class="hidden"
      onchange={handleInputChange}
    />

    <div class="flex flex-col items-center justify-center text-center">
      <div class="p-4 rounded-full bg-gray-700/50 mb-4">
        <Upload class="w-8 h-8 text-gray-400" />
      </div>

      <p class="text-lg font-medium text-white mb-2">
        Drop audio files here or click to browse
      </p>

      <p class="text-sm text-gray-400">
        Supports WAV, MP3, FLAC, AAC, OGG, and video files
      </p>

      <p class="text-xs text-gray-500 mt-2">
        Max {formatFileSize(maxSize)} per file, up to {maxFiles} files
      </p>
    </div>
  </div>

  <!-- File List -->
  {#if files.length > 0}
    <div class="space-y-2">
      <div class="flex items-center justify-between">
        <p class="text-sm text-gray-400">
          {files.length} file{files.length === 1 ? "" : "s"} ({formatFileSize(
            totalSize,
          )})
        </p>
        <button
          type="button"
          class="text-sm text-gray-400 hover:text-white transition-colors"
          onclick={clearAll}
        >
          Clear all
        </button>
      </div>

      <div class="space-y-2 max-h-64 overflow-y-auto">
        {#each files as preview (preview.id)}
          <div
            class="flex items-center gap-3 p-3 rounded-lg bg-gray-800 border
						       {preview.error ? 'border-red-500/50' : 'border-gray-700'}"
          >
            <div class="p-2 rounded-lg bg-gray-700">
              <FileAudio class="w-5 h-5 text-gray-400" />
            </div>

            <div class="flex-1 min-w-0">
              <p class="text-sm font-medium text-white truncate">
                {preview.file.name}
              </p>
              <div class="flex items-center gap-2 text-xs text-gray-400">
                <span>{formatFileSize(preview.file.size)}</span>
                {#if preview.duration}
                  <span class="text-gray-600">|</span>
                  <span>{formatDuration(preview.duration)}</span>
                {/if}
                {#if preview.error}
                  <span class="text-red-400">{preview.error}</span>
                {/if}
              </div>

              {#if preview.uploading}
                <div class="mt-2">
                  <ProgressBar value={preview.progress} size="sm" />
                </div>
              {/if}
            </div>

            {#if !isUploading}
              <button
                type="button"
                class="p-1 text-gray-400 hover:text-white rounded transition-colors"
                onclick={() => removeFile(preview.id)}
                aria-label="Remove file"
              >
                <X class="w-4 h-4" />
              </button>
            {/if}
          </div>
        {/each}
      </div>
    </div>

    <!-- Upload Button -->
    {#if onupload}
      <Button
        variant="primary"
        size="lg"
        class="w-full"
        disabled={!canUpload}
        loading={isUploading}
        onclick={startUpload}
      >
        {#snippet icon()}
          <Upload class="w-5 h-5" />
        {/snippet}
        Upload {files.filter((f) => !f.error).length} file{files.filter(
          (f) => !f.error,
        ).length === 1
          ? ""
          : "s"}
      </Button>
    {/if}
  {/if}
</div>
