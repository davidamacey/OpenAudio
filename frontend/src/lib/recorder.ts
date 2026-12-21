/** Microphone recording helpers. https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder */

const TYPES = [
  { mime: 'audio/webm;codecs=opus', extension: 'webm' },
  { mime: 'audio/ogg;codecs=opus', extension: 'ogg' },
  { mime: 'audio/mp4', extension: 'm4a' },
];

/** The first type this browser can record; WebM with Opus where it exists. */
export function pickRecordingType(
  isSupported: (mime: string) => boolean
): { mime: string; extension: string } | undefined {
  return TYPES.find((t) => isSupported(t.mime));
}

/** A file name for a new take, safe on every file system. */
export function takeName(at: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `Recording ${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())} ${pad(
    at.getHours()
  )}.${pad(at.getMinutes())}`;
}
