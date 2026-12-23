/** Why the listen engine is off, so that what only it can do (captions) is not offered. */
import { listEngines } from '#lib/api/ask.js';
import type { AnalysisStep } from '#lib/api/models.js';

class ListenStore {
  off = $state('');

  async refresh(): Promise<void> {
    try {
      const listen = (await listEngines()).find((e) => e.engine === 'listen');
      this.off = listen && !listen.ready ? (listen.reason ?? 'the listen engine is off') : '';
    } catch {
      // Unknown: the step stays offered and its job says why it failed.
    }
  }

  /** Why this step cannot run now, or ''. */
  stepOff(step: AnalysisStep): string {
    return step === 'caption' ? this.off : '';
  }
}

export const listenStore = new ListenStore();
