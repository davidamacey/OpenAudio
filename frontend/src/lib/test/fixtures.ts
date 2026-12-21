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
  ...over,
});

export const speaker = (id: string, over: Partial<Speaker> = {}): Speaker => ({
  id,
  recording_id: 'r1',
  local_label: 'SPEAKER_00',
  display_name: null,
  identity_id: null,
  speech_s: 1,
  segment_count: 1,
  ...over,
});
