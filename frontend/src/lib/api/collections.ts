import { get, post, put, del, uploadFile } from "./client";
import type {
  Collection,
  CollectionCreateRequest,
  CollectionUpdateRequest,
  AudioFile,
  FileUploadResponse,
  TrackAlignment,
} from "$lib/types/collection";

export interface CollectionListResponse {
  collections: Collection[];
  total: number;
  page: number;
  pageSize: number;
}

export interface CollectionListParams {
  page?: number;
  pageSize?: number;
  search?: string;
  sortBy?: "name" | "createdAt" | "updatedAt";
  sortOrder?: "asc" | "desc";
}

export async function getCollections(
  params?: CollectionListParams,
): Promise<CollectionListResponse> {
  const searchParams = new URLSearchParams();

  if (params?.page) searchParams.set("page", String(params.page));
  if (params?.pageSize) searchParams.set("page_size", String(params.pageSize));
  if (params?.search) searchParams.set("search", params.search);
  if (params?.sortBy) searchParams.set("sort_by", params.sortBy);
  if (params?.sortOrder) searchParams.set("sort_order", params.sortOrder);

  const query = searchParams.toString();
  return get<CollectionListResponse>(`/collections${query ? `?${query}` : ""}`);
}

export async function getCollection(id: string): Promise<Collection> {
  return get<Collection>(`/collections/${id}`);
}

export async function createCollection(
  data: CollectionCreateRequest,
): Promise<Collection> {
  return post<Collection>("/collections", data);
}

export async function updateCollection(
  id: string,
  data: CollectionUpdateRequest,
): Promise<Collection> {
  return put<Collection>(`/collections/${id}`, data);
}

export async function deleteCollection(id: string): Promise<void> {
  return del<void>(`/collections/${id}`);
}

export async function uploadFileToCollection(
  collectionId: string,
  file: File,
  onProgress?: (progress: number) => void,
): Promise<FileUploadResponse> {
  return uploadFile<FileUploadResponse>(
    `/collections/${collectionId}/files`,
    file,
    onProgress,
  );
}

export async function uploadFilesWithNewCollection(
  files: File[],
  collectionName: string,
  onProgress?: (fileIndex: number, progress: number) => void,
): Promise<Collection> {
  const collection = await createCollection({ name: collectionName });

  for (let i = 0; i < files.length; i++) {
    await uploadFileToCollection(
      collection.id,
      files[i],
      (progress) => onProgress?.(i, progress),
    );
  }

  return getCollection(collection.id);
}

export async function deleteFileFromCollection(
  collectionId: string,
  fileId: string,
): Promise<void> {
  return del<void>(`/collections/${collectionId}/files/${fileId}`);
}

export async function updateTrackAlignments(
  collectionId: string,
  alignments: TrackAlignment[],
): Promise<Collection> {
  return put<Collection>(`/collections/${collectionId}/alignments`, {
    alignments,
  });
}

export async function getAudioFileUrl(
  collectionId: string,
  fileId: string,
): Promise<string> {
  const response = await get<{ url: string }>(
    `/collections/${collectionId}/files/${fileId}/url`,
  );
  return response.url;
}

export async function getWaveformData(
  collectionId: string,
  fileId: string,
): Promise<number[]> {
  const response = await get<{ waveform: number[] }>(
    `/collections/${collectionId}/files/${fileId}/waveform`,
  );
  return response.waveform;
}
