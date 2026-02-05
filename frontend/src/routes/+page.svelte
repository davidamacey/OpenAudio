<script lang="ts">
  import { goto } from "$app/navigation";
  import { onMount } from "svelte";
  import {
    AudioLines,
    ArrowRight,
    Upload,
    Users,
    Calendar,
    FileAudio,
  } from "lucide-svelte";
  import FileDropzone from "$components/upload/FileDropzone.svelte";
  import Button from "$components/common/Button.svelte";
  import { collectionsStore } from "$lib/stores/collections";
  import { uploadFilesWithNewCollection } from "$lib/api/collections";
  import { formatDuration, getRelativeTime } from "$lib/utils/time";
  import { toast } from "$components/common/Toast.svelte";

  let isUploading = $state(false);

  onMount(() => {
    collectionsStore.loadCollections(1, 5);
  });

  async function handleUpload(files: File[]) {
    if (files.length === 0) return;

    isUploading = true;

    try {
      const name =
        files.length === 1
          ? files[0].name.replace(/\.[^/.]+$/, "")
          : `Collection ${new Date().toLocaleDateString()}`;

      const collection = await uploadFilesWithNewCollection(
        files,
        name,
        (fileIndex, progress) => {
          // Could update progress UI here
        },
      );

      toast.success(
        "Upload complete",
        `Created collection "${collection.name}"`,
      );
      goto(`/collections/${collection.id}`);
    } catch (error) {
      toast.error(
        "Upload failed",
        error instanceof Error ? error.message : "Unknown error",
      );
    } finally {
      isUploading = false;
    }
  }

  const features = [
    {
      icon: Users,
      title: "Speaker Diarization",
      description:
        "Automatically identify and label different speakers across multiple recordings",
    },
    {
      icon: Calendar,
      title: "Event Detection",
      description:
        "Detect audio events like applause, music, silence using YAMNet",
    },
    {
      icon: FileAudio,
      title: "Multi-Track Alignment",
      description:
        "Synchronize multiple audio files with automatic or manual alignment",
    },
  ];
</script>

<svelte:head>
  <title>OpenAudio - Multi-track Audio Analysis</title>
</svelte:head>

<div class="container mx-auto px-4 py-12">
  <!-- Hero Section -->
  <div class="text-center mb-16">
    <div
      class="inline-flex items-center gap-2 px-4 py-2 bg-primary-500/10 border border-primary-500/30 rounded-full text-primary-400 text-sm mb-6"
    >
      <AudioLines class="w-4 h-4" />
      <span>Open Source Audio Analysis Platform</span>
    </div>

    <h1 class="text-4xl md:text-5xl font-bold text-white mb-6">
      Analyze Multi-Track Audio with
      <span class="text-gradient">AI-Powered Tools</span>
    </h1>

    <p class="text-xl text-gray-400 max-w-2xl mx-auto mb-8">
      Upload multiple audio files, identify speakers across recordings, detect
      events, and synchronize tracks with powerful analysis tools.
    </p>
  </div>

  <!-- Upload Section -->
  <div class="max-w-2xl mx-auto mb-16">
    <div class="card p-6">
      <h2 class="text-lg font-semibold text-white mb-4">Get Started</h2>
      <FileDropzone onupload={handleUpload} disabled={isUploading} />
    </div>
  </div>

  <!-- Features Grid -->
  <div class="grid md:grid-cols-3 gap-6 mb-16">
    {#each features as feature}
      <div class="card p-6">
        <div class="p-3 bg-primary-500/10 rounded-lg w-fit mb-4">
          <svelte:component
            this={feature.icon}
            class="w-6 h-6 text-primary-400"
          />
        </div>
        <h3 class="text-lg font-semibold text-white mb-2">{feature.title}</h3>
        <p class="text-gray-400 text-sm">{feature.description}</p>
      </div>
    {/each}
  </div>

  <!-- Recent Collections -->
  {#if collectionsStore.collections.length > 0}
    <div class="card p-6">
      <div class="flex items-center justify-between mb-6">
        <h2 class="text-lg font-semibold text-white">Recent Collections</h2>
        <Button href="/collections" variant="ghost" size="sm">
          View all
          {#snippet icon()}
            <ArrowRight class="w-4 h-4" />
          {/snippet}
        </Button>
      </div>

      <div class="space-y-3">
        {#each collectionsStore.collections as collection (collection.id)}
          <a
            href="/collections/{collection.id}"
            class="flex items-center gap-4 p-4 rounded-lg bg-gray-800/50 hover:bg-gray-800 transition-colors"
          >
            <div class="p-2 bg-gray-700 rounded-lg">
              <FileAudio class="w-5 h-5 text-gray-400" />
            </div>

            <div class="flex-1 min-w-0">
              <p class="font-medium text-white truncate">{collection.name}</p>
              <div class="flex items-center gap-3 text-xs text-gray-400 mt-1">
                <span
                  >{collection.files.length} file{collection.files.length === 1
                    ? ""
                    : "s"}</span
                >
                {#if collection.files.length > 0}
                  <span class="text-gray-600">|</span>
                  <span
                    >{formatDuration(
                      Math.max(...collection.files.map((f) => f.duration)),
                    )}</span
                  >
                {/if}
              </div>
            </div>

            <div class="text-xs text-gray-500">
              {getRelativeTime(collection.updatedAt)}
            </div>

            <ArrowRight class="w-4 h-4 text-gray-500" />
          </a>
        {/each}
      </div>
    </div>
  {/if}
</div>
