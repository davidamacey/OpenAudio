<script lang="ts">
  import {
    Users,
    AudioWaveform,
    Calendar,
    Wand2,
    Loader2,
    Activity,
    Heart,
    Scissors,
    CheckCircle2,
    AlertCircle,
  } from "lucide-svelte";
  import ModelSelector from "./ModelSelector.svelte";
  import Button from "$components/common/Button.svelte";
  import {
    startDiarization,
    startEventDetection,
    startVad,
    startEmotionDetection,
    startSeparation,
    startFullAnalysis,
    startCollectionAnalysis,
    type AnalysisOptions,
  } from "$lib/api/analysis";
  import { settingsStore } from "$lib/stores/settings.svelte";

  import type { AudioFile } from "$lib/types/collection";

  interface Props {
    collectionId: string;
    files?: AudioFile[];
    mode?: "file" | "collection";
    onAnalysisComplete?: () => void;
  }

  let { collectionId, files = [], mode = "collection", onAnalysisComplete }: Props = $props();

  let selectedAnalysis = $state<
    "diarization" | "events" | "vad" | "emotion" | "separation" | "full"
  >("full");
  let selectedModel = $state("");
  let isRunning = $state(false);
  let error = $state<string | null>(null);
  let successMessage = $state<string | null>(null);

  // Options
  let numSpeakers = $state<number | undefined>(undefined);

  // Separation options
  let separationModel = $state<"demucs" | "sam_audio">("sam_audio");
  let textPrompt = $state("");
  let selectedFileId = $state<string>("");

  const fileIds = $derived(files.map((f) => f.id));

  const analysisTypes = [
    {
      id: "full" as const,
      label: "Full Analysis",
      icon: Wand2,
      description: "Run all analyses on all files",
    },
    {
      id: "diarization" as const,
      label: "Speaker Diarization",
      icon: Users,
      description: "Identify who speaks when",
    },
    {
      id: "events" as const,
      label: "Event Detection",
      icon: Calendar,
      description: "Detect audio events (YAMNet/BEATs)",
    },
    {
      id: "vad" as const,
      label: "Voice Activity",
      icon: Activity,
      description: "Speech vs silence detection",
    },
    {
      id: "emotion" as const,
      label: "Emotion Detection",
      icon: Heart,
      description: "Detect emotions in speech",
    },
    {
      id: "separation" as const,
      label: "Source Separation",
      icon: Scissors,
      description: "SAM Audio / Demucs",
    },
  ];

  async function runAnalysis() {
    if (isRunning || files.length === 0) return;

    isRunning = true;
    error = null;
    successMessage = null;

    try {
      if (selectedAnalysis === "full") {
        const options: AnalysisOptions = {
          numSpeakers: numSpeakers || undefined,
        };

        if (mode === "file") {
          // Single-file mode: dispatch individual per-file tasks
          const types = ["vad", "events", "diarization", "emotion"] as const;
          let totalTasks = 0;
          const errors: string[] = [];

          for (const type of types) {
            const result = await startCollectionAnalysis(fileIds, type, options);
            totalTasks += result.taskCount;
            errors.push(...result.errors);
          }

          if (errors.length > 0) {
            error = `${errors.length} task(s) failed: ${errors[0]}`;
          }
          successMessage = `Full analysis started (${totalTasks} tasks queued)`;
        } else {
          const response = await startFullAnalysis(collectionId, options);
          successMessage = `${response.message} (${response.task_ids.length} tasks queued)`;
        }
      } else if (selectedAnalysis === "separation") {
        if (!selectedFileId) {
          error = "Please select a file to separate";
          isRunning = false;
          return;
        }
        await startSeparation(
          selectedFileId,
          separationModel,
          separationModel === "sam_audio" ? textPrompt : undefined,
        );
        successMessage = "Source separation task submitted";
      } else {
        // Individual analysis type across all files in collection
        const options: AnalysisOptions = {
          numSpeakers: numSpeakers || undefined,
          model:
            selectedAnalysis === "events"
              ? (selectedModel || settingsStore.analysisModels.eventDetection.model)
              : undefined,
        };
        const result = await startCollectionAnalysis(
          fileIds,
          selectedAnalysis,
          options,
        );

        if (result.errors.length > 0) {
          error = `${result.errors.length} file(s) failed: ${result.errors[0]}`;
        }
        if (result.taskCount > 0) {
          successMessage = `${result.taskCount} task(s) submitted for ${files.length} file(s)`;
        }
      }
    } catch (err) {
      error = err instanceof Error ? err.message : "Analysis failed to start";
    } finally {
      isRunning = false;
    }
  }

  // Clear success message after a delay
  $effect(() => {
    if (successMessage) {
      const timer = setTimeout(() => {
        successMessage = null;
      }, 8000);
      return () => clearTimeout(timer);
    }
  });
</script>

