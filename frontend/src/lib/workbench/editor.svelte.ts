/**
 * The labels of one recording: every edit is saved at once, in order, and can be undone.
 */
import { SvelteMap, SvelteSet } from 'svelte/reactivity';
import * as annotationsApi from '#lib/api/annotations.js';
import { errorText } from '#lib/api/client.js';
import type {
  Annotation,
  AnnotationCreate,
  AnnotationPatch,
  AnnotationSet,
} from '#lib/api/models.js';
import { diffAnnotations, fieldsOf, isEmpty, type Change } from './history';

export type AnnotationApi = Pick<
  typeof annotationsApi,
  | 'listAnnotations'
  | 'createAnnotation'
  | 'patchAnnotation'
  | 'deleteAnnotation'
  | 'splitAnnotation'
  | 'mergeAnnotations'
  | 'bulkSet'
  | 'bulkDelete'
>;

const HISTORY_LIMIT = 100;

const byTime = (a: Annotation, b: Annotation) => a.start_s - b.start_s || a.id.localeCompare(b.id);

export class AnnotationEditor {
  items = $state.raw<Annotation[]>([]);
  loading = $state(true);
  loadError = $state('');
  saveError = $state('');
  pending = $state(0);
  history = $state.raw<Change[]>([]);
  /** The label being edited. */
  selectedId = $state('');
  /** Labels ticked for a bulk action. */
  checked = new SvelteSet<string>();

  /** An undone delete recreates the label under a new id. */
  #alias = new SvelteMap<string, string>();
  #queue: Promise<unknown> = Promise.resolve();

  constructor(
    readonly recordingId: string,
    private readonly api: AnnotationApi = annotationsApi,
    private readonly onerror: (message: string) => void = () => {}
  ) {}

  get selected(): Annotation | undefined {
    return this.items.find((a) => a.id === this.selectedId);
  }

  get saveState(): 'saving' | 'error' | 'saved' {
    return this.pending ? 'saving' : this.saveError ? 'error' : 'saved';
  }

  /** Takes its turn behind pending saves, so what it reads includes them. */
  load(): Promise<void> {
    const run = this.#queue.then(async () => {
      this.loadError = '';
      try {
        this.#set(await this.api.listAnnotations(this.recordingId));
      } catch (err) {
        this.loadError = errorText(err);
      } finally {
        this.loading = false;
      }
    });
    this.#queue = run;
    return run;
  }

  select(id: string): void {
    this.selectedId = id;
  }

  create(body: AnnotationCreate): Promise<Annotation | undefined> {
    return this.#save(async () => {
      const made = await this.api.createAnnotation(this.recordingId, body);
      this.#apply([...this.items, made]);
      this.selectedId = made.id;
      return made;
    });
  }

  update(id: string, patch: AnnotationPatch): Promise<unknown> {
    return this.#save(async () => {
      const at = this.#resolve(id);
      const before = this.items;
      // Shown at once; put back if the server refuses.
      this.#set(before.map((a) => (a.id === at ? { ...a, ...patch } : a)));
      try {
        const saved = await this.api.patchAnnotation(at, patch);
        const after = before.map((a) => (a.id === at ? saved : a));
        this.#remember(diffAnnotations(before, after));
        this.#set(after);
      } catch (err) {
        this.#set(before);
        throw err;
      }
    });
  }

  remove(ids: string[]): Promise<unknown> {
    return this.#save(async () => {
      const gone = ids.map((id) => this.#resolve(id));
      if (gone.length === 1) await this.api.deleteAnnotation(gone[0]);
      else await this.api.bulkDelete(gone);
      this.#apply(this.items.filter((a) => !gone.includes(a.id)));
    });
  }

  split(id: string, atS: number): Promise<unknown> {
    return this.#reload(() => this.api.splitAnnotation(this.#resolve(id), atS));
  }

  merge(ids: string[]): Promise<unknown> {
    return this.#reload(() => this.api.mergeAnnotations(ids.map((id) => this.#resolve(id))));
  }

  bulkSet(ids: string[], set: AnnotationSet): Promise<unknown> {
    return this.#reload(() =>
      this.api.bulkSet(
        ids.map((id) => this.#resolve(id)),
        set
      )
    );
  }

  undo(): Promise<unknown> {
    return this.#save(async () => {
      const change = this.history.at(-1);
      if (!change) return;
      if (change.added.length) {
        const ids = change.added.map((a) => this.#resolve(a.id));
        if (ids.length === 1) await this.api.deleteAnnotation(ids[0]);
        else await this.api.bulkDelete(ids);
      }
      for (const old of change.changed) {
        await this.api.patchAnnotation(this.#resolve(old.id), fieldsOf(old));
      }
      for (const old of change.removed) {
        const made = await this.api.createAnnotation(this.recordingId, fieldsOf(old));
        this.#alias.set(old.id, made.id);
      }
      this.history = this.history.slice(0, -1);
      this.#set(await this.api.listAnnotations(this.recordingId));
    });
  }

  #resolve(id: string): string {
    let at = id;
    while (this.#alias.has(at)) at = this.#alias.get(at)!;
    return at;
  }

  #set(items: Annotation[]): void {
    this.items = [...items].sort(byTime);
    const ids = new SvelteSet(items.map((a) => a.id));
    for (const id of this.checked) if (!ids.has(id)) this.checked.delete(id);
    if (!ids.has(this.selectedId)) this.selectedId = '';
  }

  #apply(after: Annotation[]): void {
    this.#remember(diffAnnotations(this.items, after));
    this.#set(after);
  }

  #remember(change: Change): void {
    if (!isEmpty(change)) this.history = [...this.history, change].slice(-HISTORY_LIMIT);
  }

  /** For edits whose result only the server knows. */
  #reload(edit: () => Promise<void>): Promise<unknown> {
    return this.#save(async () => {
      await edit();
      this.#apply(await this.api.listAnnotations(this.recordingId));
    });
  }

  /** Edits run one at a time, in the order they were made. */
  #save<T>(edit: () => Promise<T>): Promise<T | undefined> {
    this.pending++;
    const run = this.#queue.then(async () => {
      try {
        const result = await edit();
        this.saveError = '';
        return result;
      } catch (err) {
        this.saveError = errorText(err);
        this.onerror(this.saveError);
        return undefined;
      } finally {
        this.pending--;
      }
    });
    this.#queue = run;
    return run;
  }
}
