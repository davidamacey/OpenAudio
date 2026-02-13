import type {
  EnhancementResult,
  EnhancementTrackState,
} from "$lib/types/enhancement";

interface PendingEnhancement {
  taskId: string;
  fileId: string;
}

function createEnhancementsStore() {
  let tracks = $state<Map<string, EnhancementTrackState>>(new Map());
  let pendingEnhancements = $state<Map<string, PendingEnhancement>>(new Map());

  const trackList = $derived(Array.from(tracks.values()));
  const hasTracks = $derived(tracks.size > 0);
  const pendingList = $derived(Array.from(pendingEnhancements.values()));

  function tracksForFile(fileId: string): EnhancementTrackState[] {
    return Array.from(tracks.values()).filter(
      (t) => t.result.fileId === fileId,
    );
  }

  function pendingForFile(fileId: string): PendingEnhancement[] {
    return Array.from(pendingEnhancements.values()).filter(
      (p) => p.fileId === fileId,
    );
  }

  function addResult(result: EnhancementResult) {
    if (tracks.has(result.taskId)) return;
    // Remove any existing track for the same file (one enhancement per file)
    for (const [key, existing] of tracks) {
      if (existing.result.fileId === result.fileId) {
        tracks.delete(key);
        break;
      }
    }
    tracks.set(result.taskId, {
      result,
      activeMode: "enhanced",
      volume: 1,
      muted: false,
      solo: false,
      isReady: false,
    });
    tracks = new Map(tracks);
    // Remove from pending if it was there
    if (pendingEnhancements.has(result.taskId)) {
      pendingEnhancements.delete(result.taskId);
      pendingEnhancements = new Map(pendingEnhancements);
    }
  }

  function addPending(taskId: string, fileId: string) {
    pendingEnhancements.set(taskId, { taskId, fileId });
    pendingEnhancements = new Map(pendingEnhancements);
  }

  function removePending(taskId: string) {
    pendingEnhancements.delete(taskId);
    pendingEnhancements = new Map(pendingEnhancements);
  }

  function setMode(taskId: string, mode: "original" | "enhanced") {
    const track = tracks.get(taskId);
    if (track) {
      track.activeMode = mode;
      tracks = new Map(tracks);
    }
  }

  function toggleMute(taskId: string) {
    const track = tracks.get(taskId);
    if (track) {
      track.muted = !track.muted;
      tracks = new Map(tracks);
    }
  }

  function toggleSolo(taskId: string) {
    const track = tracks.get(taskId);
    if (track) {
      track.solo = !track.solo;
      tracks = new Map(tracks);
    }
  }

  function setVolume(taskId: string, volume: number) {
    const track = tracks.get(taskId);
    if (track) {
      track.volume = Math.max(0, Math.min(1, volume));
      tracks = new Map(tracks);
    }
  }

  function setReady(taskId: string, ready: boolean) {
    const track = tracks.get(taskId);
    if (track) {
      track.isReady = ready;
      tracks = new Map(tracks);
    }
  }

  function removeTrack(taskId: string) {
    tracks.delete(taskId);
    tracks = new Map(tracks);
  }

  function reset() {
    tracks = new Map();
    pendingEnhancements = new Map();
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

export const enhancementsStore = createEnhancementsStore();