<div class="space-y-6">
  <!-- Analysis Type Selection -->
  <div>
    <h3 class="text-sm font-medium text-gray-300 mb-3">Analysis Type</h3>
    <div class="grid grid-cols-2 gap-2">
      {#each analysisTypes as type}
        {@const Icon = type.icon}
        <button
          type="button"
          class="flex items-start gap-3 p-3 rounded-lg border transition-colors text-left
                 {selectedAnalysis === type.id
            ? 'border-primary-500 bg-primary-500/10'
            : 'border-gray-700 hover:border-gray-600 bg-gray-800/50'}"
          onclick={() => {
            selectedAnalysis = type.id;
            error = null;
            successMessage = null;
          }}
          disabled={isRunning}
        >
          <Icon
            class="w-5 h-5 flex-shrink-0 mt-0.5 {selectedAnalysis === type.id
              ? 'text-primary-400'
              : 'text-gray-400'}"
          />
          <div>
            <p
              class="text-sm font-medium {selectedAnalysis === type.id
                ? 'text-white'
                : 'text-gray-300'}"
            >
              {type.label}
            </p>
            <p class="text-xs text-gray-500">{type.description}</p>
          </div>
        </button>
      {/each}
    </div>
  </div>

  <!-- Model Selection (only for event detection with selectable models) -->
  {#if selectedAnalysis === "events"}
    <div>
      <h3 class="text-sm font-medium text-gray-300 mb-3">Model</h3>
      <ModelSelector
        type="event_detection"
        bind:value={selectedModel}
      />
    </div>
  {/if}

  <!-- Options -->
  <div>
    {#if selectedAnalysis === "diarization" || selectedAnalysis === "full"}
      <h3 class="text-sm font-medium text-gray-300 mb-3">Options</h3>
      <div class="space-y-4">
        <div>
          <label class="block text-sm text-gray-400 mb-1" for="numSpeakers">
            Number of Speakers (optional)
          </label>
          <input
            id="numSpeakers"
            type="number"
            min="1"
            max="20"
            placeholder="Auto-detect"
            bind:value={numSpeakers}
            class="input"
            disabled={isRunning}
          />
        </div>
      </div>
    {/if}

    {#if selectedAnalysis === "separation"}
      <h3 class="text-sm font-medium text-gray-300 mb-3">Separation Options</h3>
      <div class="space-y-4">
        <div>
          <label class="block text-sm text-gray-400 mb-1" for="fileSelect">
            Select File
          </label>
          <select
            id="fileSelect"
            bind:value={selectedFileId}
            class="input"
            disabled={isRunning}
          >
            <option value="">Choose a file...</option>
            {#each files as file}
              <option value={file.id}>{file.originalFilename}</option>
            {/each}
          </select>
        </div>

        <div>
          <label class="block text-sm text-gray-400 mb-1" for="sepModel">
            Model
          </label>
          <select
            id="sepModel"
            bind:value={separationModel}
            class="input"
            disabled={isRunning}
          >
            <option value="sam_audio">SAM Audio (text-guided)</option>
            <option value="demucs">Demucs (stems)</option>
          </select>
        </div>

        {#if separationModel === "sam_audio"}
          <div>
            <label class="block text-sm text-gray-400 mb-1" for="textPrompt">
              Text Prompt (what to extract)
            </label>
            <input
              id="textPrompt"
              type="text"
              placeholder="e.g., 'violin', 'drums', 'speech'"
              bind:value={textPrompt}
              class="input"
              disabled={isRunning}
            />
            <p class="text-xs text-gray-500 mt-1">
              Describe the audio source you want to isolate
            </p>
          </div>
        {/if}
      </div>
    {/if}
  </div>

  <!-- Success Message -->
  {#if successMessage}
    <div class="flex items-start gap-3 p-4 bg-green-500/10 border border-green-500/30 rounded-lg">
      <CheckCircle2 class="w-5 h-5 text-green-400 flex-shrink-0 mt-0.5" />
      <div>
        <p class="text-sm text-green-300 font-medium">{successMessage}</p>
        <p class="text-xs text-green-400/70 mt-1">
          Track progress in the status bar below the waveform.
        </p>
      </div>
    </div>
  {/if}

  <!-- Error -->
  {#if error}
    <div class="flex items-start gap-3 p-4 bg-red-500/10 border border-red-500/30 rounded-lg">
      <AlertCircle class="w-5 h-5 text-red-400 flex-shrink-0 mt-0.5" />
      <p class="text-sm text-red-400">{error}</p>
    </div>
  {/if}

  <!-- File Count Info -->
  {#if files.length > 0 && selectedAnalysis !== "separation"}
    <p class="text-xs text-gray-500">
      Will process {files.length} file{files.length !== 1 ? "s" : ""} in this collection.
    </p>
  {/if}

  <!-- Actions -->
  <div class="flex gap-3">
    <Button
      variant="primary"
      onclick={runAnalysis}
      class="flex-1"
      disabled={isRunning || files.length === 0}
    >
      {#snippet icon()}
        {#if isRunning}
          <Loader2 class="w-4 h-4 animate-spin" />
        {:else}
          <Wand2 class="w-4 h-4" />
        {/if}
      {/snippet}
      {#if isRunning}
        Submitting...
      {:else if files.length === 0}
        No Files to Analyze
      {:else}
        Run Analysis
      {/if}
    </Button>
  </div>
</div>
