export interface SeparationResult {
  taskId: string;
  fileId: string;
  textPrompt: string;
  model: string;
  stems: string[];
  streamUrls: { extracted: string; residual: string };
  audioDuration: number | null;
  completedAt: string | null;
}

export interface SeparationTrackState {
  result: SeparationResult;
  activeMode: "extracted" | "residual";
  volume: number;
  muted: boolean;
  solo: boolean;
  isReady: boolean;
}
