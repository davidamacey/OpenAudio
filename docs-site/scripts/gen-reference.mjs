// Writes two pages from the repository's own files, so they cannot drift from the code:
//   docs/api-reference/routes.md  from backend/openapi.json (the exported API contract)
//   docs/models/overview.md       from models/manifest.yaml (the model store)
// Runs before every `npm start` and `npm run build`. The output is committed, and the docs workflow fails
// when a committed page differs from what the sources give.
import {readFileSync, writeFileSync} from 'node:fs';
import yaml from 'js-yaml';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const write = (path, lines) => writeFileSync(new URL(path, import.meta.url), lines.join('\n'));
// Keep braces, angle brackets and pipes literal in a Markdown table cell that is also parsed as MDX.
const cell = (text) => text.replace(/[|<>{}]/g, (c) => `&#${c.charCodeAt(0)};`);
const generatedFrom = (source) =>
  `This page is generated from \`${source}\` by \`docs-site/scripts/gen-reference.mjs\`. Do not edit it by hand.`;

const contract = JSON.parse(read('../../backend/openapi.json'));

const METHODS = ['get', 'post', 'put', 'patch', 'delete'];
const TAGS = {
  recordings: 'Recordings',
  work: 'Work on a recording (returns a job)',
  labels: 'Labels and transcripts',
  speakers: 'Speakers and identities',
  collections: 'Collections',
  understanding: 'Search, clips, quality, voice and questions',
  jobs: 'Jobs and exports',
  system: 'System, models and settings',
  tool: 'Tool API (/v1)',
};

const groups = new Map(Object.keys(TAGS).map((tag) => [tag, []]));
for (const [path, item] of Object.entries(contract.paths)) {
  for (const method of METHODS) {
    const operation = item[method];
    if (!operation) continue;
    const tag = operation.tags?.[0] ?? 'system';
    if (!groups.has(tag)) groups.set(tag, []);
    const note = (operation.description || operation.summary || '').split('\n\n')[0].replace(/\s+/g, ' ').trim();
    groups.get(tag).push(`| ${method.toUpperCase()} | \`${path}\` | ${cell(note)} |`);
  }
}

const sections = [...groups]
  .filter(([, rows]) => rows.length)
  .map(([tag, rows]) =>
    [`## ${TAGS[tag] ?? tag}`, '', '| Method | Path | What it does |', '| --- | --- | --- |', ...rows].join('\n'),
  );

write('../docs/api-reference/routes.md', [
  '---',
  'sidebar_position: 2',
  '---',
  '',
  '# Route table',
  '',
  generatedFrom('backend/openapi.json'),
  '',
  `Every route of API version ${contract.info.version}. Request and response fields are in the interactive`,
  'reference of a running instance at `http://localhost:5474/docs`. See the [overview](./overview.md) for',
  'authentication, paging, errors and jobs.',
  '',
  sections.join('\n\n'),
  '',
]);

