import type { ExportFormat, ExportKind, Layer } from './api/models';

export const KINDS: { value: ExportKind; label: string; hint: string }[] = [
  { value: 'labels', label: 'Labels', hint: 'Regions, speakers and transcript as text files' },
  { value: 'audio', label: 'Audio', hint: 'The whole recording or the selected range' },
  { value: 'stems', label: 'Extracted sounds', hint: 'Stems and residuals of this recording' },
  {
    value: 'speaker_clips',
    label: 'Voice clips',
    hint: 'One WAV per speaking turn with its transcript, in a ZIP',
  },
  { value: 'collection', label: 'Everything', hint: 'Audio and all labels, in a ZIP' },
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
  audio: [
    { value: 'wav', label: 'WAV' },
    { value: 'flac', label: 'FLAC' },
    { value: 'mp3', label: 'MP3' },
  ],
  stems: [
    { value: 'wav', label: 'WAV' },
    { value: 'flac', label: 'FLAC' },
    { value: 'mp3', label: 'MP3' },
  ],
  speaker_clips: [{ value: 'zip', label: 'ZIP' }],
  collection: [{ value: 'zip', label: 'ZIP' }],
};

export const LAYERS: { value: Layer; label: string }[] = [
  { value: 'label', label: 'My labels' },
  { value: 'speaker', label: 'Speakers' },
  { value: 'transcript', label: 'Transcript' },
  { value: 'speech', label: 'Speech' },
  { value: 'overlap', label: 'Overlap' },
  { value: 'event', label: 'Sound events' },
  { value: 'emotion', label: 'Emotion' },
];

export const LAYER_LABEL = Object.fromEntries(LAYERS.map((l) => [l.value, l.label])) as Record<
  Layer,
  string
>;

/** Formats that only carry some layers. */
export function layersFor(format: ExportFormat): Layer[] {
  if (format === 'rttm') return ['speaker'];
  if (format === 'srt' || format === 'vtt') return ['transcript', 'label'];
  return LAYERS.map((l) => l.value);
}
