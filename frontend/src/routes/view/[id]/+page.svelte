<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import {
    ArrowLeft,
    Upload,
    Download,
    Users,
    Calendar,
    Wand2,
    Play,
    FileAudio,
  } from "lucide-svelte";
  import { formatDuration as formatTime } from "$lib/utils/time";
  import MultiTrackEditor from "$components/waveform/MultiTrackEditor.svelte";
  import SpeakerList from "$components/speakers/SpeakerList.svelte";
  import UnifiedTimeline from "$components/timeline/UnifiedTimeline.svelte";
  import AnalysisPanel from "$components/analysis/AnalysisPanel.svelte";
  import ExportDialog from "$components/export/ExportDialog.svelte";
  import FileDropzone from "$components/upload/FileDropzone.svelte";
  import ProcessingStatus from "$components/common/ProcessingStatus.svelte";
  import SearchRow from "$components/timeline/SearchRow.svelte";
  import SeparationTrack from "$components/waveform/SeparationTrack.svelte";
  import EnhanceTrack from "$components/waveform/EnhanceTrack.svelte";
  import Button from "$components/common/Button.svelte";
  import Modal from "$components/common/Modal.svelte";
  import { timelineStore } from "$lib/stores/timeline.svelte";
  import { collectionsStore } from "$lib/stores/collections.svelte";
  import { playbackStore } from "$lib/stores/playback.svelte";
  import { separationsStore } from "$lib/stores/separations.svelte";
  import { enhancementsStore } from "$lib/stores/enhancements.svelte";
  import {
    uploadFileToCollection,
    updateTrackAlignments,
  } from "$lib/api/collections";
  import { getFileWithAnalysis } from "$lib/api/files";
  import {
    getSeparationResults,
    deleteSeparationResult,
    getEnhancementResults,
    deleteEnhancementResult,
    startEnhancement,
    startSeparation,
    startDiarization,
    startEventDetection,
    startVad,
    startEmotionDetection,
  } from "$lib/api/analysis";
  import { getSpeakerColor } from "$lib/types/speaker";
  import { post } from "$lib/api/client";
  import { toast } from "$components/common/Toast.svelte";
  import type { Collection, TrackAlignment } from "$lib/types/collection";
  import type { ViewPageData } from "./+page";

  interface Props {
    data: ViewPageData;
  }

  let { data }: Props = $props();

  let collection = $state<Collection>(data.collection);
  let mode = $state<"file" | "collection">(data.mode);

  // Sync with page data when navigating to a different view
  $effect(() => {
    // Access data.collection and data.mode to establish reactivity
    const newCollection = data.collection;
    const newMode = data.mode;
    collection = newCollection;
    mode = newMode;
  });

  let activePanel = $state<"speakers" | "events" | "analysis" | null>("analysis");
  let uploadModalOpen = $state(false);
  let exportDialogOpen = $state(false);
  let pixelsPerSecond = $state(100);

  const isSingleFile = $derived(mode === "file");
  const hasSpeakers = $derived(collection?.speakers?.length > 0);
  const hasEvents = $derived(collection?.events?.length > 0);
  const hasVadData = $derived(
    collection?.vadSegments && collection.vadSegments.length > 0,
  );
  const hasEmotionData = $derived(
    collection?.emotionSegments && collection.emotionSegments.length > 0,
  );
  const hasAnyAnalysis = $derived(hasSpeakers || hasEvents || hasVadData || hasEmotionData);
  const hasTranscript = $derived(
    collection?.analysis?.transcript &&
      collection.analysis.transcript.length > 0,
  );
  const maxDuration = $derived(
    collection?.files?.length > 0
      ? Math.max(...collection.files.map((f) => f.duration), 0)
      : 0,
  );
  const fileIds = $derived(collection?.files?.map((f) => f.id) ?? []);

  // In multi-track mode, collapse all timeline rows by default once analysis loads
  $effect(() => {
    if (collection.files.length > 1 && hasAnyAnalysis) {
      timelineStore.collapseAll(["vad", "speakers", "events", "emotion"]);
    }
  });

  // Search results
  interface SearchMatch {
    file_id: string;
    chunk_index?: number;
    start: number;
    end: number;
    similarity?: number;
    label?: string;
    confidence?: number;
    model?: string;
  }
  interface SearchResults {
    query: string;
    audio_matches: SearchMatch[];
    events: SearchMatch[];
    separation?: { task_id: string; status: string; message: string };
  }
  let searchResults = $state<SearchResults | null>(null);

  let vadSegments = $derived(collection?.vadSegments ?? []);
  let emotionSegments = $derived(collection?.emotionSegments ?? []);

  async function refreshSeparationResults() {
    for (const file of collection.files) {
      try {
        const results = await getSeparationResults(file.id);
        for (const result of results) {
          separationsStore.addResult(result);
        }
      } catch {
        // ignore - file may not have any separation results
      }
    }
  }

  async function refreshEnhancementResults() {
    for (const file of collection.files) {
      try {
        const results = await getEnhancementResults(file.id);
        for (const result of results) {
          enhancementsStore.addResult(result);
        }
      } catch {
        // ignore - file may not have any enhancement results
      }
    }
  }

  async function handleRemoveEnhancement(taskId: string) {
    try {
      await deleteEnhancementResult(taskId);
      enhancementsStore.removeTrack(taskId);
      toast.success("Enhancement removed");
    } catch (err) {
      toast.error(
        "Failed to remove",
        err instanceof Error ? err.message : "Unknown error",
      );
    }
  }

  async function handleRemoveSeparation(taskId: string) {
    try {
      await deleteSeparationResult(taskId);
      separationsStore.removeTrack(taskId);
      toast.success("Separation removed");
    } catch (err) {
      toast.error(
        "Failed to remove",
        err instanceof Error ? err.message : "Unknown error",
      );
    }
  }

  const separationTracks = $derived(
    collection.files.flatMap((f) => separationsStore.tracksForFile(f.id)),
  );

  const enhancementTracks = $derived(
    collection.files.flatMap((f) => enhancementsStore.tracksForFile(f.id)),
  );

  onMount(() => {
    if (!isSingleFile) {
      collectionsStore.updateCurrent(collection);
    }
    refreshSeparationResults();
    refreshEnhancementResults();
  });

  onDestroy(() => {
    playbackStore.reset();
    separationsStore.reset();
    enhancementsStore.reset();
  });

  async function handleUpload(files: File[]) {
    if (isSingleFile) return;
    let duplicateCount = 0;
    let uploadedCount = 0;
    for (const file of files) {
      try {
        const result = await uploadFileToCollection(collection.id, file);
        if (result.isDuplicate) {
          duplicateCount++;
        } else {
          uploadedCount++;
        }
      } catch (err) {
        toast.error(
          "Upload failed",
          err instanceof Error ? err.message : "Unknown error",
        );
      }
    }
    await refreshCollection();
    uploadModalOpen = false;
    if (duplicateCount > 0 && uploadedCount === 0) {
      toast.error(
        "Duplicate detected",
        `${duplicateCount} file${duplicateCount > 1 ? "s" : ""} already exist${duplicateCount === 1 ? "s" : ""} in the library`,
      );
    } else if (duplicateCount > 0) {
      toast.success(
        "Files uploaded",
        `${uploadedCount} uploaded, ${duplicateCount} duplicate${duplicateCount > 1 ? "s" : ""} skipped`,
      );
    } else {
      toast.success("Files uploaded");
    }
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

    if (isSingleFile) {
      // In single-file mode, update locally without API call
      collection = { ...collection, alignments: updatedAlignments };
      return;
    }

    try {
      const updated = await updateTrackAlignments(
        collection.id,
        updatedAlignments,
      );
      collection = updated;
      collectionsStore.updateCurrent(updated);
    } catch {
      toast.error("Failed to update alignment");
    }
  }

  async function handleAnalysisComplete() {
    await refreshCollection();
    toast.success("Analysis complete");
  }

  async function handleSyncComplete() {
    await refreshCollection();
  }

  let separationPromptOpen = $state(false);
  let separationPromptFileId = $state<string>("");
  let separationPromptText = $state("");

  async function handleTrackAction(action: string, fileId: string) {
    switch (action) {
      case "enhance":
        try {
          await startEnhancement(fileId, 0.5);
          toast.success("Enhancement started", "Processing audio...");
        } catch (err) {
          toast.error(
            "Enhancement failed",
            err instanceof Error ? err.message : "Unknown error",
          );
        }
        break;
      case "separate":
        separationPromptFileId = fileId;
        separationPromptText = "";
        separationPromptOpen = true;
        break;
      case "analyze":
        try {
          await Promise.all([
            startDiarization(fileId),
            startEventDetection(fileId),
            startVad(fileId),
            startEmotionDetection(fileId),
          ]);
          toast.success("Analysis started", "Running full analysis on file...");
        } catch (err) {
          toast.error(
            "Analysis failed",
            err instanceof Error ? err.message : "Unknown error",
          );
        }
        break;
      case "export":
        exportDialogOpen = true;
        break;
    }
  }

  async function handleSeparationSubmit() {
    if (!separationPromptFileId) return;
    try {
      await startSeparation(
        separationPromptFileId,
        "sam_audio",
        separationPromptText || undefined,
      );
      toast.success("Separation started", "Processing audio...");
    } catch (err) {
      toast.error(
        "Separation failed",
        err instanceof Error ? err.message : "Unknown error",
      );
    }
    separationPromptOpen = false;
  }

  async function refreshCollection() {
    if (isSingleFile) {
      // Re-fetch file with full analysis data and rebuild pseudo-collection
      try {
        const file = await getFileWithAnalysis(collection.id);

        // Group segments by speaker
        const segsBySpeaker = new Map<string, Record<string, unknown>[]>();
        for (const seg of file.segments) {
          const spkId = String(seg.speakerId ?? seg.speaker_id ?? "");
          if (!spkId) continue;
          const list = segsBySpeaker.get(spkId) ?? [];
          list.push(seg);
          segsBySpeaker.set(spkId, list);
        }

        collection = {
          ...collection,
          name: file.name,
          files: [
            {
              id: file.id,
              filename: file.name,
              originalFilename: file.originalFilename,
              duration: file.duration ?? 0,
              sampleRate: file.sampleRate ?? 0,
              channels: file.channels ?? 1,
              format: file.fileFormat,
              size: file.fileSize,
              url: "",
              createdAt: file.createdAt,
              updatedAt: file.updatedAt,
            },
          ],
          speakers: file.speakers.map((s, idx) => {
            const spkId = String(s.id ?? "");
            const segs = segsBySpeaker.get(spkId) ?? [];
            return {
              speakerId: spkId,
              label: String(s.name ?? s.label ?? `Speaker ${idx + 1}`),
              color: getSpeakerColor(idx),
              segments: segs.map((seg) => ({
                id: String(seg.id ?? ""),
                speakerId: spkId,
                fileId: String(seg.fileId ?? seg.file_id ?? file.id),
                start: Number(seg.startTime ?? seg.start_time ?? seg.start ?? 0),
                end: Number(seg.endTime ?? seg.end_time ?? seg.end ?? 0),
                confidence: Number(seg.confidence ?? 0),
              })),
            };
          }),
          events: file.events.map((e) => ({
            id: String(e.id ?? ""),
            fileId: String(e.fileId ?? e.file_id ?? file.id),
            type: String(e.category ?? e.type ?? ""),
            label: String(e.label ?? ""),
            start: Number(e.startTime ?? e.start_time ?? e.start ?? 0),
            end: Number(e.endTime ?? e.end_time ?? e.end ?? 0),
            confidence: Number(e.confidence ?? 0),
            model: e.model ? String(e.model) : undefined,
          })),
          vadSegments: file.vadSegments.map((v) => ({
            id: String(v.id ?? ""),
            fileId: String(v.fileId ?? v.file_id ?? file.id),
            startTime: Number(v.startTime ?? v.start_time ?? 0),
            endTime: Number(v.endTime ?? v.end_time ?? 0),
            confidence: Number(v.confidence ?? 0),
            isSpeech: Boolean(v.isSpeech ?? v.is_speech ?? true),
          })),
          emotionSegments: file.emotionSegments.map((e) => ({
            id: String(e.id ?? ""),
            fileId: String(e.fileId ?? e.file_id ?? file.id),
            startTime: Number(e.startTime ?? e.start_time ?? 0),
            endTime: Number(e.endTime ?? e.end_time ?? 0),
            emotion: String(e.emotion ?? ""),
            confidence: Number(e.confidence ?? 0),
            scores: (e.scores as Record<string, number>) ?? undefined,
          })),
        };
      } catch {
        // ignore refresh errors
      }
      return;
    }

    await collectionsStore.loadCollection(collection.id);
    if (collectionsStore.currentCollection) {
      collection = collectionsStore.currentCollection;
    }
  }

  async function handleSearch(query: string, models: string[]) {
    try {
      const params = new URLSearchParams();
      // Send collection_id or file_id depending on view mode
      if (isSingleFile) {
        params.set("file_id", collection.id);
      } else {
        params.set("collection_id", collection.id);
      }
      params.set("query", query);
      for (const m of models) {
        params.append("models", m);
      }

      const response = await post<{
        query: string;
        models_used: string[];
        results: {
          audio_matches?: SearchMatch[];
          events?: SearchMatch[];
          separation?: { task_id: string; status: string; message: string };
        };
      }>(`/analysis/search?${params.toString()}`, undefined);

      const audioMatches = response.results.audio_matches ?? [];
      const eventMatches = response.results.events ?? [];
      const totalResults = audioMatches.length + eventMatches.length;

      searchResults = {
        query,
        audio_matches: audioMatches,
        events: eventMatches,
        separation: response.results.separation,
      };

      if (totalResults > 0) {
        toast.success("Search complete", `Found ${totalResults} result${totalResults === 1 ? "" : "s"}`);
      } else if (response.results.separation) {
        toast.success("Search submitted", `SAM Audio separation queued`);
      } else {
        toast.success("Search complete", `No results found`);
      }

      await refreshCollection();
    } catch (err) {
      toast.error("Search failed", err instanceof Error ? err.message : "Unknown error");
    }
  }

  async function handleProcessingComplete() {
    await refreshCollection();
    await refreshSeparationResults();
    await refreshEnhancementResults();
    toast.success("Processing complete", "All analysis tasks finished");
  }

  async function handleTaskComplete() {
    await refreshCollection();
    await refreshSeparationResults();
    await refreshEnhancementResults();
  }
