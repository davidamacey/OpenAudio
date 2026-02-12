/**
 * Client-side audio extraction from video files using ffmpeg.wasm.
 *
 * Automatically extracts audio tracks from video files before upload,
 * reducing upload size and focusing on audio-only processing.
 *
 * All ffmpeg imports are dynamic to avoid SSR failures (browser-only).
 */

export interface ExtractionProgress {
  stage: "loading" | "extracting" | "done";
  percent: number;
  message: string;
}

export interface ExtractedAudio {
  blob: Blob;
  filename: string;
  originalSize: number;
  extractedSize: number;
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
 * All ffmpeg dependencies are dynamically imported to avoid SSR issues.
 */
class AudioExtractionService {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  private ffmpeg: any = null;
  private loaded = false;
  private loading: Promise<void> | null = null;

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
        stage: "loading",
        percent: 0,
        message: "Loading audio extractor...",
      });

      const { FFmpeg } = await import("@ffmpeg/ffmpeg");
      const { toBlobURL } = await import("@ffmpeg/util");

      this.ffmpeg = new FFmpeg();

      this.ffmpeg.on("progress", ({ progress }: { progress: number }) => {
        onProgress?.({
          stage: "extracting",
          percent: Math.round(progress * 100),
          message: `Extracting audio... ${Math.round(progress * 100)}%`,
        });
      });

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
   * Extract audio from a video file.
   *
   * Tries stream-copy first (fast, no re-encoding). If that fails, falls
   * back to re-encoding to MP3 (mono, 64 kbps, 16 kHz).
   */
  async extractAudio(
    file: File,
    onProgress?: (p: ExtractionProgress) => void,
  ): Promise<ExtractedAudio> {
    if (!this.isSupported()) {
      throw new Error("WebAssembly is not supported in this browser");
    }

    const { fetchFile } = await import("@ffmpeg/util");

    await this.load(onProgress);
    const ffmpeg = this.ffmpeg!;

    const ext = file.name.split(".").pop()?.toLowerCase() ?? "mp4";
    const inputName = `input.${ext}`;
    const outputName = "output.mp3";

    onProgress?.({
      stage: "extracting",
      percent: 5,
      message: "Preparing file...",
    });

    // Write input file to ffmpeg virtual filesystem
    await ffmpeg.writeFile(inputName, await fetchFile(file));

    // Try stream-copy first (fast, preserves original codec)
    let success = false;
    try {
      const ret = await ffmpeg.exec([
        "-i",
        inputName,
        "-vn", // no video
        "-c:a",
        "copy", // copy audio stream
        "output_copy.tmp",
      ]);
      if (ret === 0) {
        // Rename to output
        const data = await ffmpeg.readFile("output_copy.tmp");
        await ffmpeg.writeFile(outputName, data);
        await ffmpeg.deleteFile("output_copy.tmp");
        success = true;
      }
    } catch {
      // Stream copy failed, fall through to re-encode
    }

    // Fall back to re-encoding
    if (!success) {
      onProgress?.({
        stage: "extracting",
        percent: 10,
        message: "Re-encoding audio...",
      });

      await ffmpeg.exec([
        "-i",
        inputName,
        "-vn",
        "-ar",
        "16000", // 16 kHz sample rate
        "-ac",
        "1", // mono
        "-b:a",
        "64k", // 64 kbps
        outputName,
      ]);
    }

    // Read extracted audio
    const audioData = await ffmpeg.readFile(outputName);
    // Copy into a plain ArrayBuffer-backed Uint8Array (ffmpeg.wasm may use SharedArrayBuffer)
    const bytes =
      audioData instanceof Uint8Array
        ? new Uint8Array(audioData)
        : new TextEncoder().encode(audioData as string);
    const audioBlob = new Blob([bytes] as BlobPart[], { type: "audio/mpeg" });

    // Cleanup
    try {
      await ffmpeg.deleteFile(inputName);
      await ffmpeg.deleteFile(outputName);
    } catch {
      // Cleanup errors are non-critical
    }

    const baseName = file.name.replace(/\.[^.]+$/, "");

    onProgress?.({
      stage: "done",
      percent: 100,
      message: "Extraction complete",
    });

    return {
      blob: audioBlob,
      filename: `${baseName}.mp3`,
      originalSize: file.size,
      extractedSize: audioBlob.size,
    };
  }
}

export const audioExtractionService = new AudioExtractionService();
