import type {
  SeparationResult,
  SeparationTrackState,
} from "$lib/types/separation";

interface PendingPrompt {
  taskId: string;
  textPrompt: string;
  fileId: string;
}

function createSeparationsStore() {
  let tracks = $state<Map<string, SeparationTrackState>>(new Map());
  let pendingPrompts = $state<Map<string, PendingPrompt>>(new Map());

  const trackList = $derived(Array.from(tracks.values()));
  const hasTracks = $derived(tracks.size > 0);
  const pendingList = $derived(Array.from(pendingPrompts.values()));

  function tracksForFile(fileId: string): SeparationTrackState[] {
    return Array.from(tracks.values()).filter(
      (t) => t.result.fileId === fileId,
    );
  }

  function pendingForFile(fileId: string): PendingPrompt[] {
    return Array.from(pendingPrompts.values()).filter(
      (p) => p.fileId === fileId,
    );
  }

  function addResult(result: SeparationResult) {
    if (tracks.has(result.taskId)) return;
    tracks.set(result.taskId, {
      result,
      activeMode: "extracted",
      volume: 1,
      muted: false,
      solo: false,
      isReady: false,
    });
    tracks = new Map(tracks);
    // Remove from pending if it was there
    if (pendingPrompts.has(result.taskId)) {
      pendingPrompts.delete(result.taskId);
      pendingPrompts = new Map(pendingPrompts);
    }
  }

  function addPending(taskId: string, textPrompt: string, fileId: string) {
    pendingPrompts.set(taskId, { taskId, textPrompt, fileId });
    pendingPrompts = new Map(pendingPrompts);
  }

  function removePending(taskId: string) {
    pendingPrompts.delete(taskId);
    pendingPrompts = new Map(pendingPrompts);
  }

  function setMode(taskId: string, mode: "extracted" | "residual") {
    const track = tracks.get(taskId);
    if (track) {
      tracks.set(taskId, { ...track, activeMode: mode });
      tracks = new Map(tracks);
    }
  }

  function toggleMute(taskId: string) {
    const track = tracks.get(taskId);
    if (track) {
      tracks.set(taskId, { ...track, muted: !track.muted });
      tracks = new Map(tracks);
    }
  }

  function toggleSolo(taskId: string) {
    const track = tracks.get(taskId);
    if (track) {
      tracks.set(taskId, { ...track, solo: !track.solo });
      tracks = new Map(tracks);
    }
  }

  function setVolume(taskId: string, volume: number) {
    const track = tracks.get(taskId);
    if (track) {
      tracks.set(taskId, {
        ...track,
        volume: Math.max(0, Math.min(1, volume)),
      });
      tracks = new Map(tracks);
    }
  }

  function setReady(taskId: string, ready: boolean) {
    const track = tracks.get(taskId);
    if (track) {
      tracks.set(taskId, { ...track, isReady: ready });
      tracks = new Map(tracks);
    }
  }

  function removeTrack(taskId: string) {
    tracks.delete(taskId);
    tracks = new Map(tracks);
  }

  function reset() {
    tracks = new Map();
    pendingPrompts = new Map();
  }

  return {
    get trackList() {
      return trackList;
    },
    get hasTracks() {
      return hasTracks;
    },
    get pendingList() {
      return pendingList;
    },
    tracksForFile,
    pendingForFile,
    addResult,
    addPending,
    removePending,
    setMode,
    toggleMute,
    toggleSolo,
    setVolume,
    setReady,
    removeTrack,
    reset,
  };
}

export const separationsStore = createSeparationsStore();
