import { listLabelClasses } from '#lib/api/annotations.js';
import { errorText } from '#lib/api/client.js';
import type { LabelClass } from '#lib/api/models.js';

class LabelClassStore {
  list = $state<LabelClass[]>([]);
  error = $state('');

  get(id: string | null | undefined): LabelClass | undefined {
    return this.list.find((c) => c.id === id);
  }

  async refresh(): Promise<void> {
    try {
      this.list = await listLabelClasses();
      this.error = '';
    } catch (err) {
      this.error = errorText(err);
    }
  }
}

export const labelClassStore = new LabelClassStore();
