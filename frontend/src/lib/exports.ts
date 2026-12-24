import type { ExportFormat, ExportKind, Layer } from './api/models';

export const KINDS: { value: ExportKind; label: string; hint: string }[] = [
  { value: 'labels', label: 'Labels', hint: 'Regions, speakers and transcript as text files' },
  { value: 'audio', label: 'Audio', hint: 'The whole recording or the selected range' },
  { value: 'stems', label: 'Extracted sounds', hint: 'Stems and residuals of the recording, ZIP' },
  { value: 'speaker_clips', label: 'Speaker clips', hint: 'Every turn of each speaker, ZIP' },
  {
    value: 'voice_dataset',
    label: 'Voice clip set',
    hint: 'One speaker: a WAV per turn with its transcript, ZIP',
  },
  { value: 'collection', label: 'Whole collection', hint: 'Audio and all labels, ZIP' },
];

const zip: { value: ExportFormat; label: string }[] = [{ value: 'zip', label: 'ZIP' }];
const audio: { value: ExportFormat; label: string }[] = [
  { value: 'wav', label: 'WAV' },
  { value: 'flac', label: 'FLAC' },
  { value: 'mp3', label: 'MP3' },
];

export const FORMATS: Record<ExportKind, { value: ExportFormat; label: string }[]> = {
  labels: [
    { value: 'rttm', label: 'RTTM' },
    { value: 'audacity', label: 'Audacity' },
    { value: 'csv', label: 'CSV' },
    { value: 'json', label: 'JSON' },
    { value: 'srt', label: 'SRT' },
    { value: 'vtt', label: 'VTT' },
    { value: 'textgrid', label: 'TextGrid' },
  ],
  audio,
  stems: zip,
  speaker_clips: zip,
  voice_dataset: zip,
  collection: zip,
};

/** The kinds that make sense for what is being exported. */
export function kindsFor(recordings: number, collection: boolean): typeof KINDS {
  return KINDS.filter((k) => {
    if (k.value === 'collection') return collection;
    if (k.value === 'voice_dataset') return recordings === 1;
    return recordings > 0;
  });
}

export const LAYERS: { value: Layer; label: string }[] = [
  { value: 'label', label: 'My labels' },
  { value: 'speaker', label: 'Speakers' },
  { value: 'transcript', label: 'Transcript' },
  { value: 'language', label: 'Language' },
  { value: 'caption', label: 'Captions' },
  { value: 'speech', label: 'Speech' },
  { value: 'overlap', label: 'Overlap' },
  { value: 'event', label: 'Sound events' },
  { value: 'emotion', label: 'Emotion' },
];

export const LAYER_LABEL = Object.fromEntries(LAYERS.map((l) => [l.value, l.label])) as Record<
  Layer,
  string
>;

/** A label of a layer the screen does not offer, such as an old result, is not shown. */
export const isOffered = (annotation: { layer: Layer }): boolean =>
  Object.hasOwn(LAYER_LABEL, annotation.layer);

/** Formats that only carry some layers. */
export function layersFor(format: ExportFormat): Layer[] {
  if (format === 'rttm') return ['speaker'];
  if (format === 'srt' || format === 'vtt') return ['transcript', 'label'];
  return LAYERS.map((l) => l.value);
}
