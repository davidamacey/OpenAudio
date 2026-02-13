<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import {
    CheckCircle2,
    Loader2,
    AlertCircle,
    Clock,
    ChevronDown,
    ChevronUp,
    RefreshCw,
  } from "lucide-svelte";
  import { getProcessingStatus } from "$lib/api/files";

  interface Props {
    fileIds: string[];
    oncomplete?: () => void;
    ontaskcomplete?: () => void;
    onprogress?: (overallProgress: number) => void;
  }

  let { fileIds, oncomplete, ontaskcomplete, onprogress }: Props = $props();

  interface TaskInfo {
    id: string;
    type: string;
    type_label: string;
    status: string;
    progress: number;
    model: string;
    result_summary: string | null;
    error: string | null;
    message: string | null;
    text_prompt: string | null;
    created_at: string | null;
    started_at: string | null;
    completed_at: string | null;
  }

  interface FileStatus {
    pipelineStatus: string;
    overallProgress: number;
    totalTasks: number;
    completedTasks: number;
    failedTasks: number;
    hasErrors: boolean;
    tasks: TaskInfo[];
  }

  let fileStatuses = $state<Map<string, FileStatus>>(new Map());
  let pollInterval: ReturnType<typeof setInterval> | null = null;
  let hasCalledComplete = $state(false);
  let wasProcessing = $state(false);
  let expanded = $state(false);
  let pollError = $state<string | null>(null);
  let pollErrorCount = $state(0);
  let previousCompletedIds = $state<Set<string>>(new Set());

  const allTasks = $derived(
    Array.from(fileStatuses.values()).flatMap((s) => s.tasks),
  );

  const allComplete = $derived(
    fileIds.length > 0 &&
      fileStatuses.size > 0 &&
      Array.from(fileStatuses.values()).every(
        (s) =>
          s.pipelineStatus === "completed" || s.pipelineStatus === "idle",
      ),
  );

  const anyProcessing = $derived(
    Array.from(fileStatuses.values()).some(
      (s) => s.pipelineStatus === "processing",
    ),
  );

  const anyErrors = $derived(
    Array.from(fileStatuses.values()).some((s) => s.hasErrors),
  );

  const overallProgress = $derived(() => {
    const statuses = Array.from(fileStatuses.values());
    if (statuses.length === 0) return 0;
    const total = statuses.reduce((sum, s) => sum + s.overallProgress, 0);
    return Math.round(total / statuses.length);
  });

  const completedCount = $derived(
    Array.from(fileStatuses.values()).reduce(
      (sum, s) => sum + s.completedTasks,
      0,
    ),
  );

  const totalCount = $derived(
    Array.from(fileStatuses.values()).reduce(
      (sum, s) => sum + s.totalTasks,
      0,
    ),
  );

  // Track processing state and auto-expand while processing
  $effect(() => {
    if (anyProcessing) {
      wasProcessing = true;
      expanded = true;
      pollError = null;
      pollErrorCount = 0;
    }
  });

  // Notify parent of progress
  $effect(() => {
    onprogress?.(overallProgress());
  });

  onMount(() => {
    pollStatus();
    // Poll faster while processing, slower when idle
    pollInterval = setInterval(pollStatus, 2000);
  });

  onDestroy(() => {
    if (pollInterval) clearInterval(pollInterval);
  });

  // Fire completion callback
  $effect(() => {
    if (
      allComplete &&
      fileStatuses.size > 0 &&
      !hasCalledComplete &&
      wasProcessing
    ) {
      hasCalledComplete = true;
      // Small delay to ensure DB is fully updated
      setTimeout(() => {
        oncomplete?.();
      }, 500);
    }
  });

  async function pollStatus() {
    let anySuccess = false;
    for (const fileId of fileIds) {
      try {
        const status = await getProcessingStatus(fileId);
        fileStatuses.set(fileId, {
          pipelineStatus: status.pipeline_status,
          overallProgress: status.overall_progress,
          totalTasks: status.total_tasks ?? status.tasks?.length ?? 0,
          completedTasks: status.completed_tasks ?? 0,
          failedTasks: status.failed_tasks ?? 0,
          hasErrors: status.has_errors ?? false,
          tasks: (status.tasks || []).map(
            (t: Record<string, unknown>) => ({
              id: String(t.id ?? ""),
              type: String(t.type ?? ""),
              type_label: String(t.type_label ?? t.type ?? ""),
              status: String(t.status ?? "pending"),
              progress: Number(t.progress ?? 0),
              model: String(t.model ?? ""),
              result_summary: t.result_summary
                ? String(t.result_summary)
                : null,
              error: t.error ? String(t.error) : null,
              message: t.message ? String(t.message) : null,
              text_prompt: t.text_prompt ? String(t.text_prompt) : null,
              created_at: t.created_at ? String(t.created_at) : null,
              started_at: t.started_at ? String(t.started_at) : null,
              completed_at: t.completed_at
                ? String(t.completed_at)
                : null,
            }),
          ),
        });
        fileStatuses = new Map(fileStatuses);
        anySuccess = true;
      } catch (err) {
        pollErrorCount++;
        if (pollErrorCount >= 3) {
          pollError = "Unable to reach server. Retrying...";
        }
      }
    }

    if (anySuccess) {
      pollError = null;
      pollErrorCount = 0;

      // Check for newly completed tasks and notify parent
      const currentCompletedIds = new Set(
        allTasks
          .filter((t) => t.status === "completed")
          .map((t) => t.id),
      );
      const hasNewCompletions = [...currentCompletedIds].some(
        (id) => !previousCompletedIds.has(id),
      );
      if (hasNewCompletions && previousCompletedIds.size > 0) {
        // Only fire after the first poll (previousCompletedIds populated)
        ontaskcomplete?.();
      }
      previousCompletedIds = currentCompletedIds;
    }

    // Stop polling once everything is done
    if (allComplete && wasProcessing && pollInterval) {
      clearInterval(pollInterval);
      pollInterval = null;
    }
  }

  function getStatusIcon(status: string) {
    switch (status) {
      case "completed":
        return CheckCircle2;
      case "failed":
        return AlertCircle;
      case "processing":
      case "running":
        return Loader2;
      default:
        return Clock;
    }
  }

  function getStatusColor(status: string) {
    switch (status) {
      case "completed":
        return "text-green-400";
      case "failed":
        return "text-red-400";
      case "processing":
      case "running":
        return "text-amber-400";
      default:
        return "text-gray-500";
    }
  }

  function getStatusBg(status: string) {
    switch (status) {
      case "completed":
        return "bg-green-500/10 border-green-500/20";
      case "failed":
        return "bg-red-500/10 border-red-500/20";
      case "processing":
      case "running":
        return "bg-amber-500/10 border-amber-500/20";
      default:
        return "bg-gray-500/10 border-gray-500/20";
    }
  }
