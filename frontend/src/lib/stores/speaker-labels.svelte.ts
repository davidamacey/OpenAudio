import { put } from "$lib/api/client";

function createSpeakerLabelsStore() {
  let pendingChanges = $state(new Map<string, string>());
  const isDirty = $derived(pendingChanges.size > 0);

  function setPendingLabel(speakerId: string, newLabel: string) {
    pendingChanges.set(speakerId, newLabel);
    // Trigger reactivity by reassigning
    pendingChanges = new Map(pendingChanges);
  }

  function getPendingLabel(speakerId: string): string | undefined {
    return pendingChanges.get(speakerId);
  }

  async function saveAll(): Promise<boolean> {
    try {
      const entries = Array.from(pendingChanges.entries());
      for (const [speakerId, newLabel] of entries) {
        await put(`/speakers/${speakerId}`, { name: newLabel });
      }
      pendingChanges = new Map();
      return true;
    } catch (error) {
      console.error("Failed to save speaker labels:", error);
      return false;
    }
  }

  function reset() {
    pendingChanges = new Map();
  }

  return {
    get isDirty() {
      return isDirty;
    },
    get pendingChanges() {
      return pendingChanges;
    },
    setPendingLabel,
    getPendingLabel,
    saveAll,
    reset,
  };
}

export const speakerLabelsStore = createSpeakerLabelsStore();
