<script lang="ts">
  import { onMount } from "svelte";
  import { ChevronDown, Check, Info } from "lucide-svelte";
  import {
    getAvailableModels,
    type AnalysisModel,
    type AnalysisModelType,
  } from "$lib/api/analysis";

  interface Props {
    type?: AnalysisModelType;
    value?: string;
    onchange?: (modelId: string) => void;
  }

  let { type, value = $bindable(""), onchange }: Props = $props();

  let models = $state<AnalysisModel[]>([]);
  let isLoading = $state(true);
  let isOpen = $state(false);
  let error = $state<string | null>(null);

  const filteredModels = $derived(
    type ? models.filter((m) => m.type === type) : models,
  );

  const selectedModel = $derived(models.find((m) => m.id === value));

  onMount(async () => {
    try {
      models = await getAvailableModels();
      if (!value && filteredModels.length > 0) {
        const defaultModel =
          filteredModels.find((m) => m.isDefault) || filteredModels[0];
        value = defaultModel.id;
        onchange?.(defaultModel.id);
      }
    } catch (err) {
      error = err instanceof Error ? err.message : "Failed to load models";
    } finally {
      isLoading = false;
    }
  });

  function selectModel(modelId: string) {
    value = modelId;
    isOpen = false;
    onchange?.(modelId);
  }

  function getTypeLabel(modelType: AnalysisModelType): string {
    const labels: Record<AnalysisModelType, string> = {
      diarization: "Diarization",
      transcription: "Transcription",
      event_detection: "Event Detection",
      alignment: "Alignment",
    };
    return labels[modelType];
  }
</script>

<div class="relative">
  <button
    type="button"
    class="flex items-center justify-between w-full px-4 py-2.5 bg-gray-800 border border-gray-700 rounded-lg text-left transition-colors hover:border-gray-600 focus:outline-none focus:border-primary-500 focus:ring-2 focus:ring-primary-500/20"
    onclick={() => (isOpen = !isOpen)}
    disabled={isLoading}
  >
    {#if isLoading}
      <span class="text-gray-400">Loading models...</span>
    {:else if selectedModel}
      <div class="flex-1 min-w-0">
        <p class="text-sm font-medium text-white truncate">
          {selectedModel.name}
        </p>
        <p class="text-xs text-gray-400 truncate">
          {selectedModel.description}
        </p>
      </div>
    {:else}
      <span class="text-gray-400">Select a model</span>
    {/if}

    <ChevronDown
      class="w-5 h-5 text-gray-400 ml-2 transition-transform {isOpen
        ? 'rotate-180'
        : ''}"
    />
  </button>

  {#if isOpen && !isLoading}
    <div
      class="absolute top-full left-0 right-0 mt-1 py-1 bg-gray-800 border border-gray-700 rounded-lg shadow-xl z-20 max-h-64 overflow-y-auto"
    >
      {#each filteredModels as model (model.id)}
        <button
          type="button"
          class="flex items-start gap-3 w-full px-4 py-3 text-left hover:bg-gray-700/50 transition-colors"
          onclick={() => selectModel(model.id)}
        >
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2">
              <p class="text-sm font-medium text-white">{model.name}</p>
              {#if model.isDefault}
                <span
                  class="px-1.5 py-0.5 text-[10px] font-medium bg-primary-500/20 text-primary-400 rounded"
                >
                  Default
                </span>
              {/if}
            </div>
            <p class="text-xs text-gray-400 mt-0.5">{model.description}</p>
            <div class="flex flex-wrap gap-1 mt-1.5">
              <span
                class="px-1.5 py-0.5 text-[10px] bg-gray-700 text-gray-300 rounded"
              >
                {getTypeLabel(model.type)}
              </span>
              <span
                class="px-1.5 py-0.5 text-[10px] bg-gray-700 text-gray-300 rounded"
              >
                v{model.version}
              </span>
            </div>
          </div>

          {#if value === model.id}
            <Check class="w-5 h-5 text-primary-500 flex-shrink-0" />
          {/if}
        </button>
      {/each}

      {#if filteredModels.length === 0}
        <div class="px-4 py-3 text-sm text-gray-400 text-center">
          No models available
        </div>
      {/if}
    </div>
  {/if}

  {#if error}
    <div class="flex items-center gap-2 mt-2 text-sm text-red-400">
      <Info class="w-4 h-4" />
      <span>{error}</span>
    </div>
  {/if}
</div>

<svelte:window
  onclick={(e) => {
    if (isOpen && !(e.target as Element)?.closest(".relative")) {
      isOpen = false;
    }
  }}
/>
