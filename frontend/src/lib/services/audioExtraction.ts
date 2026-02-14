/**
 * Client-side audio extraction from video files using ffmpeg.wasm.
 *
 * Stream-copies audio tracks from video files (no re-encoding) for
 * near-instant extraction. Backend handles format conversion if needed.
 *
 * All ffmpeg imports are dynamic to avoid SSR failures (browser-only).
 */

export interface ExtractionProgress {
  stage: "initializing" | "extracting" | "done";
  percent: number;
  message: string;
}

export interface ExtractedAudio {
  blob: Blob;
  filename: string;
  mimeType: string;
  originalSize: number;
  extractedSize: number;
  audioCodec: string;
  fileHash: string;
}

/** Video MIME types we recognize */
const VIDEO_MIME_TYPES = new Set([
  "video/mp4",
  "video/webm",
  "video/ogg",
  "video/quicktime",
  "video/x-msvideo",
  "video/x-ms-wmv",
  "video/x-matroska",
  "video/3gpp",
  "video/x-m4v",
  "video/mpeg",
  "video/x-flv",
]);

/** Video extensions for fallback detection */
const VIDEO_EXTENSIONS = new Set([
  "mp4",
  "webm",
  "ogv",
  "mov",
  "avi",
  "wmv",
  "mkv",
  "m4v",
  "mpeg",
  "mpg",
  "flv",
  "3gp",
]);

/** Map audio codec to container extension for stream-copy */
const CODEC_EXTENSION: Record<string, string> = {
  aac: "m4a",
  mp3: "mp3",
  opus: "opus",
  vorbis: "ogg",
  flac: "flac",
  pcm_s16le: "wav",
  pcm_s24le: "wav",
  pcm_s32le: "wav",
  pcm_f32le: "wav",
};

/** Map audio codec to MIME type */
const CODEC_MIME: Record<string, string> = {
  aac: "audio/mp4",
  mp3: "audio/mpeg",
  opus: "audio/opus",
  vorbis: "audio/ogg",
  flac: "audio/flac",
  pcm_s16le: "audio/wav",
  pcm_s24le: "audio/wav",
  pcm_s32le: "audio/wav",
  pcm_f32le: "audio/wav",
};

/**
 * Check whether a File is a video (by MIME type or extension).
 */
export function isVideoFile(file: File): boolean {
  if (file.type && VIDEO_MIME_TYPES.has(file.type)) {
    return true;
  }
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  return VIDEO_EXTENSIONS.has(ext);
}

/**
 * Audio extraction service using ffmpeg.wasm (single-threaded core).
 *
 * Stream-copy only -- no re-encoding. Detects the audio codec from the
 * container and writes to the matching audio-only container format.
 * Backend can re-encode later if needed.
 */
class AudioExtractionService {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  private ffmpeg: any = null;
  private loaded = false;
  private loading: Promise<void> | null = null;

  /** Queue for sequential processing (ffmpeg.wasm is single-threaded) */
  private queue: Array<{
    file: File;
    onProgress?: (p: ExtractionProgress) => void;
    resolve: (value: ExtractedAudio) => void;
    reject: (error: Error) => void;
  }> = [];
  private processing = false;

  /**
   * Check if the browser supports ffmpeg.wasm.
   */
  isSupported(): boolean {
    return typeof window !== "undefined" && typeof WebAssembly !== "undefined";
  }

  /**
   * Lazy-load the ffmpeg.wasm core (dynamic import, browser-only).
   */
  private async load(
    onProgress?: (p: ExtractionProgress) => void,
  ): Promise<void> {
    if (this.loaded) return;
    if (this.loading) return this.loading;

    this.loading = (async () => {
      onProgress?.({
        stage: "initializing",
        percent: 0,
        message: "Loading audio extractor...",
      });

      const { FFmpeg } = await import("@ffmpeg/ffmpeg");
      const { toBlobURL } = await import("@ffmpeg/util");

      this.ffmpeg = new FFmpeg();

      // Load from local static files (offline-capable)
      const baseURL = "/ffmpeg";
      await this.ffmpeg.load({
        coreURL: await toBlobURL(
          `${baseURL}/ffmpeg-core.js`,
          "text/javascript",
        ),
        wasmURL: await toBlobURL(
          `${baseURL}/ffmpeg-core.wasm`,
          "application/wasm",
        ),
      });

      this.loaded = true;
    })();

    try {
      await this.loading;
    } catch (err) {
      this.loading = null;
      throw err;
    }
  }

  /**
   * Probe the audio codec of a file already in the ffmpeg virtual filesystem.
   * Runs `ffmpeg -i <file>` and parses the "Audio: <codec>" line from logs.
   */
  private async probeAudioCodec(inputName: string): Promise<string> {
    let detected = "aac"; // safe default for most video containers

    const logHandler = ({ message }: { message: string }) => {
      // Look for "Stream #0:X: Audio: <codec>"
      if (message.includes("Audio:")) {
        const match = message.match(/Audio:\s*(\w+)/);
        if (match) {
          detected = match[1].toLowerCase();
        }
      }
    };

    this.ffmpeg.on("log", logHandler);
    try {
      // -i alone prints stream info then exits non-zero (no output specified)
      await this.ffmpeg.exec(["-i", inputName]);
    } catch {
      // Expected to fail -- we only need the log output
    }
    this.ffmpeg.off("log", logHandler);

    return detected;
  }

