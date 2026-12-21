import { http, query } from './client';
import { allPages } from './paging';
import type {
  Annotation,
  AnnotationCreate,
  AnnotationPatch,
  AnnotationSet,
  ImportFormat,
  Job,
  LabelClass,
  LabelClassInput,
  Layer,
  Page,
} from './models';

export const listAnnotations = (recordingId: string): Promise<Annotation[]> =>
  allPages(
    async (cursor) =>
      (
        await http.get(`/recordings/${recordingId}/annotations`, {
          params: query({ cursor, limit: 200 }),
        })
      ).data
  );

export const createAnnotation = async (
  recordingId: string,
  body: AnnotationCreate
): Promise<Annotation> => (await http.post(`/recordings/${recordingId}/annotations`, body)).data;

export const patchAnnotation = async (id: string, body: AnnotationPatch): Promise<Annotation> =>
  (await http.patch(`/annotations/${id}`, body)).data;

export const deleteAnnotation = async (id: string): Promise<void> => {
  await http.delete(`/annotations/${id}`);
};

export const splitAnnotation = async (id: string, atS: number): Promise<void> => {
  await http.post(`/annotations/${id}/split`, { at_s: atS });
};

export const mergeAnnotations = async (ids: string[]): Promise<void> => {
  await http.post('/annotations/merge', { ids });
};

export const bulkSet = async (ids: string[], set: AnnotationSet): Promise<void> => {
  await http.post('/annotations/bulk', { ids, set });
};

export const bulkDelete = async (ids: string[]): Promise<void> => {
  await http.post('/annotations/bulk', { ids, delete: true });
};

export interface ReviewFilters {
  layer?: Layer | '';
  max_confidence?: number;
  cursor?: string;
  limit?: number;
}

export const listReview = async (filters: ReviewFilters): Promise<Page<Annotation>> =>
  (await http.get('/review', { params: query(filters) })).data;

export async function importLabels(
  recordingId: string,
  format: ImportFormat,
  file: File
): Promise<Job> {
  const form = new FormData();
  form.append('file', file);
  form.append('format', format);
  return (await http.post(`/recordings/${recordingId}/labels/import`, form)).data;
}

export const listLabelClasses = async (): Promise<LabelClass[]> =>
  (await http.get('/label-classes')).data.items;

export const createLabelClass = async (body: LabelClassInput): Promise<LabelClass> =>
  (await http.post('/label-classes', body)).data;

export const updateLabelClass = async (id: string, body: LabelClassInput): Promise<LabelClass> =>
  (await http.patch(`/label-classes/${id}`, body)).data;

export const deleteLabelClass = async (id: string): Promise<void> => {
  await http.delete(`/label-classes/${id}`);
};
