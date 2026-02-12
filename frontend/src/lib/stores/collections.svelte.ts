import {
  getCollections,
  getCollection,
  createCollection,
  deleteCollection,
} from "$lib/api/collections";
import { getErrorMessage } from "$lib/api/client";
import type {
  Collection,
  CollectionCreateRequest,
} from "$lib/types/collection";

interface CollectionsState {
  collections: Collection[];
  currentCollection: Collection | null;
  isLoading: boolean;
  error: string | null;
  total: number;
}

function createCollectionsStore() {
  let state = $state<CollectionsState>({
    collections: [],
    currentCollection: null,
    isLoading: false,
    error: null,
    total: 0,
  });

  const isLoading = $derived(state.isLoading);
  const error = $derived(state.error);
  const collections = $derived(state.collections);
  const currentCollection = $derived(state.currentCollection);
  const total = $derived(state.total);
  const hasMore = $derived(false);

  async function loadCollections(search?: string) {
    state.isLoading = true;
    state.error = null;

    try {
      const response = await getCollections({ search: search || undefined });
      state.collections = response.collections;
      state.total = response.total;
    } catch (err) {
      state.error =
        getErrorMessage(err, "Failed to load collections");
    } finally {
      state.isLoading = false;
    }
  }

  async function loadMore() {
    // Currently the backend returns all collections; pagination can be added later
  }

  async function loadCollection(id: string) {
    state.isLoading = true;
    state.error = null;

    try {
      state.currentCollection = await getCollection(id);
    } catch (err) {
      state.error =
        getErrorMessage(err, "Failed to load collection");
      state.currentCollection = null;
    } finally {
      state.isLoading = false;
    }
  }

  async function create(
    data: CollectionCreateRequest,
  ): Promise<Collection | null> {
    state.isLoading = true;
    state.error = null;

    try {
      const collection = await createCollection(data);
      state.collections = [collection, ...state.collections];
      state.total += 1;
      return collection;
    } catch (err) {
      state.error =
        getErrorMessage(err, "Failed to create collection");
      return null;
    } finally {
      state.isLoading = false;
    }
  }

  async function remove(id: string): Promise<boolean> {
    state.isLoading = true;
    state.error = null;

    try {
      await deleteCollection(id);
      state.collections = state.collections.filter((c) => c.id !== id);
      state.total -= 1;
      if (state.currentCollection?.id === id) {
        state.currentCollection = null;
      }
      return true;
    } catch (err) {
      state.error =
        getErrorMessage(err, "Failed to delete collection");
      return false;
    } finally {
      state.isLoading = false;
    }
  }

  function updateCurrent(collection: Collection) {
    state.currentCollection = collection;
    const index = state.collections.findIndex((c) => c.id === collection.id);
    if (index >= 0) {
      state.collections[index] = collection;
    }
  }

  function clearError() {
    state.error = null;
  }

  function reset() {
    state.collections = [];
    state.currentCollection = null;
    state.isLoading = false;
    state.error = null;
    state.total = 0;
  }

  return {
    get isLoading() {
      return isLoading;
    },
    get error() {
      return error;
    },
    get collections() {
      return collections;
    },
    get currentCollection() {
      return currentCollection;
    },
    get total() {
      return total;
    },
    get hasMore() {
      return hasMore;
    },
    loadCollections,
    loadMore,
    loadCollection,
    create,
    remove,
    updateCurrent,
    clearError,
    reset,
  };
}

export const collectionsStore = createCollectionsStore();
