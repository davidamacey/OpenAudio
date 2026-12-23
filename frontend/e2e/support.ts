/**
 * The tests run against a live library. Each test makes its own recordings, and whatever it adds
 * goes through `Library`, which takes it out when the test ends, passed or failed (Playwright runs a
 * fixture's teardown either way, https://playwright.dev/docs/test-fixtures).
 */
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import {
  test as base,
  expect,
  type APIRequestContext,
  type Locator,
  type Page,
} from '@playwright/test';

export { expect };

/** How long one job may take, cold model load included. */
export const JOB_TIMEOUT = 8 * 60_000;

export interface Made {
  id: string;
  name: string;
}

let serial = 0;
export const uniqueName = (what: string): string => `e2e ${what} ${Date.now()}-${++serial}`;

/** Mono 16-bit WAV: one-second tones with half-second silences. */
export function toneWav(seconds = 8, rate = 16_000): Buffer {
  const samples = seconds * rate;
  const out = Buffer.alloc(44 + samples * 2);
  out.write('RIFF', 0);
  out.writeUInt32LE(36 + samples * 2, 4);
  out.write('WAVEfmt ', 8);
  out.writeUInt32LE(16, 16);
  out.writeUInt16LE(1, 20);
  out.writeUInt16LE(1, 22);
  out.writeUInt32LE(rate, 24);
  out.writeUInt32LE(rate * 2, 28);
  out.writeUInt16LE(2, 32);
  out.writeUInt16LE(16, 34);
  out.write('data', 36);
  out.writeUInt32LE(samples * 2, 40);
  for (let i = 0; i < samples; i++) {
    const sounding = (i / rate) % 1.5 < 1;
    const value = sounding ? Math.sin((2 * Math.PI * 440 * i) / rate) * 8000 : 0;
    out.writeInt16LE(Math.round(value), 44 + i * 2);
  }
  return out;
}

/**
 * The server keeps one original per content hash, so a test file gets a few random inaudible
 * samples at its end. Without this a test could reuse, then delete, somebody's recording.
 */
export function unique(wav: Buffer): Buffer {
  const out = Buffer.from(wav);
  for (let at = out.length - 16; at < out.length; at += 2) {
    out.writeInt16LE(Math.floor(Math.random() * 7) - 3, at);
  }
  return out;
}

export function speechWav(): Buffer {
  const path = resolve(process.env.E2E_SPEECH_FILE ?? '../samples/diarization/english_speech.wav');
  if (!existsSync(path)) {
    throw new Error(
      `No speech sample at ${path}; run scripts/download-samples.py or set E2E_SPEECH_FILE`
    );
  }
  return readFileSync(path);
}

export async function finishJob(request: APIRequestContext, id: string): Promise<void> {
  await expect
    .poll(async () => (await (await request.get(`/api/v1/jobs/${id}`)).json()).status, {
      timeout: JOB_TIMEOUT,
    })
    .toBe('succeeded');
}

export async function analyze(
  request: APIRequestContext,
  id: string,
  steps: string[]
): Promise<void> {
  const res = await request.post(`/api/v1/recordings/${id}/analyze`, { data: { steps } });
  expect(res.status(), await res.text()).toBe(202);
  await finishJob(request, (await res.json()).id);
}

export async function labels(request: APIRequestContext, id: string) {
  const res = await request.get(`/api/v1/recordings/${id}/annotations?layer=label&limit=200`);
  return (await res.json()).items as { start_s: number; end_s: number; label: string | null }[];
}

/** In the order things are deleted: identities go while the speakers still name them. */
const KINDS = ['identities', 'collections', 'label-classes', 'recordings'] as const;
type Kind = (typeof KINDS)[number];

async function list(request: APIRequestContext, kind: Kind, q?: string): Promise<Made[]> {
  const items: Made[] = [];
  let cursor: string | null = null;
  do {
    const params: Record<string, string | number> = { limit: 200 };
    if (q) params.q = q;
    if (cursor) params.cursor = cursor;
    const res = await request.get(`/api/v1/${kind}`, { params });
    expect(res.status(), await res.text()).toBe(200);
    const body = await res.json();
    if (Array.isArray(body)) return body;
    items.push(...body.items);
    cursor = body.next_cursor;
  } while (cursor);
  return items;
}

export class Library {
  private readonly ids: Record<Kind, Set<string>> = {
    identities: new Set(),
    collections: new Set(),
    'label-classes': new Set(),
    recordings: new Set(),
  };
  private readonly names: [Kind, string][] = [];
  private readonly restores: (() => Promise<unknown>)[] = [];

