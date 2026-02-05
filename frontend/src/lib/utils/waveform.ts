import WaveSurfer from "wavesurfer.js";
import type { WaveSurferOptions } from "wavesurfer.js";

export interface WaveformOptions {
  container: HTMLElement | string;
  url?: string;
  peaks?: number[][];
  waveColor?: string;
  progressColor?: string;
  cursorColor?: string;
  cursorWidth?: number;
  height?: number;
  barWidth?: number;
  barGap?: number;
  barRadius?: number;
  normalize?: boolean;
  interact?: boolean;
  hideScrollbar?: boolean;
  minPxPerSec?: number;
}

const defaultOptions: Partial<WaveformOptions> = {
  waveColor: "#4b5563",
  progressColor: "#3b82f6",
  cursorColor: "#f59e0b",
  cursorWidth: 2,
  height: 80,
  barWidth: 2,
  barGap: 1,
  barRadius: 2,
  normalize: true,
  interact: true,
  hideScrollbar: true,
  minPxPerSec: 50,
};

export function createWaveSurfer(options: WaveformOptions): WaveSurfer {
  const mergedOptions = { ...defaultOptions, ...options };

  const wsOptions: WaveSurferOptions = {
    container: mergedOptions.container,
    waveColor: mergedOptions.waveColor,
    progressColor: mergedOptions.progressColor,
    cursorColor: mergedOptions.cursorColor,
    cursorWidth: mergedOptions.cursorWidth,
    height: mergedOptions.height,
    barWidth: mergedOptions.barWidth,
    barGap: mergedOptions.barGap,
    barRadius: mergedOptions.barRadius,
    normalize: mergedOptions.normalize,
    interact: mergedOptions.interact,
    hideScrollbar: mergedOptions.hideScrollbar,
    minPxPerSec: mergedOptions.minPxPerSec,
    backend: "WebAudio",
  };

  const wavesurfer = WaveSurfer.create(wsOptions);

  if (mergedOptions.url) {
    wavesurfer.load(mergedOptions.url, mergedOptions.peaks);
  }

  return wavesurfer;
}

export interface WaveformPeaks {
  peaks: number[];
  duration: number;
}

export async function generatePeaks(
  audioBuffer: AudioBuffer,
  samplesPerPixel = 256,
): Promise<WaveformPeaks> {
  const channelData = audioBuffer.getChannelData(0);
  const peaks: number[] = [];
  const totalSamples = channelData.length;
  const numPeaks = Math.ceil(totalSamples / samplesPerPixel);

  for (let i = 0; i < numPeaks; i++) {
    const start = i * samplesPerPixel;
    const end = Math.min(start + samplesPerPixel, totalSamples);

    let max = 0;
    for (let j = start; j < end; j++) {
      const abs = Math.abs(channelData[j]);
      if (abs > max) max = abs;
    }
    peaks.push(max);
  }

  return {
    peaks,
    duration: audioBuffer.duration,
  };
}

export function downsamplePeaks(
  peaks: number[],
  targetLength: number,
): number[] {
  if (peaks.length <= targetLength) return peaks;

  const ratio = peaks.length / targetLength;
  const downsampled: number[] = [];

  for (let i = 0; i < targetLength; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.floor((i + 1) * ratio);

    let max = 0;
    for (let j = start; j < end && j < peaks.length; j++) {
      if (peaks[j] > max) max = peaks[j];
    }
    downsampled.push(max);
  }

  return downsampled;
}

export function normalizePeaks(peaks: number[]): number[] {
  const max = Math.max(...peaks);
  if (max === 0) return peaks;
  return peaks.map((p) => p / max);
}

export interface TimeMarker {
  time: number;
  label: string;
  primary: boolean;
}

export function generateTimeMarkers(
  duration: number,
  containerWidth: number,
  minSpacing = 80,
): TimeMarker[] {
  const markers: TimeMarker[] = [];
  const pixelsPerSecond = containerWidth / duration;

  const intervals = [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600];
  let interval =
    intervals.find((i) => i * pixelsPerSecond >= minSpacing) || 600;

  const majorInterval =
    interval >= 60 ? 60 : interval >= 10 ? 10 : interval >= 1 ? 5 : 1;

  for (let time = 0; time <= duration; time += interval) {
    const isPrimary = time % majorInterval === 0;
    markers.push({
      time,
      label: formatTimeLabel(time),
      primary: isPrimary,
    });
  }

  return markers;
}

function formatTimeLabel(seconds: number): string {
  if (seconds < 60) {
    return seconds % 1 === 0 ? `${seconds}s` : `${seconds.toFixed(1)}s`;
  }

  const minutes = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);

  if (secs === 0) {
    return `${minutes}m`;
  }

  return `${minutes}:${secs.toString().padStart(2, "0")}`;
}

export function getZoomLevel(pixelsPerSecond: number): number {
  const zoomLevels = [10, 25, 50, 100, 200, 400, 800];
  return zoomLevels.reduce((prev, curr) =>
    Math.abs(curr - pixelsPerSecond) < Math.abs(prev - pixelsPerSecond)
      ? curr
      : prev,
  );
}

export function clampZoom(
  pixelsPerSecond: number,
  min = 10,
  max = 1000,
): number {
  return Math.max(min, Math.min(max, pixelsPerSecond));
}