  /**
   * Extract audio from a video file.
   *
   * Queued for sequential processing since ffmpeg.wasm is single-threaded.
   */
  async extractAudio(
    file: File,
    onProgress?: (p: ExtractionProgress) => void,
  ): Promise<ExtractedAudio> {
    if (!this.isSupported()) {
      throw new Error("WebAssembly is not supported in this browser");
    }

    return new Promise<ExtractedAudio>((resolve, reject) => {
      this.queue.push({ file, onProgress, resolve, reject });
      this.processQueue();
    });
  }

  private async processQueue(): Promise<void> {
    if (this.processing || this.queue.length === 0) return;
    this.processing = true;

    while (this.queue.length > 0) {
      const item = this.queue.shift()!;
      try {
        const result = await this._extract(item.file, item.onProgress);
        item.resolve(result);
      } catch (error) {
        item.reject(error instanceof Error ? error : new Error(String(error)));
      }
    }

    this.processing = false;
  }

  /**
   * Internal extraction -- stream-copy only, no re-encoding.
   */
  private async _extract(
    file: File,
    onProgress?: (p: ExtractionProgress) => void,
  ): Promise<ExtractedAudio> {
    const { fetchFile } = await import("@ffmpeg/util");

    // 1. Load ffmpeg WASM (cached after first call)
    await this.load(onProgress);
    const ffmpeg = this.ffmpeg!;

    // 2. Read file once -- used for both hashing and ffmpeg write
    onProgress?.({
      stage: "initializing",
      percent: 5,
      message: "Reading file...",
    });
    const fileData = await fetchFile(file);

    // 3. Calculate SHA-256 hash (for future duplicate detection)
    // Ensure plain ArrayBuffer (fetchFile may return SharedArrayBuffer-backed data)
    const hashInput = new Uint8Array(fileData).buffer;
    const hashBuffer = await crypto.subtle.digest("SHA-256", hashInput);
    const fileHash = Array.from(new Uint8Array(hashBuffer))
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("");

    // 4. Write to ffmpeg virtual filesystem
    const ext = file.name.split(".").pop()?.toLowerCase() ?? "mp4";
    const inputName = `input.${ext}`;
    await ffmpeg.writeFile(inputName, fileData);

    // 5. Probe audio codec
    onProgress?.({
      stage: "extracting",
      percent: 10,
      message: "Detecting audio format...",
    });
    const audioCodec = await this.probeAudioCodec(inputName);
    const outputExt = CODEC_EXTENSION[audioCodec] ?? "m4a";
    const mimeType = CODEC_MIME[audioCodec] ?? "audio/mp4";
    const outputName = `output.${outputExt}`;

    // 6. Stream-copy audio (fast -- no re-encoding)
    onProgress?.({
      stage: "extracting",
      percent: 15,
      message: "Extracting audio...",
    });

    // Track ffmpeg progress for this extraction
    const progressHandler = ({ progress }: { progress: number }) => {
      const pct = 15 + Math.round(progress * 80); // 15-95 range
      onProgress?.({
        stage: "extracting",
        percent: Math.min(pct, 95),
        message: `Extracting audio... ${Math.min(pct, 95)}%`,
      });
    };
    ffmpeg.on("progress", progressHandler);

    try {
      await ffmpeg.exec([
        "-i",
        inputName,
        "-vn", // drop video
        "-c:a",
        "copy", // stream-copy audio (no re-encoding)
        outputName,
      ]);
    } finally {
      ffmpeg.off("progress", progressHandler);
    }

    // 7. Read extracted audio
    const audioData = await ffmpeg.readFile(outputName);
    // Copy to a plain ArrayBuffer-backed Uint8Array (ffmpeg.wasm may use SharedArrayBuffer)
    const bytes =
      audioData instanceof Uint8Array
        ? new Uint8Array(audioData)
        : new TextEncoder().encode(audioData as string);
    const audioBlob = new Blob([bytes], { type: mimeType });

    // 8. Cleanup virtual filesystem
    try {
      await ffmpeg.deleteFile(inputName);
      await ffmpeg.deleteFile(outputName);
    } catch {
      // Non-critical
    }

    const baseName = file.name.replace(/\.[^.]+$/, "");

    onProgress?.({
      stage: "done",
      percent: 100,
      message: "Extraction complete",
    });

    return {
      blob: audioBlob,
      filename: `${baseName}.${outputExt}`,
      mimeType,
      originalSize: file.size,
      extractedSize: audioBlob.size,
      audioCodec,
      fileHash,
    };
  }
}

export const audioExtractionService = new AudioExtractionService();
