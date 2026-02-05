export enum TaskStatus {
  PENDING = "pending",
  QUEUED = "queued",
  PROCESSING = "processing",
  COMPLETED = "completed",
  FAILED = "failed",
  CANCELLED = "cancelled",
}

export interface Task {
  id: string;
  type: TaskType;
  status: TaskStatus;
  progress: number;
  message?: string;
  result?: TaskResult;
  error?: TaskError;
  createdAt: string;
  startedAt?: string;
  completedAt?: string;
}

export type TaskType =
  | "upload"
  | "analysis"
  | "diarization"
  | "transcription"
  | "event_detection"
  | "alignment"
  | "export";

export interface TaskResult {
  outputPath?: string;
  outputUrl?: string;
  data?: Record<string, unknown>;
}

export interface TaskError {
  code: string;
  message: string;
  details?: string;
}

export interface TaskProgress {
  taskId: string;
  status: TaskStatus;
  progress: number;
  message?: string;
  eta?: number;
}

export interface TaskCreateRequest {
  type: TaskType;
  collectionId: string;
  params?: Record<string, unknown>;
}

export interface TaskListResponse {
  tasks: Task[];
  total: number;
  page: number;
  pageSize: number;
}

export function isTaskComplete(task: Task): boolean {
  return (
    task.status === TaskStatus.COMPLETED ||
    task.status === TaskStatus.FAILED ||
    task.status === TaskStatus.CANCELLED
  );
}

export function isTaskActive(task: Task): boolean {
  return (
    task.status === TaskStatus.PENDING ||
    task.status === TaskStatus.QUEUED ||
    task.status === TaskStatus.PROCESSING
  );
}

export function getTaskStatusColor(status: TaskStatus): string {
  switch (status) {
    case TaskStatus.PENDING:
    case TaskStatus.QUEUED:
      return "text-gray-400";
    case TaskStatus.PROCESSING:
      return "text-blue-400";
    case TaskStatus.COMPLETED:
      return "text-green-400";
    case TaskStatus.FAILED:
      return "text-red-400";
    case TaskStatus.CANCELLED:
      return "text-yellow-400";
    default:
      return "text-gray-400";
  }
}
