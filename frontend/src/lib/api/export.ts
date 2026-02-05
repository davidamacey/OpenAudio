import { post, get } from "./client";
import type { Task } from "$lib/types/task";

export type ExportFormat = "wav" | "mp3" | "flac" | "aac" | "ogg";
export type ExportType = "mixed" | "stems" | "regions" | "transcript";

export interface ExportOptions {
  format: ExportFormat;
  type: ExportType;
  sampleRate?: number;
  bitDepth?: number;
  bitrate?: number;
  normalize?: boolean;
  includeMetadata?: boolean;
}

export interface RegionExportOptions extends ExportOptions {
  regions: ExportRegion[];
}

export interface ExportRegion {
  start: number;
  end: number;
  name?: string;
  fileIds?: string[];
}

export interface StemExportOptions extends ExportOptions {
  separateSpeakers?: boolean;
  speakerIds?: string[];
}

export interface TranscriptExportOptions {
  format: "txt" | "srt" | "vtt" | "json";
  includeSpeakerLabels?: boolean;
  includeTimestamps?: boolean;
}

export interface ExportResponse {
  taskId: string;
  estimatedSize?: number;
}

export interface ExportResult {
  url: string;
  filename: string;
  size: number;
  format: string;
  expiresAt: string;
}

export async function exportCollection(
  collectionId: string,
  options: ExportOptions,
): Promise<ExportResponse> {
  return post<ExportResponse>(`/export/${collectionId}`, options);
}

export async function exportMixed(
  collectionId: string,
  options: Omit<ExportOptions, "type">,
): Promise<ExportResponse> {
  return post<ExportResponse>(`/export/${collectionId}/mixed`, options);
}

export async function exportStems(
  collectionId: string,
  options: Omit<StemExportOptions, "type">,
): Promise<ExportResponse> {
  return post<ExportResponse>(`/export/${collectionId}/stems`, options);
}

export async function exportRegions(
  collectionId: string,
  options: Omit<RegionExportOptions, "type">,
): Promise<ExportResponse> {
  return post<ExportResponse>(`/export/${collectionId}/regions`, options);
}

export async function exportTranscript(
  collectionId: string,
  options: TranscriptExportOptions,
): Promise<ExportResponse> {
  return post<ExportResponse>(`/export/${collectionId}/transcript`, options);
}

export async function getExportResult(taskId: string): Promise<ExportResult> {
  return get<ExportResult>(`/export/result/${taskId}`);
}

export async function getExportFormats(): Promise<{
  audio: ExportFormat[];
  transcript: TranscriptExportOptions["format"][];
}> {
  return get<{
    audio: ExportFormat[];
    transcript: TranscriptExportOptions["format"][];
  }>("/export/formats");
}

export function downloadExport(url: string, filename: string): void {
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

export function getDefaultExportOptions(
  format: ExportFormat,
): Partial<ExportOptions> {
  const defaults: Record<ExportFormat, Partial<ExportOptions>> = {
    wav: { sampleRate: 44100, bitDepth: 16 },
    mp3: { sampleRate: 44100, bitrate: 320 },
    flac: { sampleRate: 44100, bitDepth: 24 },
    aac: { sampleRate: 44100, bitrate: 256 },
    ogg: { sampleRate: 44100, bitrate: 192 },
  };
  return defaults[format];
}
