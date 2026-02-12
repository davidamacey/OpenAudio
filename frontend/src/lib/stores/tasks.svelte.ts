import { get } from "$lib/api/client";
import { TaskStatus, isTaskComplete, type Task } from "$lib/types/task";

interface TasksState {
  tasks: Map<string, Task>;
  pollingIds: Set<string>;
}

const POLL_INTERVAL = 2000;

function createTasksStore() {
  let state = $state<TasksState>({
    tasks: new Map(),
    pollingIds: new Set(),
  });

  let pollingIntervals: Map<string, ReturnType<typeof setInterval>> = new Map();
  let taskCallbacks: Map<string, ((task: Task) => void)[]> = new Map();

  const tasks = $derived(Array.from(state.tasks.values()));
  const activeTasks = $derived(tasks.filter((t) => !isTaskComplete(t)));
  const completedTasks = $derived(tasks.filter((t) => isTaskComplete(t)));
  const hasActiveTasks = $derived(activeTasks.length > 0);

  function getTask(taskId: string): Task | undefined {
    return state.tasks.get(taskId);
  }

  async function fetchTask(taskId: string): Promise<Task> {
    const task = await get<Task>(`/tasks/${taskId}`);
    state.tasks.set(taskId, task);
    return task;
  }

  function addTask(task: Task) {
    state.tasks.set(task.id, task);
  }

  function updateTask(taskId: string, updates: Partial<Task>) {
    const task = state.tasks.get(taskId);
    if (task) {
      state.tasks.set(taskId, { ...task, ...updates });
    }
  }

  function removeTask(taskId: string) {
    stopPolling(taskId);
    state.tasks.delete(taskId);
    taskCallbacks.delete(taskId);
  }

  function startPolling(taskId: string, onUpdate?: (task: Task) => void) {
    if (state.pollingIds.has(taskId)) return;

    state.pollingIds.add(taskId);

    if (onUpdate) {
      const callbacks = taskCallbacks.get(taskId) || [];
      callbacks.push(onUpdate);
      taskCallbacks.set(taskId, callbacks);
    }

    const interval = setInterval(async () => {
      try {
        const task = await fetchTask(taskId);

        const callbacks = taskCallbacks.get(taskId) || [];
        callbacks.forEach((cb) => cb(task));

        if (isTaskComplete(task)) {
          stopPolling(taskId);
        }
      } catch (error) {
        console.error(`Failed to poll task ${taskId}:`, error);
        stopPolling(taskId);
      }
    }, POLL_INTERVAL);

    pollingIntervals.set(taskId, interval);

    fetchTask(taskId);
  }

  function stopPolling(taskId: string) {
    state.pollingIds.delete(taskId);

    const interval = pollingIntervals.get(taskId);
    if (interval) {
      clearInterval(interval);
      pollingIntervals.delete(taskId);
    }
  }

  function stopAllPolling() {
    pollingIntervals.forEach((interval) => clearInterval(interval));
    pollingIntervals.clear();
    state.pollingIds.clear();
  }

  async function waitForTask(taskId: string): Promise<Task> {
    return new Promise((resolve, reject) => {
      const checkTask = async () => {
        try {
          const task = await fetchTask(taskId);
          if (isTaskComplete(task)) {
            if (task.status === TaskStatus.COMPLETED) {
              resolve(task);
            } else {
              reject(new Error(task.error?.message || "Task failed"));
            }
          } else {
            setTimeout(checkTask, POLL_INTERVAL);
          }
        } catch (error) {
          reject(error);
        }
      };
      checkTask();
    });
  }

  function clearCompleted() {
    completedTasks.forEach((task) => {
      state.tasks.delete(task.id);
    });
  }

  function reset() {
    stopAllPolling();
    state.tasks.clear();
    taskCallbacks.clear();
  }

  return {
    get tasks() {
      return tasks;
    },
    get activeTasks() {
      return activeTasks;
    },
    get completedTasks() {
      return completedTasks;
    },
    get hasActiveTasks() {
      return hasActiveTasks;
    },
    getTask,
    fetchTask,
    addTask,
    updateTask,
    removeTask,
    startPolling,
    stopPolling,
    stopAllPolling,
    waitForTask,
    clearCompleted,
    reset,
  };
}

export const tasksStore = createTasksStore();
