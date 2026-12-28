// @vitest-environment jsdom
import { afterEach, expect, it } from 'vitest';
import type { SystemInfo } from '#lib/api/models.js';
import { systemStore } from '#lib/stores/system.svelte.js';
import { mountUi } from '#lib/test/mountUi.js';
import SoundToolOff from './SoundToolOff.svelte';

const text = (shared: boolean): string => {
  const main = { name: 'main', shared, answers: true, serves: [], loaded_models: [], queued: 0 };
  systemStore.info = { engines: [main] } as unknown as SystemInfo;
  const props = { id: 'off', name: 'Cleaning', reason: 'no noise removal' };
  return mountUi(SoundToolOff as never, props).textContent ?? '';
};

afterEach(() => {
  systemStore.info = null;
});

it('names our own commands for an engine of our own', () => {
  expect(text(false)).toContain('./openaudio.sh engine-models');
});

it('sends to OpenTranscribe for a shared engine, whose models nobody installs here', () => {
  const said = text(true);
  expect(said).toContain('model library');
  expect(said).not.toContain('openaudio.sh');
});
