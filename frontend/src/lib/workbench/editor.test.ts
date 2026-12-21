import { describe, expect, it, vi } from 'vitest';
import type { Annotation, AnnotationCreate, AnnotationPatch } from '#lib/api/models.js';
import { AnnotationEditor, type AnnotationApi } from './editor.svelte';
import { annotation } from '#lib/test/fixtures.js';

/** An in-memory server with the semantics of section 3.5. */
function server(initial: Annotation[] = []) {
  let rows = [...initial];
  let next = 100;
  const api = {
    listAnnotations: vi.fn(async () => rows.map((r) => ({ ...r }))),
    createAnnotation: vi.fn(async (_: string, body: AnnotationCreate) => {
      const made = annotation(String(next++), body);
      rows.push(made);
      return { ...made };
    }),
    patchAnnotation: vi.fn(async (id: string, patch: AnnotationPatch) => {
      rows = rows.map((r) => (r.id === id ? { ...r, ...patch } : r));
      return { ...rows.find((r) => r.id === id)! };
    }),
    deleteAnnotation: vi.fn(async (id: string) => {
      rows = rows.filter((r) => r.id !== id);
    }),
    splitAnnotation: vi.fn(async (id: string, at: number) => {
      const row = rows.find((r) => r.id === id)!;
      rows.push({ ...row, id: String(next++), start_s: at });
      row.end_s = at;
    }),
    mergeAnnotations: vi.fn(),
    bulkSet: vi.fn(),
    bulkDelete: vi.fn(async (ids: string[]) => {
      rows = rows.filter((r) => !ids.includes(r.id));
    }),
  } satisfies AnnotationApi;
  return { api, rows: () => rows };
}

const spans = (editor: AnnotationEditor) => editor.items.map((a) => [a.start_s, a.end_s]);

async function loaded(initial: Annotation[]) {
  const s = server(initial);
  const editor = new AnnotationEditor('r1', s.api);
  await editor.load();
  return { ...s, editor };
}

describe('AnnotationEditor', () => {
  it('saves a new label and takes it back', async () => {
    const { editor, rows } = await loaded([]);
    await editor.create({ layer: 'label', start_s: 1, end_s: 2, label: 'cough' });
    expect(rows()).toHaveLength(1);
    expect(editor.saveState).toBe('saved');
    await editor.undo();
    expect(rows()).toHaveLength(0);
    expect(editor.history).toHaveLength(0);
  });

  it('puts an edit back when the server refuses it', async () => {
    const { editor, api } = await loaded([annotation('1', { label: 'old' })]);
    api.patchAnnotation.mockRejectedValueOnce(new Error('nope'));
    await editor.update('1', { label: 'new' });
    expect(editor.items[0].label).toBe('old');
    expect(editor.saveState).toBe('error');
    expect(editor.history).toHaveLength(0);
  });

  it('undoes a delete, and an earlier edit of the recreated label still applies', async () => {
    const { editor, rows } = await loaded([annotation('1', { label: 'a' })]);
    await editor.update('1', { label: 'b' });
    await editor.remove(['1']);
    await editor.undo();
    expect(rows()[0].label).toBe('b');
    expect(rows()[0].id).not.toBe('1');
    await editor.undo();
    expect(rows()[0].label).toBe('a');
  });

  it('undoes a split in one step', async () => {
    const { editor } = await loaded([annotation('1', { start_s: 0, end_s: 4 })]);
    await editor.split('1', 1);
    expect(spans(editor)).toEqual([
      [0, 1],
      [1, 4],
    ]);
    await editor.undo();
    expect(spans(editor)).toEqual([[0, 4]]);
  });

  it('runs quick edits in the order they were made', async () => {
    const { editor, api, rows } = await loaded([annotation('1')]);
    const patch = api.patchAnnotation.getMockImplementation()!;
    api.patchAnnotation.mockImplementationOnce(async (id, body) => {
      await new Promise((r) => setTimeout(r, 10));
      return patch(id, body);
    });
    const first = editor.update('1', { label: 'first' });
    const second = editor.update('1', { label: 'second' });
    expect(editor.saveState).toBe('saving');
    await Promise.all([first, second]);
    expect(rows()[0].label).toBe('second');
  });

  it('does not let a slow reload undo an edit made while it ran', async () => {
    const { editor, api } = await loaded([annotation('1', { label: 'old' })]);
    const list = api.listAnnotations.getMockImplementation()!;
    api.listAnnotations.mockImplementationOnce(async () => {
      // Read before the edit, delivered after it.
      const stale = await list();
      await new Promise((r) => setTimeout(r, 10));
      return stale;
    });
    const reloading = editor.load();
    const saving = editor.update('1', { label: 'new' });
    await Promise.all([reloading, saving]);
    expect(editor.items[0].label).toBe('new');
  });
});
