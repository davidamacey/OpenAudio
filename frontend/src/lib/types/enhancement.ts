export interface EnhancementResult {
  taskId: string;
  fileId: string;
  noiseReduction: number;
  streamUrls: { original: string; enhanced: string };
  completedAt: string | null;
}

export interface EnhancementTrackState {
  result: EnhancementResult;
  activeMode: "original" | "enhanced";
  volume: number;
  muted: boolean;
  solo: boolean;
  isReady: boolean;
}
