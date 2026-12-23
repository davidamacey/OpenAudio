import type * as api from './types';
import { http, query } from './client';
import { allPages } from './paging';
import type {
  Annotation,
  AnnotationCreate,
  AnnotationPatch,
  AnnotationSet,
  ImportFormat,
  LabelClass,
  LabelClassInput,
  LabelImportResult,
  Layer,
  Page,
  ReviewItem,
  TranscriptSegment,
} from './models';

export const listAnnotations = (recordingId: string): Promise<Annotation[]> =>
  allPages(
    async (cursor) =>
      (
        await http.get<api.PageAnnotation>(`/recordings/${recordingId}/annotations`, {
          params: query({ cursor, limit: 200 }),
        })
      ).data
  );

export const createAnnotation = async (
  recordingId: string,
  body: AnnotationCreate
): Promise<Annotation> =>
  (await http.post<api.Annotation>(`/recordings/${recordingId}/annotations`, body)).data;

export const patchAnnotation = async (id: string, body: AnnotationPatch): Promise<Annotation> =>
  (await http.patch<api.Annotation>(`/annotations/${id}`, body)).data;

export const deleteAnnotation = async (id: string): Promise<void> => {
  await http.delete(`/annotations/${id}`);
};

export const splitAnnotation = async (id: string, atS: number): Promise<void> => {
  await http.post(`/annotations/${id}/split`, {
    at_s: atS,
  } satisfies api.SplitAt);
};

export const mergeAnnotations = async (ids: string[]): Promise<void> => {
  await http.post('/annotations/merge', {
    ids,
  } satisfies api.MergeIds);
};

export const bulkSet = async (ids: string[], set: AnnotationSet): Promise<void> => {
  await http.post('/annotations/bulk', {
    ids,
    set,
  } satisfies api.BulkRequest);
};

export const bulkDelete = async (ids: string[]): Promise<void> => {
  await http.post('/annotations/bulk', {
    ids,
    delete: true,
  } satisfies api.BulkRequest);
};

/** Mark model labels as reviewed and right. */
export const bulkAccept = async (ids: string[]): Promise<void> => {
  await http.post('/annotations/bulk', {
    ids,
    accept: true,
  } satisfies api.BulkRequest);
};

/** Transcript segments with their word times. */
export const listTranscript = (recordingId: string): Promise<TranscriptSegment[]> =>
  allPages(
    async (cursor) =>
      (
        await http.get<api.PageTranscriptSegment>(`/recordings/${recordingId}/transcript`, {
          params: query({ cursor, limit: 200 }),
        })
      ).data
  );

export const searchLabels = async (q: string, cursor?: string): Promise<Page<ReviewItem>> =>
  (
    await http.get<api.PageReviewItem>('/annotations/search', {
      params: query({ q, cursor, limit: 50 }),
    })
  ).data;

export interface ReviewFilters {
  layer?: Layer | '';
  max_confidence?: number;
  cursor?: string;
  limit?: number;
}

export const listReview = async (filters: ReviewFilters): Promise<Page<ReviewItem>> =>
  (await http.get<api.PageReviewItem>('/review', { params: query(filters) })).data;

export async function importLabels(
  recordingId: string,
  format: ImportFormat,
  file: File,
  layer?: Layer
): Promise<LabelImportResult> {
  const form = new FormData();
  form.append('file', file);
  form.append('format', format);
  if (layer) form.append('layer', layer);
  return (await http.post<api.LabelImportResult>(`/recordings/${recordingId}/labels/import`, form))
    .data;
}

export const listLabelClasses = async (): Promise<LabelClass[]> =>
  (await http.get<api.LabelClass[]>('/label-classes')).data;

export const createLabelClass = async (body: LabelClassInput): Promise<LabelClass> =>
  (await http.post<api.LabelClass>('/label-classes', body)).data;

export const updateLabelClass = async (id: string, body: LabelClassInput): Promise<LabelClass> =>
  (await http.patch<api.LabelClass>(`/label-classes/${id}`, body)).data;

export const deleteLabelClass = async (id: string): Promise<void> => {
  await http.delete(`/label-classes/${id}`);
};