</script>

{#if allTasks.length > 0}
  <div class="border-t border-gray-700 bg-gray-800/60">
    <!-- Summary Bar (always visible) -->
    <button
      type="button"
      class="w-full flex items-center justify-between px-4 py-1.5 hover:bg-gray-800/80 transition-colors"
      onclick={() => (expanded = !expanded)}
    >
      <div class="flex items-center gap-3">
        {#if anyProcessing}
          <Loader2 class="w-4 h-4 text-amber-400 animate-spin" />
          <span class="text-sm font-medium text-gray-200">
            Processing audio...
          </span>
        {:else if anyErrors}
          <AlertCircle class="w-4 h-4 text-red-400" />
          <span class="text-sm font-medium text-gray-200">
            Processing complete with errors
          </span>
        {:else if allComplete && wasProcessing}
          <CheckCircle2 class="w-4 h-4 text-green-400" />
          <span class="text-sm font-medium text-gray-200">
            All analysis complete
          </span>
        {:else}
          <Clock class="w-4 h-4 text-gray-500" />
          <span class="text-sm font-medium text-gray-400">
            Analysis status
          </span>
        {/if}

        <span class="text-xs text-gray-500">
          {completedCount}/{totalCount} tasks
        </span>

        {#if anyProcessing}
          <span class="text-xs text-amber-400 font-mono">
            {overallProgress()}%
          </span>
        {/if}
      </div>

      <div class="flex items-center gap-2">
        <!-- Mini task pills (collapsed view) -->
        {#if !expanded}
          <div class="flex gap-1">
            {#each allTasks.slice(0, 6) as task}
              {@const Icon = getStatusIcon(task.status)}
              <div
                class="w-5 h-5 rounded flex items-center justify-center {getStatusBg(task.status)} border"
                title="{task.type_label}: {task.status}"
              >
                <Icon
                  class="w-3 h-3 {getStatusColor(task.status)} {task.status === 'processing' ? 'animate-spin' : ''}"
                />
              </div>
            {/each}
          </div>
        {/if}

        {#if expanded}
          <ChevronUp class="w-4 h-4 text-gray-500" />
        {:else}
          <ChevronDown class="w-4 h-4 text-gray-500" />
        {/if}
      </div>
    </button>

    <!-- Overall Progress Bar -->
    {#if anyProcessing}
      <div class="px-4 pb-1">
        <div class="h-1 bg-gray-700 rounded-full overflow-hidden">
          <div
            class="h-full bg-gradient-to-r from-amber-500 to-amber-400 transition-all duration-500 ease-out rounded-full"
            style="width: {overallProgress()}%"
          ></div>
        </div>
      </div>
    {/if}

    <!-- Expanded Task Details -->
    {#if expanded}
      <div class="px-4 pb-1.5 space-y-0.5 max-h-36 overflow-y-auto">
        {#each allTasks as task (task.id)}
          {@const Icon = getStatusIcon(task.status)}
          <div
            class="flex items-center gap-2 px-2.5 py-1.5 rounded {getStatusBg(task.status)} border"
          >
            <Icon
              class="w-3.5 h-3.5 flex-shrink-0 {getStatusColor(task.status)} {task.status === 'processing' ? 'animate-spin' : ''}"
            />
            <div class="flex flex-col min-w-0">
              <div class="flex items-center gap-1.5">
                <span class="text-xs font-medium text-gray-200 truncate">
                  {task.type_label}
                </span>
                {#if task.model}
                  <span class="text-[10px] px-1 rounded bg-gray-700/50 text-gray-400">
                    {task.model}
                  </span>
                {/if}
              </div>
              {#if task.text_prompt && (task.status === "processing" || task.status === "pending")}
                <span class="text-[10px] text-teal-400/80 truncate">
                  Separating: "{task.text_prompt}"
                </span>
              {/if}
            </div>

            {#if task.status === "processing" && task.progress > 0}
              <div class="flex flex-col items-end gap-0.5 ml-auto">
                <div class="flex items-center gap-1 w-24">
                  <div class="flex-1 h-1 bg-gray-700 rounded-full overflow-hidden">
                    <div
                      class="h-full bg-amber-500 transition-all duration-300 rounded-full"
                      style="width: {task.progress}%"
                    ></div>
                  </div>
                  <span class="text-[10px] text-amber-400 font-mono">{Math.round(task.progress)}%</span>
                </div>
                {#if task.message}
                  <span class="text-[10px] text-gray-500 truncate max-w-[200px]">
                    {task.message}
                  </span>
                {/if}
              </div>
            {:else if task.status === "processing"}
              <span class="text-[10px] text-gray-500 ml-auto">Working...</span>
            {:else if task.status === "completed" && task.result_summary}
              <span class="text-[10px] text-green-400/80 ml-auto truncate max-w-[200px]">
                {task.result_summary}
              </span>
            {:else if task.status === "failed" && task.error}
              <span class="text-[10px] text-red-400/80 ml-auto truncate max-w-[200px]" title={task.error}>
                {task.error}
              </span>
            {:else if task.status === "pending"}
              <span class="text-[10px] text-gray-500 ml-auto">Queued</span>
            {/if}
          </div>
        {/each}

        {#if pollError}
          <div
            class="flex items-center gap-2 px-3 py-2 rounded-lg bg-yellow-500/10 border border-yellow-500/20"
          >
            <RefreshCw class="w-3 h-3 text-yellow-400 animate-spin" />
            <span class="text-xs text-yellow-400">{pollError}</span>
          </div>
        {/if}
      </div>
    {/if}
  </div>
{/if}
