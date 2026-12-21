import { errorText } from '#lib/api/client.js';
import type { Readiness, SystemInfo } from '#lib/api/models.js';
import { getHealth, getSystem } from '#lib/api/system.js';

class SystemStore {
  health = $state<Readiness | null>(null);
  info = $state<SystemInfo | null>(null);
  error = $state('');

  async refresh(): Promise<void> {
    try {
      [this.health, this.info] = await Promise.all([getHealth(), getSystem()]);
      this.error = '';
    } catch (err) {
      this.health = null;
      this.error = errorText(err);
    }
  }

  /** Polls while the tab is visible; returns the stop function. */
  watch(intervalMs = 10_000): () => void {
    void this.refresh();
    const timer = setInterval(() => {
      if (document.visibilityState === 'visible') void this.refresh();
    }, intervalMs);
    return () => clearInterval(timer);
  }
}

export const systemStore = new SystemStore();
