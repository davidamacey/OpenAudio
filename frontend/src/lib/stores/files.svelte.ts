import {
  listFiles,
  uploadFiles,
  deleteFile as apiDeleteFile,
  type AudioFileItem,
} from "$lib/api/files";
import { getErrorMessage } from "$lib/api/client";

interface FilesState {
  files: AudioFileItem[];
  isLoading: boolean;
  error: string | null;
  total: number;
}

function createFilesStore() {
  let state = $state<FilesState>({
    files: [],
    isLoading: false,
    error: null,
    total: 0,
  });

  const files = $derived(state.files);
  const isLoading = $derived(state.isLoading);
  const error = $derived(state.error);
  const total = $derived(state.total);

  async function loadFiles(search?: string) {
    state.isLoading = true;
    state.error = null;

    try {
      const result = await listFiles({ search: search || undefined });
      state.files = result;
      state.total = result.length;
    } catch (err) {
      state.error = getErrorMessage(err, "Failed to load files");
    } finally {
      state.isLoading = false;
    }
  }

  async function upload(
    fileList: File[],
    collectionId?: string,
    onProgress?: (fileIndex: number, progress: number) => void,
  ): Promise<AudioFileItem[]> {
    state.isLoading = true;
    state.error = null;

    try {
      const uploaded = await uploadFiles(fileList, collectionId, onProgress);
      state.files = [...uploaded, ...state.files];
      state.total += uploaded.length;
      return uploaded;
    } catch (err) {
      state.error = getErrorMessage(err, "Failed to upload files");
      return [];
    } finally {
      state.isLoading = false;
    }
  }

  async function remove(fileId: string): Promise<boolean> {
    state.isLoading = true;
    state.error = null;

    try {
      await apiDeleteFile(fileId);
      state.files = state.files.filter((f) => f.id !== fileId);
      state.total -= 1;
      return true;
    } catch (err) {
      state.error = getErrorMessage(err, "Failed to delete file");
      return false;
    } finally {
      state.isLoading = false;
    }
  }

  function clearError() {
    state.error = null;
  }

  function reset() {
    state.files = [];
    state.isLoading = false;
    state.error = null;
    state.total = 0;
  }

  return {
    get files() {
      return files;
    },
    get isLoading() {
      return isLoading;
    },
    get error() {
      return error;
    },
    get total() {
      return total;
    },
    loadFiles,
    upload,
    remove,
    clearError,
    reset,
  };
}

export const filesStore = createFilesStore();
