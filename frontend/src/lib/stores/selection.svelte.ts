interface SelectionState {
  start: number | null;
  end: number | null;
  trackIds: string[];
  isSelecting: boolean;
}

function createSelectionStore() {
  let state = $state<SelectionState>({
    start: null,
    end: null,
    trackIds: [],
    isSelecting: false,
  });

  let selectedSpeakers = $state<Set<string>>(new Set());

  const start = $derived(state.start);
  const end = $derived(state.end);
  const trackIds = $derived(state.trackIds);
  const isSelecting = $derived(state.isSelecting);
  const hasSelection = $derived(state.start !== null && state.end !== null);
  const hasSpeakerSelection = $derived(selectedSpeakers.size > 0);
  const duration = $derived(
    state.start !== null && state.end !== null
      ? Math.abs(state.end - state.start)
      : 0,
  );

  const normalizedSelection = $derived(() => {
    if (state.start === null || state.end === null) return null;
    return {
      start: Math.min(state.start, state.end),
      end: Math.max(state.start, state.end),
      trackIds: state.trackIds,
    };
  });

  function startSelection(time: number, trackId?: string) {
    state.isSelecting = true;
    state.start = time;
    state.end = time;
    state.trackIds = trackId ? [trackId] : [];
  }

  function updateSelection(time: number, trackId?: string) {
    if (!state.isSelecting) return;

    state.end = time;
    if (trackId && !state.trackIds.includes(trackId)) {
      state.trackIds = [...state.trackIds, trackId];
    }
  }

  function endSelection() {
    state.isSelecting = false;

    if (state.start !== null && state.end !== null) {
      const temp = state.start;
      state.start = Math.min(temp, state.end);
      state.end = Math.max(temp, state.end);
    }
  }

  function setSelection(start: number, end: number, trackIds: string[] = []) {
    state.start = Math.min(start, end);
    state.end = Math.max(start, end);
    state.trackIds = trackIds;
    state.isSelecting = false;
  }

  function addTrack(trackId: string) {
    if (!state.trackIds.includes(trackId)) {
      state.trackIds = [...state.trackIds, trackId];
    }
  }

  function removeTrack(trackId: string) {
    state.trackIds = state.trackIds.filter((id) => id !== trackId);
  }

  function toggleTrack(trackId: string) {
    if (state.trackIds.includes(trackId)) {
      removeTrack(trackId);
    } else {
      addTrack(trackId);
    }
  }

  function selectAllTracks(trackIds: string[]) {
    state.trackIds = trackIds;
  }

  function toggleSpeaker(speakerId: string) {
    const next = new Set(selectedSpeakers);
    if (next.has(speakerId)) {
      next.delete(speakerId);
    } else {
      next.add(speakerId);
    }
    selectedSpeakers = next;
  }

  function clearSpeakers() {
    selectedSpeakers = new Set();
  }

  function clear() {
    state.start = null;
    state.end = null;
    state.trackIds = [];
    state.isSelecting = false;
    selectedSpeakers = new Set();
  }

  function expandToTime(time: number) {
    if (state.start === null) {
      state.start = time;
      state.end = time;
    } else if (state.end === null) {
      state.end = time;
    } else {
      if (time < state.start) {
        state.start = time;
      } else if (time > state.end) {
        state.end = time;
      }
    }
  }

  function nudge(delta: number) {
    if (state.start !== null && state.end !== null) {
      state.start = Math.max(0, state.start + delta);
      state.end = Math.max(0, state.end + delta);
    }
  }

  function resize(deltaStart: number, deltaEnd: number) {
    if (state.start !== null && state.end !== null) {
      const newStart = Math.max(0, state.start + deltaStart);
      const newEnd = Math.max(0, state.end + deltaEnd);
      if (newStart < newEnd) {
        state.start = newStart;
        state.end = newEnd;
      }
    }
  }

  return {
    get start() {
      return start;
    },
    get end() {
      return end;
    },
    get trackIds() {
      return trackIds;
    },
    get isSelecting() {
      return isSelecting;
    },
    get hasSelection() {
      return hasSelection;
    },
    get hasSpeakerSelection() {
      return hasSpeakerSelection;
    },
    get selectedSpeakers() {
      return selectedSpeakers;
    },
    get duration() {
      return duration;
    },
    get normalizedSelection() {
      return normalizedSelection;
    },
    startSelection,
    updateSelection,
    endSelection,
    setSelection,
    addTrack,
    removeTrack,
    toggleTrack,
    selectAllTracks,
    setTrackIds: selectAllTracks,
    toggleSpeaker,
    clearSpeakers,
    clear,
    expandToTime,
    nudge,
    resize,
  };
}

export const selectionStore = createSelectionStore();
