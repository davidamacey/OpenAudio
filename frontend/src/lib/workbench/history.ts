/** What an edit changed, so it can be taken back. */
import type { Annotation, AnnotationCreate } from '#lib/api/models.js';

export interface Change {
  added: Annotation[];
  removed: Annotation[];
  /** The values before the edit. */
  changed: Annotation[];
}

const FIELDS = [
  'layer',
  'start_s',
  'end_s',
  'label',
  'label_class_id',
  'speaker_id',
] as const satisfies (keyof Annotation)[];

export function fieldsOf(a: Annotation): AnnotationCreate {
  return Object.fromEntries(FIELDS.map((f) => [f, a[f]])) as unknown as AnnotationCreate;
}

export function diffAnnotations(before: Annotation[], after: Annotation[]): Change {
  const was = new Map(before.map((a) => [a.id, a]));
  const is = new Map(after.map((a) => [a.id, a]));
  return {
    added: after.filter((a) => !was.has(a.id)),
    removed: before.filter((a) => !is.has(a.id)),
    changed: before.filter((a) => {
      const now = is.get(a.id);
      return !!now && FIELDS.some((f) => now[f] !== a[f]);
    }),
  };
}

export const isEmpty = (c: Change): boolean =>
  !c.added.length && !c.removed.length && !c.changed.length;
