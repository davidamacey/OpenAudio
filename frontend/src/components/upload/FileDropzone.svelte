<script lang="ts">
  import { Upload, FileAudio, Film, X, Loader2 } from "lucide-svelte";
  import { formatFileSize, formatDuration } from "$lib/utils/time";
  import Button from "$components/common/Button.svelte";
  import ProgressBar from "$components/common/ProgressBar.svelte";
  import {
    isVideoFile,
    audioExtractionService,
  } from "$lib/services/audioExtraction";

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
    maxSize = 2 * 1024 * 1024 * 1024,
    maxFiles = 20,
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
    extracting: boolean;
    extractionMessage?: string;
    originalSize?: number;
  }

  let files = $state<FilePreview[]>([]);
  let isDragOver = $state(false);
  let isUploading = $state(false);
  let inputElement: HTMLInputElement;

  const totalSize = $derived(files.reduce((sum, f) => sum + f.file.size, 0));
  const hasErrors = $derived(files.some((f) => f.error));
  const isExtracting = $derived(files.some((f) => f.extracting));
  const canUpload = $derived(
    files.length > 0 && !hasErrors && !isUploading && !isExtracting,
  );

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
        id: (typeof crypto !== "undefined" && crypto.randomUUID)
          ? crypto.randomUUID()
          : `${Date.now()}-${Math.random().toString(36).slice(2)}`,
        progress: 0,
        uploading: false,
        extracting: false,
      };

      if (file.size > maxSize) {
        preview.error = `File too large (max ${formatFileSize(maxSize)})`;
      } else if (
        !file.type.startsWith("audio/") &&
        !isVideoFile(file)
      ) {
        preview.error = "Invalid file type (audio or video files only)";
      }

      validFiles.push(preview);
    }

    files = [...files, ...validFiles];

    // Auto-extract audio from video files
    for (const preview of validFiles) {
      if (!preview.error && isVideoFile(preview.file)) {
        extractAudioFromVideo(preview);
      } else if (!preview.error && preview.file.type.startsWith("audio/")) {
        loadAudioDuration(preview);
      }
    }
  }

  /**
   * Extract audio from a video file using ffmpeg.wasm.
   * Replaces the video File with the extracted audio File in the preview.
   */
  async function extractAudioFromVideo(preview: FilePreview) {
    if (!audioExtractionService.isSupported()) {
      // If extraction is not supported, allow the raw file through
      return;
    }

    preview.extracting = true;
    preview.extractionMessage = "Loading extractor...";

    try {
      const result = await audioExtractionService.extractAudio(
        preview.file,
        (p) => {
          preview.extractionMessage = p.message;
          preview.progress = p.percent;
        },
      );

      // Replace the video file with the extracted audio
      preview.originalSize = preview.file.size;
      preview.file = new File([result.blob], result.filename, {
        type: result.mimeType,
      });
      preview.extractionMessage = `Extracted (${formatFileSize(result.originalSize)} -> ${formatFileSize(result.extractedSize)})`;
      preview.progress = 0;

      // Load duration of extracted audio
      loadAudioDuration(preview);
    } catch (err) {
      preview.error =
        err instanceof Error
          ? `Extraction failed: ${err.message}`
          : "Audio extraction failed";
    } finally {
      preview.extracting = false;
    }

    // Notify parent of updated file list
    onfiles?.(files.filter((f) => !f.error && !f.extracting).map((f) => f.file));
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
    onfiles?.(files.filter((f) => !f.error && !f.extracting).map((f) => f.file));
  }

  function clearAll() {
    files = [];
    onfiles?.([]);
  }

  async function startUpload() {
    if (!onupload || !canUpload) return;

    isUploading = true;
    const validFiles = files
      .filter((f) => !f.error && !f.extracting)
      .map((f) => f.file);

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
      <p class="text-xs text-gray-500 mt-1">
        Video files are automatically converted to audio before upload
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
              {#if preview.originalSize}
                <Film class="w-5 h-5 text-purple-400" />
              {:else}
                <FileAudio class="w-5 h-5 text-gray-400" />
              {/if}
            </div>

            <div class="flex-1 min-w-0">
              <p class="text-sm font-medium text-white truncate">
                {preview.file.name}
              </p>
              <div class="flex items-center gap-2 text-xs text-gray-400 flex-wrap">
                <span>{formatFileSize(preview.file.size)}</span>
                {#if preview.duration}
                  <span class="text-gray-600">|</span>
                  <span>{formatDuration(preview.duration)}</span>
                {/if}
                {#if preview.extractionMessage && !preview.error}
                  <span class="text-primary-400">{preview.extractionMessage}</span>
                {/if}
                {#if preview.error}
                  <span class="text-red-400">{preview.error}</span>
                {/if}
              </div>

              {#if preview.uploading || preview.extracting}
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
        {#if isExtracting}
          Extracting audio...
        {:else}
          Upload {files.filter((f) => !f.error).length} file{files.filter(
            (f) => !f.error,
          ).length === 1
            ? ""
            : "s"}
        {/if}
      </Button>
    {/if}
  {/if}
</div>
