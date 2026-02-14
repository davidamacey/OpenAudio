interface PlaybackState {
  isPlaying: boolean;
  currentTime: number;
  duration: number;
  volume: number;
  isMuted: boolean;
  playbackRate: number;
  loop: boolean;
  loopStart: number | null;
  loopEnd: number | null;
}

function createPlaybackStore() {
  let state = $state<PlaybackState>({
    isPlaying: false,
    currentTime: 0,
    duration: 0,
    volume: 1,
    isMuted: false,
    playbackRate: 1,
    loop: false,
    loopStart: null,
    loopEnd: null,
  });

  const isPlaying = $derived(state.isPlaying);
  const currentTime = $derived(state.currentTime);
  const duration = $derived(state.duration);
  const volume = $derived(state.isMuted ? 0 : state.volume);
  const isMuted = $derived(state.isMuted);
  const playbackRate = $derived(state.playbackRate);
  const loop = $derived(state.loop);
  const loopStart = $derived(state.loopStart);
  const loopEnd = $derived(state.loopEnd);
  const progress = $derived(
    state.duration > 0 ? (state.currentTime / state.duration) * 100 : 0,
  );

  let listeners: Set<(state: PlaybackState) => void> = new Set();

  function notifyListeners() {
    listeners.forEach((listener) => listener(state));
  }

  function play() {
    // If at the end, restart from the beginning
    if (state.duration > 0 && state.currentTime >= state.duration - 0.05) {
      state.currentTime = 0;
    }
    state.isPlaying = true;
    notifyListeners();
  }

  function pause() {
    state.isPlaying = false;
    notifyListeners();
  }

  function togglePlay() {
    if (!state.isPlaying) {
      play();
    } else {
      pause();
    }
  }

  function stop() {
    state.isPlaying = false;
    state.currentTime = 0;
    notifyListeners();
  }

  function seek(time: number) {
    state.currentTime = Math.max(0, Math.min(time, state.duration));
    notifyListeners();
  }

  function seekRelative(delta: number) {
    seek(state.currentTime + delta);
  }

  function setDuration(duration: number) {
    state.duration = duration;
  }

  function setCurrentTime(time: number) {
    state.currentTime = time;

    if (state.loop && state.loopEnd !== null && time >= state.loopEnd) {
      state.currentTime = state.loopStart ?? 0;
      notifyListeners();
    }
  }

  function setVolume(volume: number) {
    state.volume = Math.max(0, Math.min(1, volume));
    if (state.volume > 0) {
      state.isMuted = false;
    }
  }

  function toggleMute() {
    state.isMuted = !state.isMuted;
  }

  function setPlaybackRate(rate: number) {
    state.playbackRate = Math.max(0.25, Math.min(4, rate));
    notifyListeners();
  }

  function setLoop(enabled: boolean) {
    state.loop = enabled;
    if (!enabled) {
      state.loopStart = null;
      state.loopEnd = null;
    }
  }

  function setLoopRegion(start: number | null, end: number | null) {
    state.loopStart = start;
    state.loopEnd = end;
    if (start !== null && end !== null) {
      state.loop = true;
    }
  }

  function subscribe(listener: (state: PlaybackState) => void) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  }

  function reset() {
    state.isPlaying = false;
    state.currentTime = 0;
    state.duration = 0;
    state.loop = false;
    state.loopStart = null;
    state.loopEnd = null;
    notifyListeners();
  }

  return {
    get isPlaying() {
      return isPlaying;
    },
    get currentTime() {
      return currentTime;
    },
    get duration() {
      return duration;
    },
    get volume() {
      return volume;
    },
    get isMuted() {
      return isMuted;
    },
    get playbackRate() {
      return playbackRate;
    },
    get loop() {
      return loop;
    },
    get loopStart() {
      return loopStart;
    },
    get loopEnd() {
      return loopEnd;
    },
    get progress() {
      return progress;
    },
    play,
    pause,
    togglePlay,
    stop,
    seek,
    seekRelative,
    setDuration,
    setCurrentTime,
    setVolume,
    toggleMute,
    setPlaybackRate,
    setLoop,
    setLoopRegion,
    subscribe,
    reset,
  };
}

export const playbackStore = createPlaybackStore();
