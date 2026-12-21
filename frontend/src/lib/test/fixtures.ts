/** Small builders for the workbench tests. */
import type { Annotation, Speaker } from '#lib/api/models.js';

export const annotation = (id: string, over: Partial<Annotation> = {}): Annotation => ({
  id,
  recording_id: 'r1',
  layer: 'label',
  source: 'human',
  start_s: 0,
  end_s: 1,
  label: null,
  label_class_id: null,
  speaker_id: null,
  confidence: null,
  attrs: {},
  created_at: '2026-12-20T00:00:00Z',
  ...over,
});

export const speaker = (id: string, over: Partial<Speaker> = {}): Speaker => ({
  id,
  recording_id: 'r1',
  local_label: 'SPEAKER_00',
  display_name: null,
  identity: null,
  has_embedding: true,
  speech_s: 1,
  segment_count: 1,
  ...over,
});
