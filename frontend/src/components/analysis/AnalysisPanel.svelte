<script lang="ts">
  import {
    Users,
    AudioWaveform,
    Calendar,
    Wand2,
    Loader2,
  } from "lucide-svelte";
  import ModelSelector from "./ModelSelector.svelte";
  import Button from "$components/common/Button.svelte";
  import ProgressBar from "$components/common/ProgressBar.svelte";
  import {
    startDiarization,
    startTranscription,
    startEventDetection,
    startFullAnalysis,
    type AnalysisOptions,
  } from "$lib/api/analysis";
  import { tasksStore } from "$lib/stores/tasks";
  import { TaskStatus, type Task } from "$lib/types/task";

  interface Props {
    collectionId: string;
    onAnalysisComplete?: () => void;
  }

  let { collectionId, onAnalysisComplete }: Props = $props();

  let selectedAnalysis = $state<
    "diarization" | "transcription" | "events" | "full"
  >("full");
  let selectedModel = $state("");
  let isRunning = $state(false);
  let currentTask = $state<Task | null>(null);
  let error = $state<string | null>(null);

  // Options
  let numSpeakers = $state<number | undefined>(undefined);
  let language = $state("");
  let detectLanguage = $state(true);

  const analysisTypes = [
    {
      id: "full",
      label: "Full Analysis",
      icon: Wand2,
      description: "Run all analyses",
    },
    {
      id: "diarization",
      label: "Speaker Diarization",
      icon: Users,
      description: "Identify speakers",
    },
    {
      id: "transcription",
      label: "Transcription",
      icon: AudioWaveform,
      description: "Speech to text",
    },
    {
      id: "events",
      label: "Event Detection",
      icon: Calendar,
      description: "Detect audio events",
    },
  ] as const;

  async function runAnalysis() {
    if (isRunning) return;

    isRunning = true;
    error = null;

    const options: AnalysisOptions = {
      numSpeakers: numSpeakers || undefined,
      language: language || undefined,
      detectLanguage,
    };

    try {
      let response;

      switch (selectedAnalysis) {
        case "diarization":
          response = await startDiarization(collectionId, options);
          break;
        case "transcription":
          response = await startTranscription(collectionId, options);
          break;
        case "events":
          response = await startEventDetection(collectionId, options);
          break;
        case "full":
        default:
          const task = await startFullAnalysis(collectionId, options);
          tasksStore.addTask(task);
          tasksStore.startPolling(task.id, handleTaskUpdate);
          currentTask = task;
          return;
      }

      if (response.taskId) {
        await tasksStore.fetchTask(response.taskId);
        tasksStore.startPolling(response.taskId, handleTaskUpdate);
        currentTask = tasksStore.getTask(response.taskId) || null;
      }
    } catch (err) {
      error = err instanceof Error ? err.message : "Analysis failed";
      isRunning = false;
    }
  }

  function handleTaskUpdate(task: Task) {
    currentTask = task;

    if (task.status === TaskStatus.COMPLETED) {
      isRunning = false;
      onAnalysisComplete?.();
    } else if (task.status === TaskStatus.FAILED) {
      isRunning = false;
      error = task.error?.message || "Analysis failed";
    }
  }

  function cancelAnalysis() {
    if (currentTask) {
      tasksStore.stopPolling(currentTask.id);
    }
    isRunning = false;
    currentTask = null;
  }
</script>

<div class="space-y-6">
  <!-- Analysis Type Selection -->
  <div>
    <h3 class="text-sm font-medium text-gray-300 mb-3">Analysis Type</h3>
    <div class="grid grid-cols-2 gap-2">
      {#each analysisTypes as type}
        <button
          type="button"
          class="flex items-start gap-3 p-3 rounded-lg border transition-colors text-left
					       {selectedAnalysis === type.id
            ? 'border-primary-500 bg-primary-500/10'
            : 'border-gray-700 hover:border-gray-600 bg-gray-800/50'}"
          onclick={() => (selectedAnalysis = type.id)}
          disabled={isRunning}
        >
          <svelte:component
            this={type.icon}
            class="w-5 h-5 {selectedAnalysis === type.id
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

  <!-- Model Selection -->
  {#if selectedAnalysis !== "full"}
    <div>
      <h3 class="text-sm font-medium text-gray-300 mb-3">Model</h3>
      <ModelSelector
        type={selectedAnalysis === "events"
          ? "event_detection"
          : selectedAnalysis}
        bind:value={selectedModel}
      />
    </div>
  {/if}

  <!-- Options -->
  <div>
    <h3 class="text-sm font-medium text-gray-300 mb-3">Options</h3>
    <div class="space-y-4">
      {#if selectedAnalysis === "diarization" || selectedAnalysis === "full"}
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
      {/if}

      {#if selectedAnalysis === "transcription" || selectedAnalysis === "full"}
        <div>
          <label class="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              bind:checked={detectLanguage}
              class="w-4 h-4 rounded border-gray-600 bg-gray-700 text-primary-500 focus:ring-primary-500 focus:ring-offset-gray-900"
              disabled={isRunning}
            />
            <span class="text-sm text-gray-300">Auto-detect language</span>
          </label>
        </div>

        {#if !detectLanguage}
          <div>
            <label class="block text-sm text-gray-400 mb-1" for="language">
              Language Code
            </label>
            <input
              id="language"
              type="text"
              placeholder="e.g., en, es, fr"
              bind:value={language}
              class="input"
              disabled={isRunning}
            />
          </div>
        {/if}
      {/if}
    </div>
  </div>

  <!-- Progress -->
  {#if currentTask && isRunning}
    <div class="p-4 bg-gray-800 rounded-lg">
      <div class="flex items-center justify-between mb-2">
        <span class="text-sm font-medium text-white">
          {currentTask.message || "Processing..."}
        </span>
        <span class="text-sm text-gray-400">{currentTask.progress}%</span>
      </div>
      <ProgressBar value={currentTask.progress} />
    </div>
  {/if}

  <!-- Error -->
  {#if error}
    <div class="p-4 bg-red-500/10 border border-red-500/50 rounded-lg">
      <p class="text-sm text-red-400">{error}</p>
    </div>
  {/if}

  <!-- Actions -->
  <div class="flex gap-3">
    {#if isRunning}
      <Button variant="secondary" onclick={cancelAnalysis}>Cancel</Button>
    {:else}
      <Button variant="primary" onclick={runAnalysis} class="flex-1">
        {#snippet icon()}
          <Wand2 class="w-4 h-4" />
        {/snippet}
        Run Analysis
      </Button>
    {/if}
  </div>
</div>
