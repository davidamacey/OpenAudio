<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import { goto } from "$app/navigation";
  import {
    ArrowLeft,
    Upload,
    Download,
    Settings,
    Users,
    Calendar,
    ChevronRight,
    Wand2,
  } from "lucide-svelte";
  import MultiTrackEditor from "$components/waveform/MultiTrackEditor.svelte";
  import SpeakerList from "$components/speakers/SpeakerList.svelte";
  import SpeakerTimeline from "$components/speakers/SpeakerTimeline.svelte";
  import EventTimeline from "$components/events/EventTimeline.svelte";
  import AnalysisPanel from "$components/analysis/AnalysisPanel.svelte";
  import ExportDialog from "$components/export/ExportDialog.svelte";
  import FileDropzone from "$components/upload/FileDropzone.svelte";
  import Button from "$components/common/Button.svelte";
  import Modal from "$components/common/Modal.svelte";
  import { collectionsStore } from "$lib/stores/collections";
  import { playbackStore } from "$lib/stores/playback";
  import {
    uploadFileToCollection,
    updateTrackAlignments,
  } from "$lib/api/collections";
  import { toast } from "$components/common/Toast.svelte";
  import type { Collection, TrackAlignment } from "$lib/types/collection";

  interface Props {
    data: { collection: Collection };
  }

  let { data }: Props = $props();

  let collection = $state(data.collection);
  let activePanel = $state<"speakers" | "events" | "analysis" | null>(
    "speakers",
  );
  let uploadModalOpen = $state(false);
  let exportDialogOpen = $state(false);

  const hasSpeakers = $derived(collection.speakers.length > 0);
  const hasEvents = $derived(collection.events.length > 0);
  const hasTranscript = $derived(
    collection.analysis?.transcript &&
      collection.analysis.transcript.length > 0,
  );
  const maxDuration = $derived(
    Math.max(...collection.files.map((f) => f.duration), 0),
  );

  onMount(() => {
    collectionsStore.updateCurrent(collection);
  });

  onDestroy(() => {
    playbackStore.reset();
  });

  async function handleUpload(files: File[]) {
    for (const file of files) {
      try {
        await uploadFileToCollection(collection.id, file);
      } catch (err) {
        toast.error(
          "Upload failed",
          err instanceof Error ? err.message : "Unknown error",
        );
      }
    }

    // Refresh collection
    await collectionsStore.loadCollection(collection.id);
    if (collectionsStore.currentCollection) {
      collection = collectionsStore.currentCollection;
    }

    uploadModalOpen = false;
    toast.success("Files uploaded");
  }

  async function handleAlignmentChange(
    fileId: string,
    changes: Partial<TrackAlignment>,
  ) {
    const currentAlignment = collection.alignments.find(
      (a) => a.fileId === fileId,
    );
    const newAlignment = {
      fileId,
      offset: currentAlignment?.offset ?? 0,
      gain: currentAlignment?.gain ?? 1,
      muted: currentAlignment?.muted ?? false,
      solo: currentAlignment?.solo ?? false,
      ...changes,
    };

    const updatedAlignments = collection.alignments.map((a) =>
      a.fileId === fileId ? newAlignment : a,
    );

    if (!currentAlignment) {
      updatedAlignments.push(newAlignment);
    }

    try {
      const updated = await updateTrackAlignments(
        collection.id,
        updatedAlignments,
      );
      collection = updated;
      collectionsStore.updateCurrent(updated);
    } catch (err) {
      toast.error("Failed to update alignment");
    }
  }

  async function handleAnalysisComplete() {
    await collectionsStore.loadCollection(collection.id);
    if (collectionsStore.currentCollection) {
      collection = collectionsStore.currentCollection;
    }
    toast.success("Analysis complete");
  }
</script>

<svelte:head>
  <title>{collection.name} - OpenAudio</title>
</svelte:head>