</script>

<svelte:head>
  <title>{collection?.name || 'Viewer'} - OpenAudio</title>
</svelte:head>

{#if collection}
<div class="h-[calc(100vh-4rem)] flex flex-col">
  <!-- Header -->
  <div
    class="flex items-center justify-between px-4 py-3 border-b border-gray-800 bg-gray-900"
  >
    <div class="flex items-center gap-4">
      <Button href="/library" variant="ghost" size="sm">
        {#snippet icon()}
          <ArrowLeft class="w-4 h-4" />
        {/snippet}
        Library
      </Button>

      <div class="flex items-center gap-2 text-sm text-gray-400">
        {#if isSingleFile}
          <FileAudio class="w-4 h-4" />
        {/if}
        <span class="text-white font-medium">{collection.name}</span>
        {#if !isSingleFile}
          <span class="text-gray-500">({collection.fileCount} files)</span>
        {/if}
      </div>
    </div>

    <div class="flex items-center gap-2">
      {#if !isSingleFile}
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
      {/if}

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
        <div class="flex-1 overflow-hidden">
          <MultiTrackEditor
            {collection}
            {pixelsPerSecond}
            speakers={collection.speakers}
            events={collection.events}
            vadSegments={collection.vadSegments}
            emotionSegments={collection.emotionSegments}
            onalignmentchange={handleAlignmentChange}
            onzoomchange={(pps) => (pixelsPerSecond = pps)}
            onsynccomplete={handleSyncComplete}
            onactionmenu={handleTrackAction}
          >
            {#snippet children()}
              <!-- Analysis Timeline -->
              {#if hasAnyAnalysis}
                <div class="border-t border-gray-800">
                  <div
                    class="flex items-center justify-between px-4 py-1.5 bg-gray-800/30 sticky left-0"
                  >
                    <span class="text-xs font-medium text-gray-400 uppercase"
                      >Analysis Results</span
                    >
                    <div class="flex items-center gap-2">
                      <button
                        type="button"
                        class="text-xs text-gray-500 hover:text-gray-300 transition-colors"
                        onclick={() => timelineStore.expandAll()}
                      >
                        Expand All
                      </button>
                      <button
                        type="button"
                        class="text-xs text-gray-500 hover:text-gray-300 transition-colors"
                        onclick={() =>
                          timelineStore.collapseAll([
                            "vad",
                            "speakers",
                            "events",
                            "emotion",
                          ])}
                      >
                        Collapse All
                      </button>
                    </div>
                  </div>
                  <UnifiedTimeline
                    speakers={collection.speakers}
                    events={collection.events}
                    {vadSegments}
                    {emotionSegments}
                    {pixelsPerSecond}
                    duration={maxDuration}
                  />
                </div>
              {/if}

              <!-- Separation Tracks -->
              {#if separationTracks.length > 0}
                <div class="border-t border-gray-800">
                  <div
                    class="flex items-center justify-between px-4 py-1.5 bg-teal-900/10 sticky left-0"
                  >
                    <span class="text-xs font-medium text-teal-400 uppercase"
                      >Source Separation
                      <span class="text-gray-500 normal-case">({separationTracks.length})</span>
                    </span>
                  </div>
                  {#each separationTracks as track (track.result.taskId)}
                    {@const fileAlignment = collection.alignments?.find((a) => a.fileId === track.result.fileId)}
                    <SeparationTrack
                      {track}
                      {pixelsPerSecond}
                      offsetSeconds={fileAlignment?.offset ?? 0}
                      onremove={() => handleRemoveSeparation(track.result.taskId)}
                    />
                  {/each}
                </div>
              {/if}

              <!-- Enhancement Tracks -->
              {#if enhancementTracks.length > 0}
                <div class="border-t border-gray-800">
                  <div
                    class="flex items-center justify-between px-4 py-1.5 bg-amber-900/10 sticky left-0"
                  >
                    <span class="text-xs font-medium text-amber-400 uppercase"
                      >Enhanced Audio
                      <span class="text-gray-500 normal-case">({enhancementTracks.length})</span>
                    </span>
                  </div>
                  {#each enhancementTracks as track (track.result.taskId)}
                    {@const fileAlignment = collection.alignments?.find((a) => a.fileId === track.result.fileId)}
                    <EnhanceTrack
                      {track}
                      {pixelsPerSecond}
                      offsetSeconds={fileAlignment?.offset ?? 0}
                      onremove={() => handleRemoveEnhancement(track.result.taskId)}
                    />
                  {/each}
                </div>
              {/if}
            {/snippet}
          </MultiTrackEditor>
        </div>

        <!-- Search & Separation Row -->
        <SearchRow
          collectionId={collection.id}
          files={collection.files.map((f) => ({
            id: f.id,
            filename: f.originalFilename || f.filename,
          }))}
          defaultFileId={collection.files[0]?.id}
          onsearch={handleSearch}
        />

        <!-- Search Results -->
        {#if searchResults && (searchResults.audio_matches.length > 0 || searchResults.events.length > 0 || searchResults.separation)}
          <div class="border-t border-gray-700/50 bg-gray-800/20 max-h-48 overflow-y-auto">
            <div class="flex items-center justify-between px-4 py-1.5">
              <span class="text-xs font-medium text-gray-400">
                Search: "{searchResults.query}" &mdash;
                {searchResults.audio_matches.length + searchResults.events.length} result{searchResults.audio_matches.length + searchResults.events.length === 1 ? "" : "s"}
              </span>
              <button
                type="button"
                class="text-xs text-gray-500 hover:text-gray-300 transition-colors"
                onclick={() => (searchResults = null)}
              >
                Clear
              </button>
            </div>

            <div class="space-y-0.5 px-2 pb-2">
              {#each searchResults.audio_matches as match, i (i)}
                <button
                  type="button"
                  class="w-full flex items-center gap-3 px-2 py-1.5 bg-purple-500/10 hover:bg-purple-500/20
                         rounded text-left transition-colors group"
                  onclick={() => playbackStore.seek(match.start)}
                >
                  <Play class="w-3 h-3 text-purple-400 flex-shrink-0" />
                  <div class="flex-1 min-w-0">
                    <div class="flex items-center gap-2">
                      <span class="text-xs font-mono text-gray-300">
                        {formatTime(match.start)} - {formatTime(match.end)}
                      </span>
                      {#if match.similarity != null}
                        <span class="text-[10px] text-purple-400">
                          {(match.similarity * 100).toFixed(0)}% match
                        </span>
                      {/if}
                    </div>
                  </div>
                  <span class="text-[10px] text-gray-600">Audio</span>
                </button>
              {/each}

              {#each searchResults.events as match (match.file_id + '-' + match.start)}
                <button
                  type="button"
                  class="w-full flex items-center gap-3 px-2 py-1.5 bg-amber-500/10 hover:bg-amber-500/20
                         rounded text-left transition-colors group"
                  onclick={() => playbackStore.seek(match.start)}
                >
                  <Play class="w-3 h-3 text-amber-400 flex-shrink-0" />
                  <div class="flex-1 min-w-0">
                    <div class="flex items-center gap-2">
                      <span class="text-xs font-medium text-gray-300 truncate">{match.label}</span>
                      <span class="text-xs font-mono text-gray-500">
                        {formatTime(match.start)} - {formatTime(match.end)}
                      </span>
                      {#if match.confidence != null}
                        <span class="text-[10px] text-amber-400/70">
                          {(match.confidence * 100).toFixed(0)}%
                        </span>
                      {/if}
                    </div>
                  </div>
                  <span class="text-[10px] text-gray-600">{match.model ?? "BEATs"}</span>
                </button>
              {/each}

              {#if searchResults.separation}
                <div class="flex items-center gap-2 px-2 py-1.5 bg-teal-500/10 rounded text-xs text-teal-400">
                  <span>{searchResults.separation.message}</span>
                </div>
              {/if}
            </div>
          </div>
        {/if}

        <!-- Processing Status -->
        {#if fileIds.length > 0}
          <ProcessingStatus
            {fileIds}
            oncomplete={handleProcessingComplete}
            ontaskcomplete={handleTaskComplete}
          />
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
              Upload audio files to start analyzing.
            </p>
            {#if !isSingleFile}
              <Button onclick={() => (uploadModalOpen = true)}>
                {#snippet icon()}
                  <Upload class="w-4 h-4" />
                {/snippet}
                Upload Files
              </Button>
            {/if}
          </div>
        </div>
      {/if}
    </div>

    <!-- Side Panel -->
    <div class="w-96 border-l border-gray-800 flex flex-col bg-gray-900/50">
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
            {@const modelMap = collection.events.reduce((acc: Map<string, typeof collection.events>, e: (typeof collection.events)[0]) => {
              const model = e.model || "unknown";
              if (!acc.has(model)) acc.set(model, []);
              acc.get(model)!.push(e);
              return acc;
            }, new Map())}
            {@const modelNames: Record<string, string> = { yamnet: "YAMNet", beats: "BEATs", ast: "AST" }}
            <div class="space-y-4">
              <p class="text-xs text-gray-500">{collection.events.length} events detected</p>
              {#each [...modelMap.entries()] as [model, modelEvents]}
                <div>
                  <p class="text-[10px] font-medium text-gray-500 uppercase tracking-wider mb-2">
                    {modelNames[model] || model}
                    <span class="text-gray-600 normal-case">({modelEvents.length})</span>
                  </p>
                  <div class="space-y-1">
                    {#each [...modelEvents].sort((a, b) => a.start - b.start) as event (event.id)}
                      <button
                        type="button"
                        class="w-full flex items-center gap-3 p-2.5 bg-gray-800/50 hover:bg-gray-800 rounded-lg text-left transition-colors group"
                        onclick={() => playbackStore.seek(event.start)}
                        title="{event.label} — {modelNames[model] || model}"
                      >
                        <Play class="w-3.5 h-3.5 text-gray-500 group-hover:text-amber-400 flex-shrink-0 transition-colors" />
                        <div class="flex-1 min-w-0">
                          <p class="text-sm font-medium text-white truncate">{event.label}</p>
                          <div class="flex items-center gap-2 text-xs text-gray-400">
                            <span class="font-mono">{formatTime(event.start)} - {formatTime(event.end)}</span>
                            {#if event.confidence < 1}
                              <span class="text-gray-500">{Math.round(event.confidence * 100)}%</span>
                            {/if}
                          </div>
                        </div>
                      </button>
                    {/each}
                  </div>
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
            files={collection.files}
            speakers={collection.speakers}
            mode={isSingleFile ? "file" : "collection"}
            onAnalysisComplete={handleAnalysisComplete}
          />
        {/if}
      </div>
    </div>
  </div>
</div>

<!-- Upload Modal -->
{#if !isSingleFile}
  <Modal bind:open={uploadModalOpen} title="Add Files" size="lg">
    <FileDropzone onupload={handleUpload} />
  </Modal>
{/if}

<!-- Separation Prompt Modal -->
<Modal bind:open={separationPromptOpen} title="Source Separation" size="md">
  <div class="space-y-4">
    <p class="text-sm text-gray-400">
      Enter a text prompt describing the sound source to isolate (e.g., "vocals", "drums", "background noise").
      Leave empty for default separation.
    </p>
    <input
      type="text"
      class="w-full px-3 py-2 bg-gray-800 border border-gray-700 rounded-lg text-white text-sm
             placeholder-gray-500 focus:outline-none focus:border-primary-500"
      placeholder="e.g. vocals, drums, speech..."
      bind:value={separationPromptText}
      onkeydown={(e) => { if (e.key === "Enter") handleSeparationSubmit(); }}
    />
    <div class="flex justify-end gap-2">
      <Button variant="ghost" size="sm" onclick={() => (separationPromptOpen = false)}>
        Cancel
      </Button>
      <Button size="sm" onclick={handleSeparationSubmit}>
        Start Separation
      </Button>
    </div>
  </div>
</Modal>

<!-- Export Dialog -->
<ExportDialog
  bind:open={exportDialogOpen}
  collectionId={collection.id}
  collectionName={collection.name}
  files={collection.files}
  fileIds={collection.files?.map((f) => f.id) ?? []}
  speakerIds={collection.speakers?.map((s) => s.speakerId) ?? []}
  {hasSpeakers}
  {hasTranscript}
/>
{/if}
