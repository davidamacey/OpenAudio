import { post } from "./client";

export type ExportFormat = "wav" | "mp3" | "flac" | "aac" | "ogg";

export interface ExportResponse {
  task_id: string;
  status: string;
  message: string;
}

export interface TranscriptExportOptions {
  format: "txt" | "srt" | "vtt" | "json";
  includeSpeakerLabels?: boolean;
  includeTimestamps?: boolean;
}

/**
 * Export a time region from a specific audio file.
 * Backend: POST /export/region/{file_id}?start_time=X&end_time=Y&format=wav&sample_rate=44100&bit_depth=16
 */
export async function exportRegion(
  fileId: string,
  options: {
    startTime: number;
    endTime: number;
    format?: ExportFormat;
    sampleRate?: number;
    bitDepth?: number;
  },
): Promise<ExportResponse> {
  const params = new URLSearchParams();
  params.set("start_time", String(options.startTime));
  params.set("end_time", String(options.endTime));
  if (options.format) params.set("format", options.format);
  if (options.sampleRate) params.set("sample_rate", String(options.sampleRate));
  if (options.bitDepth) params.set("bit_depth", String(options.bitDepth));

  return post<ExportResponse>(
    `/export/region/${fileId}?${params.toString()}`,
    undefined,
  );
}

/**
 * Export an entire collection as a ZIP archive.
 * Backend: POST /export/collection/{collection_id}?format=wav&include_analysis=true
 */
export async function exportCollection(
  collectionId: string,
  options?: {
    format?: ExportFormat;
    includeAnalysis?: boolean;
  },
): Promise<ExportResponse> {
  const params = new URLSearchParams();
  if (options?.format) params.set("format", options.format);
  if (options?.includeAnalysis !== undefined)
    params.set("include_analysis", String(options.includeAnalysis));

  return post<ExportResponse>(
    `/export/collection/${collectionId}?${params.toString()}`,
    undefined,
  );
}

/**
 * Export all audio segments for a specific speaker.
 * Backend: POST /export/speaker/{speaker_id}?format=wav&sample_rate=44100&merge_segments=true
 */
export async function exportSpeaker(
  speakerId: string,
  options?: {
    format?: ExportFormat;
    sampleRate?: number;
    mergeSegments?: boolean;
  },
): Promise<ExportResponse> {
  const params = new URLSearchParams();
  if (options?.format) params.set("format", options.format);
  if (options?.sampleRate)
    params.set("sample_rate", String(options.sampleRate));
  if (options?.mergeSegments !== undefined)
    params.set("merge_segments", String(options.mergeSegments));

  return post<ExportResponse>(
    `/export/speaker/${speakerId}?${params.toString()}`,
    undefined,
  );
}

/**
 * Export audio for a specific sound event.
 * Backend: POST /export/event/{event_id}?format=wav&sample_rate=44100&padding=0.5
 */
export async function exportEvent(
  eventId: string,
  options?: {
    format?: ExportFormat;
    sampleRate?: number;
    padding?: number;
  },
): Promise<ExportResponse> {
  const params = new URLSearchParams();
  if (options?.format) params.set("format", options.format);
  if (options?.sampleRate)
    params.set("sample_rate", String(options.sampleRate));
  if (options?.padding !== undefined)
    params.set("padding", String(options.padding));

  return post<ExportResponse>(
    `/export/event/${eventId}?${params.toString()}`,
    undefined,
  );
}

/**
 * Get the download URL for a completed export task.
 * Backend: GET /export/download/{task_id} → StreamingResponse
 */
export function getExportDownloadUrl(taskId: string): string {
  const baseUrl = import.meta.env.VITE_API_URL || "/api/v1";
  return `${baseUrl}/export/download/${taskId}`;
}

/**
 * Trigger a browser download for a completed export task.
 */
export function downloadExport(taskId: string, filename?: string): void {
  const url = getExportDownloadUrl(taskId);
  const link = document.createElement("a");
  link.href = url;
  if (filename) link.download = filename;
  // Add auth token for authenticated download
  const token = localStorage.getItem("auth_token");
  if (token) {
    // Use fetch + blob for authenticated downloads
    fetch(url, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => {
        if (!res.ok) throw new Error(`Download failed: ${res.status}`);
        // Extract filename from Content-Disposition header if available
        const disposition = res.headers.get("Content-Disposition");
        if (disposition && !filename) {
          const match = disposition.match(/filename="?(.+?)"?$/);
          if (match) filename = match[1];
        }
        return res.blob();
      })
      .then((blob) => {
        const blobUrl = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = blobUrl;
        a.download = filename || "export";
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(blobUrl);
      })
      .catch((err) => {
        console.error("Export download failed:", err);
      });
  } else {
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  }
}

/**
 * Export a time region from multiple audio files.
 * Backend: POST /export/multi-region
 */
export async function exportMultiRegion(
  fileIds: string[],
  options: {
    startTime: number;
    endTime: number;
    format?: ExportFormat;
    mode?: "separate" | "mix";
    sampleRate?: number;
  },
): Promise<ExportResponse> {
  return post<ExportResponse>("/export/multi-region", {
    file_ids: fileIds,
    start_time: options.startTime,
    end_time: options.endTime,
    format: options.format ?? "wav",
    mode: options.mode ?? "separate",
    sample_rate: options.sampleRate ?? 44100,
  });
}

/**
 * Export a time region from a separation result.
 * Backend: GET /export/separation-region?task_id=...&mode=...&start_time=...&end_time=...
 * Returns a direct download (StreamingResponse).
 */
export function exportSeparationRegion(
  taskId: string,
  mode: string,
  startTime: number,
  endTime: number,
  filename: string,
  options?: {
    format?: ExportFormat;
    sampleRate?: number;
  },
): void {
  const baseUrl = import.meta.env.VITE_API_URL || "/api/v1";
  const params = new URLSearchParams();
  params.set("task_id", taskId);
  params.set("mode", mode);
  params.set("start_time", String(startTime));
  params.set("end_time", String(endTime));
  if (options?.format) params.set("format", options.format);
  if (options?.sampleRate)
    params.set("sample_rate", String(options.sampleRate));

  const url = `${baseUrl}/export/separation-region?${params.toString()}`;
  const token = localStorage.getItem("auth_token");

  const doDownload = (response: Response) => {
    if (!response.ok) {
      response
        .json()
        .then((body) => {
          console.error(
            "Separation export failed:",
            body.detail || response.status,
          );
        })
        .catch(() => {
          console.error("Separation export failed:", response.status);
        });
      return;
    }
    response.blob().then((blob) => {
      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = blobUrl;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(blobUrl);
    });
  };

  if (token) {
    fetch(url, { headers: { Authorization: `Bearer ${token}` } }).then(
      doDownload,
    );
  } else {
    fetch(url).then(doDownload);
  }
}

export function getDefaultExportOptions(
  format: ExportFormat,
): Partial<{ sampleRate: number; bitDepth: number; bitrate: number }> {
  const defaults: Record<
    ExportFormat,
    Partial<{ sampleRate: number; bitDepth: number; bitrate: number }>
  > = {
    wav: { sampleRate: 44100, bitDepth: 16 },
    mp3: { sampleRate: 44100, bitrate: 320 },
    flac: { sampleRate: 44100, bitDepth: 24 },
    aac: { sampleRate: 44100, bitrate: 256 },
    ogg: { sampleRate: 44100, bitrate: 192 },
  };
  return defaults[format];
}
