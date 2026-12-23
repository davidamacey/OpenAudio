/** The server's request bounds, read once before any page draws (the layout waits for them). */
import { errorText } from '#lib/api/client.js';
import type { Limits } from '#lib/api/models.js';
import { getLimits } from '#lib/api/system.js';

class LimitsStore {
  value = $state.raw<Limits | null>(null);
  error = $state('');

  async load(): Promise<void> {
    this.error = '';
    try {
      this.value = await getLimits();
    } catch (err) {
      this.error = errorText(err);
    }
  }

  /** For code that runs inside a page, after the load. */
  get current(): Limits {
    if (!this.value) throw new Error('the limits are not loaded');
    return this.value;
  }
}

export const limitsStore = new LimitsStore();