<div class="h-[calc(100vh-4rem)] flex flex-col">
  <!-- Header -->
  <div
    class="flex items-center justify-between px-4 py-3 border-b border-gray-800 bg-gray-900"
  >
    <div class="flex items-center gap-4">
      <Button href="/collections" variant="ghost" size="sm">
        {#snippet icon()}
          <ArrowLeft class="w-4 h-4" />
        {/snippet}
        Back
      </Button>

      <div class="flex items-center gap-2 text-sm text-gray-400">
        <span>Collections</span>
        <ChevronRight class="w-4 h-4" />
        <span class="text-white font-medium">{collection.name}</span>
      </div>
    </div>

    <div class="flex items-center gap-2">
      <Button
        variant="ghost"
        size="sm"
        onclick={() => (uploadModalOpen = true)}
      >
        {#snippet icon()}
          <Upload class="w-4 h-4" />
        {/snippet}
        Add Files
      </Button>

      <Button
        variant="ghost"
        size="sm"
        onclick={() => (exportDialogOpen = true)}
      >
        {#snippet icon()}
          <Download class="w-4 h-4" />
        {/snippet}
        Export
      </Button>
    </div>
  </div>

  <!-- Main Content -->
  <div class="flex-1 flex overflow-hidden">
    <!-- Waveform Editor -->
    <div class="flex-1 flex flex-col overflow-hidden">
      {#if collection.files.length > 0}
        <div class="flex-1 p-4 overflow-hidden">
          <MultiTrackEditor
            {collection}
            onalignmentchange={handleAlignmentChange}
          />
        </div>

        <!-- Speaker/Event Timeline -->
        {#if hasSpeakers || hasEvents}
          <div class="border-t border-gray-800 p-4 max-h-48 overflow-auto">
            {#if activePanel === "speakers" && hasSpeakers}
              <div class="overflow-x-auto">
                <SpeakerTimeline
                  speakers={collection.speakers}
                  files={collection.files}
                  duration={maxDuration}
                />
              </div>
            {:else if activePanel === "events" && hasEvents}
              <div class="overflow-x-auto">
                <EventTimeline
                  events={collection.events}
                  duration={maxDuration}
                />
              </div>
            {/if}
          </div>
        {/if}
      {:else}
        <!-- Empty State -->
        <div class="flex-1 flex items-center justify-center">
          <div class="text-center max-w-md">
            <div class="p-4 bg-gray-800 rounded-full w-fit mx-auto mb-4">
              <Upload class="w-8 h-8 text-gray-400" />
            </div>
            <h3 class="text-lg font-medium text-white mb-2">No audio files</h3>
            <p class="text-gray-400 mb-6">
              Upload audio files to start analyzing your collection.
            </p>
            <Button onclick={() => (uploadModalOpen = true)}>
              {#snippet icon()}
                <Upload class="w-4 h-4" />
              {/snippet}
              Upload Files
            </Button>
          </div>
        </div>
      {/if}
    </div>

    <!-- Side Panel -->
    <div class="w-80 border-l border-gray-800 flex flex-col bg-gray-900/50">
      <!-- Panel Tabs -->
      <div class="flex border-b border-gray-800">
        <button
          type="button"
          class="flex-1 flex items-center justify-center gap-2 px-4 py-3 text-sm font-medium transition-colors
					       {activePanel === 'speakers'
            ? 'text-white border-b-2 border-primary-500'
            : 'text-gray-400 hover:text-white'}"
          onclick={() => (activePanel = "speakers")}
        >
          <Users class="w-4 h-4" />
          Speakers
        </button>

        <button
          type="button"
          class="flex-1 flex items-center justify-center gap-2 px-4 py-3 text-sm font-medium transition-colors
					       {activePanel === 'events'
            ? 'text-white border-b-2 border-primary-500'
            : 'text-gray-400 hover:text-white'}"
          onclick={() => (activePanel = "events")}
        >
          <Calendar class="w-4 h-4" />
          Events
        </button>

        <button
          type="button"
          class="flex-1 flex items-center justify-center gap-2 px-4 py-3 text-sm font-medium transition-colors
					       {activePanel === 'analysis'
            ? 'text-white border-b-2 border-primary-500'
            : 'text-gray-400 hover:text-white'}"
          onclick={() => (activePanel = "analysis")}
        >
          <Wand2 class="w-4 h-4" />
          Analysis
        </button>
      </div>

      <!-- Panel Content -->
      <div class="flex-1 overflow-y-auto p-4">
        {#if activePanel === "speakers"}
          {#if hasSpeakers}
            <SpeakerList speakers={collection.speakers} />
          {:else}
            <div class="text-center py-8 text-gray-500">
              <Users class="w-8 h-8 mx-auto mb-2 opacity-50" />
              <p class="text-sm">No speakers detected</p>
              <p class="text-xs mt-1">Run analysis to identify speakers</p>
            </div>
          {/if}
        {:else if activePanel === "events"}
          {#if hasEvents}
            <div class="space-y-2">
              {#each collection.events as event (event.id)}
                <div class="p-3 bg-gray-800 rounded-lg">
                  <p class="text-sm font-medium text-white">{event.label}</p>
                  <p class="text-xs text-gray-400">{event.type}</p>
                </div>
              {/each}
            </div>
          {:else}
            <div class="text-center py-8 text-gray-500">
              <Calendar class="w-8 h-8 mx-auto mb-2 opacity-50" />
              <p class="text-sm">No events detected</p>
              <p class="text-xs mt-1">Run analysis to detect events</p>
            </div>
          {/if}
        {:else if activePanel === "analysis"}
          <AnalysisPanel
            collectionId={collection.id}
            onAnalysisComplete={handleAnalysisComplete}
          />
        {/if}
      </div>
    </div>
  </div>
</div>

<!-- Upload Modal -->
<Modal bind:open={uploadModalOpen} title="Add Files" size="lg">
  <FileDropzone onupload={handleUpload} />
</Modal>

<!-- Export Dialog -->
<ExportDialog
  bind:open={exportDialogOpen}
  collectionId={collection.id}
  collectionName={collection.name}
  {hasSpeakers}
  {hasTranscript}
/>