  private constructor(
    private readonly request: APIRequestContext,
    /** Identities the library already held: never deleted. */
    private readonly identitiesBefore: Set<string>
  ) {}

  static async open(request: APIRequestContext): Promise<Library> {
    const identities = await list(request, 'identities');
    return new Library(request, new Set(identities.map((i) => i.id)));
  }

  async upload(wav: Buffer, what: string): Promise<Made> {
    const name = uniqueName(what);
    const res = await this.request.post('/api/v1/recordings', {
      multipart: {
        file: { name: `${name}.wav`, mimeType: 'audio/wav', buffer: unique(wav) },
        analyze: 'false',
      },
    });
    expect(res.status(), await res.text()).toBe(202);
    const { recording } = await res.json();
    this.ids.recordings.add(recording.id);
    const path = `/api/v1/recordings/${recording.id}`;
    await expect
      .poll(async () => (await (await this.request.get(path)).json()).status, {
        timeout: JOB_TIMEOUT,
      })
      .toBe('ready');
    return { id: recording.id, name: recording.name };
  }

  async collection(name: string, recordingIds: string[]): Promise<Made> {
    const res = await this.request.post('/api/v1/collections', { data: { name } });
    expect(res.status(), await res.text()).toBe(201);
    const { id } = await res.json();
    this.ids.collections.add(id);
    const added = await this.request.post(`/api/v1/collections/${id}/recordings`, {
      data: { ids: recordingIds },
    });
    expect(added.status(), await added.text()).toBe(200);
    return { id, name };
  }

  /** Something the page is about to make, found by its (unique) name when the test ends. */
  named(kind: Kind, name: string): void {
    this.names.push([kind, name]);
  }

  /** Put back a setting the test is about to change. */
  restore(undo: () => Promise<unknown>): void {
    this.restores.push(undo);
  }

  async empty(): Promise<void> {
    for (const undo of this.restores) await undo();
    for (const [kind, name] of this.names) {
      for (const item of await list(this.request, kind, name)) {
        if (item.name.includes(name)) this.ids[kind].add(item.id);
      }
    }
    // Grouping a collection and naming a speaker make identities too.
    for (const id of this.ids.recordings) {
      const res = await this.request.get(`/api/v1/recordings/${id}/speakers`);
      if (!res.ok()) continue; // the test deleted the recording itself
      for (const speaker of await res.json()) {
        const identity = speaker.identity?.id;
        if (identity && !this.identitiesBefore.has(identity)) this.ids.identities.add(identity);
      }
    }
    const left: string[] = [];
    for (const kind of KINDS) {
      for (const id of this.ids[kind]) {
        // Deleting a recording also deletes the versions made from it.
        const res = await this.request.delete(`/api/v1/${kind}/${id}`);
        if (!res.ok() && res.status() !== 404) left.push(`${kind}/${id}: ${res.status()}`);
      }
    }
    expect(left, 'left in the library').toEqual([]);
  }
}

export const test = base.extend<{ library: Library; tone: Made; speech: Made }>({
  library: async ({ request }, use) => {
    const library = await Library.open(request);
    await use(library);
    await library.empty();
  },
  tone: async ({ library }, use) => {
    await use(await library.upload(toneWav(), 'tone'));
  },
  speech: async ({ library }, use) => {
    await use(await library.upload(speechWav(), 'speech'));
  },
});

/** Open the workbench on a tab and wait until the audio is playable. */
export async function openRecording(page: Page, made: Made, tab = 'labels'): Promise<void> {
  await page.goto(`/r/${made.id}?tab=${tab}`);
  await expect(page.getByRole('heading', { level: 1, name: made.name })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Play', exact: true }).first()).toBeEnabled();
}

export async function succeeded(scope: Locator): Promise<void> {
  await expect(scope.getByTestId('job').first()).toHaveAttribute('data-status', 'succeeded', {
    timeout: JOB_TIMEOUT,
  });
}

/** Drag across the waveform, from one fraction of its width to another. */
export async function dragRange(page: Page, from: number, to: number): Promise<void> {
  const box = (await page.getByTestId('waveform').boundingBox())!;
  const y = box.y + box.height / 2;
  await page.mouse.move(box.x + box.width * from, y);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * to, y, { steps: 8 });
  await page.mouse.up();
  await expect(page.getByTestId('range')).toBeVisible();
}

export async function download(page: Page, link: Locator): Promise<Buffer> {
  const [file] = await Promise.all([page.waitForEvent('download'), link.click()]);
  return readFileSync(await file.path());
}