// What the code does with each entry: what it is for, and where the model catalog
// (backend/app/ml/catalog.py) runs it. A manifest entry without a row here fails the build.
const NOT_LOADED = 'Not loaded';
const USE = {
  dpdfnet: ['Noise removal', 'CPU'],
  'silero-vad': ['Speech detection', 'CPU'],
  'ced-base': ['Sound events', 'GPU'],
  'ced-labels': ['Class names for CED', 'data file'],
  'ast-audioset': ['Fallback sound tagger', NOT_LOADED],
  'pyannote-community-1': ['Who spoke when', 'GPU'],
  'wespeaker-resnet34-LM': ['Speaker embeddings; the pyannote pipeline carries its own', NOT_LOADED],
  'emotion2vec-plus-large': ['Emotion', 'GPU'],
  'parakeet-tdt-0.6b-v3': ['Transcription, 25 European languages', 'GPU'],
  'whisper-large-v3-turbo': ['Transcription, other languages', 'GPU'],
  'sam-audio-small': ['Extract by description (default)', 'GPU'],
  'sam-audio-base': ['Extract by description (finer)', 'GPU'],
  'sam-audio-judge': ['SAM Audio re-ranker', NOT_LOADED],
  'pe-a-frame-large': ['SAM Audio span predictor', NOT_LOADED],
  'laion-clap-checkpoints': ['SAM Audio re-ranker checkpoint', NOT_LOADED],
  'imagebind-huge': ['SAM Audio re-ranker', NOT_LOADED],
  't5-base': ['Text encoder of SAM Audio', 'GPU'],
  'roberta-base': ['Needed by the laion_clap package', 'support file'],
  'bert-base-uncased': ['Tokenizer for the laion_clap package', 'support file'],
  'bart-base': ['Tokenizer for the laion_clap package', 'support file'],
  'speechbrain-lid-voxlingua107': ['Language of each turn', 'GPU'],
  'clap2-large': ['Search by description', 'GPU; query text on CPU'],
  'clap2-small': ['Smaller search model', NOT_LOADED],
  'audiobox-aesthetics': ['Quality scores', 'GPU'],
  'df-arena-1b': ['Synthetic voice hint', 'GPU'],
  'wav2vec2-xls-r-1b-config': ['Configuration for DF Arena', 'data file'],
  'voxtral-mini-3b': ['"Listen" questions and captions', 'GPU'],
  'gemma-4-e2b-it': ['Fallback for Voxtral', NOT_LOADED],
};

const manifest = yaml.load(read('../../models/manifest.yaml'));
const bytes = (model) =>
  model.snapshots.flatMap((snapshot) => snapshot.files).reduce((sum, file) => sum + file.size, 0);
const size = (n) => {
  if (n >= 1e9) return `${(n / 1e9).toFixed(1)} GB`;
  return n >= 1e6 ? `${Math.round(n / 1e6)} MB` : 'under 1 MB';
};
const total = (models) => size(models.reduce((sum, model) => sum + bytes(model), 0));
const card = (id) => `https://github.com/davidamacey/OpenAudio/blob/main/models/cards/${id}.md`;

const rows = manifest.models.map((model) => {
  const use = USE[model.id];
  if (!use) throw new Error(`models/manifest.yaml entry ${model.id} has no row in gen-reference.mjs`);
  const name = `[${model.id}](${card(model.id)})${model.on_demand ? ' (on demand)' : ''}`;
  return `| ${name} | ${model.task} | ${use[0]} | ${size(bytes(model))} | ${cell(model.licence)} | ${model.gated ? 'yes' : 'no'} | ${use[1]} |`;
});

write('../docs/models/overview.md', [
  '---',
  'sidebar_position: 1',
  '---',
  '',
  '# Models',
  '',
  generatedFrom('models/manifest.yaml'),
  '',
  `The default download is ${total(manifest.models.filter((m) => !m.on_demand))}. Entries marked "on demand" add`,
  `${total(manifest.models.filter((m) => m.on_demand))} and are fetched only with \`--only\`. See`,
  '[Download the models](../installation/download-models.md).',
  '',
  'Each model keeps its own licence. Some are non-commercial. Read the card before you use the output',
  'commercially.',
  '',
  '| Model (card) | Task | Used for | Size | Licence | Gated | Runs on |',
  '| --- | --- | --- | --- | --- | --- | --- |',
  ...rows,
  '',
  '"Not loaded" means the download includes the files, or offers them, but the current code does not load them.',
  '',
  '## Not in the store',
  '',
  'These ship inside the images or run elsewhere:',
  '',
  '| Model or tool | Used for | Licence | Runs on |',
  '| --- | --- | --- | --- |',
  '| Distill-MOS | Speech quality score | MIT | CPU, inside the GPU worker |',
  '| Olaf | Clip finding and duplicates (audio fingerprints) | AGPL-3.0 | CPU |',
  '| Praat (Parselmouth) | Voice measurements | GPL-3.0 | CPU |',
  '| Your language model (`TEXT_LLM_URL`) | "Read" questions | yours | your server |',
  '| Your OpenTranscribe server | Transcription, when configured | yours | your server |',
  '',
]);
