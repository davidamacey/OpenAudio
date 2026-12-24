// @vitest-environment jsdom
import { afterEach, expect, it } from 'vitest';
import type { Readiness } from '#lib/api/models.js';
import { systemStore } from '#lib/stores/system.svelte.js';
import { mountUi } from '#lib/test/mountUi.js';
import StatusChips from './StatusChips.svelte';

type State = Readiness['status'];

afterEach(() => {
  systemStore.health = null;
});

it.each<[State, State, string]>([
  ['ok', 'ok', 'Ready'],
  ['ok', 'degraded', 'Limited: engine'],
  ['fail', 'degraded', 'Not ready: database'],
])('a database that is %s and an engine that is %s read "%s"', (database, engine, text) => {
  systemStore.health = {
    status: 'ok',
    checks: { database: { status: database }, engine: { status: engine } },
  };
  expect(mountUi(StatusChips, {}).textContent?.trim()).toBe(text);
});
