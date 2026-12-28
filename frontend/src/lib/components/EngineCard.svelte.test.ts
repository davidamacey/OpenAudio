// @vitest-environment jsdom
import { expect, it } from 'vitest';
import type { EngineInfo } from '#lib/api/models.js';
import { mountUi } from '#lib/test/mountUi.js';
import EngineCard from './EngineCard.svelte';

const engine = (more: Partial<EngineInfo>): EngineInfo => ({
  name: 'main',
  shared: false,
  answers: true,
  problem: null,
  version: '1.2.3',
  card: 'Card A',
  memory_total_mb: 12288,
  serves: ['transcription', 'noise'],
  loaded_models: [],
  queued: 0,
  ...more,
});

const shown = (engines: EngineInfo[]): string[] =>
  [...mountUi(EngineCard as never, { engines }).querySelectorAll('li')].map((row) =>
    (row.textContent ?? '').replace(/\s+/g, ' ').trim()
  );

it('shows what one engine does, by the names used elsewhere', () => {
  expect(shown([engine({ queued: 2, loaded_models: ['whisper', 'diar'] })])).toEqual([
    'Answers Engine Transcript, Background noise Card A, 12.0 GB; 2 waiting; version 1.2.3 Loaded: whisper, diar',
  ]);
});

it('tells the engine that is down from the one that works', () => {
  const away = engine({ name: 'sound', answers: false, problem: 'it cannot be reached' });
  const [first, second] = shown([engine({}), away]);
  expect(first).toMatch(/^Answers First engine Transcript/);
  expect(second).toBe(
    'No answer Second engine, for Clean and Extract it cannot be reached. Its jobs wait for up to 15 minutes, then fail.'
  );
});

it('says who manages a shared engine, also when it is down or has no models', () => {
  const [idle] = shown([engine({ shared: true, serves: [] })]);
  expect(idle).toMatch(/^Answers OpenTranscribe's engine/);
  expect(idle).toContain('No model for this app is installed.');
  expect(idle).toContain('OpenTranscribe installs, removes and pauses its models');
  const away = engine({ shared: true, answers: false, problem: 'it cannot be reached' });
  expect(shown([away])[0]).toContain('OpenTranscribe installs, removes and pauses its models');
  expect(shown([engine({})])[0]).not.toContain('OpenTranscribe');
});

it('says that an engine without models has nothing to do, and that there may be none', () => {
  expect(shown([engine({ name: 'sound', serves: ['enhance', 'separation'] })])[0]).toContain(
    'Clean, Extract'
  );
  expect(shown([engine({ serves: [] })])[0]).toContain('No model is installed.');
  expect(shown([])).toEqual(['Not set up on this install.']);
});
