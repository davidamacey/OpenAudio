/** Whether noise removal and separation can be done now, so that the page says so before a click. */
import type { SoundTools } from '#lib/api/models.js';
import { getSoundTools } from '#lib/api/system.js';

class SoundToolsStore {
  value = $state.raw<SoundTools | null>(null);

  async refresh(): Promise<void> {
    try {
      this.value = await getSoundTools();
    } catch {
      // Unknown: they stay offered, and a request says why it is refused.
      this.value = null;
    }
  }

  /** Why this cannot be done now, or ''. */
  off(tool: keyof SoundTools): string {
    const state = this.value?.[tool];
    return state && !state.ready ? (state.reason ?? 'The audio engine cannot do this now.') : '';
  }
}

export const soundToolsStore = new SoundToolsStore();
