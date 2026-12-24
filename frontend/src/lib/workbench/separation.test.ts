import { describe, expect, it } from 'vitest';
import type { MadeBy, Recording } from '../api/models';
import {
  detailsOf,
  emptyForm,
  extractions,
  findChoices,
  formOf,
  looksForeign,
  problemOf,
  requestOf,
  type SeparationForm,
} from './separation';

const form = (over: Partial<SeparationForm> = {}): SeparationForm => ({
  ...emptyForm(),
  prompt: ' a dog ',
  ...over,
});
const TODAY = ['auto', 'off'] as const;
const LATER = ['auto', 'off', 'on'] as const;
const SEED = '9223372036854775813'; // 2^63 + 5: a number would lose its last digits

const made: MadeBy = {
  job_id: 'j1',
  model: 'sam-audio-small',
  revision: 'r7',
  licence: 'SAM-License',
  licence_use: 'custom-terms',
  separated: {
    prompt: 'a dog',
    start_s: 5,
    end_s: null,
    sound_spans: [{ start_s: 6, end_s: 7 }],
    find_spans: 'auto',
    preset: 'best',
    keep_residual: false,
    seed: SEED,
    watermark: 'a1b2',
  },
};

describe('requestOf', () => {
  it('asks for the whole recording by default, and names no seed', () => {
    expect(requestOf(form(), 60, [...TODAY])).toEqual({
      prompt: 'a dog',
      sound_spans: [],
      find_spans: 'auto',
      preset: 'balanced',
      keep_residual: true,
    });
  });

  it('sends each choice', () => {
    const chosen = form({
      part: true,
      from: '1.5',
      to: '0:20',
      spans: [{ start: 2.00049, end: 3 }],
      preset: 'fast',
      findSpans: 'off',
      keepRest: false,
      seed: SEED,
    });
    expect(requestOf(chosen, 60, [...TODAY])).toEqual({
      prompt: 'a dog',
      start_s: 1.5,
      end_s: 20,
      sound_spans: [{ start_s: 2, end_s: 3 }],
      find_spans: 'off',
      preset: 'fast',
      keep_residual: false,
      seed: SEED,
    });
  });

  it('insists on looking for the places only where the engine serves that', () => {
    const asks = form({ findSpans: 'on' });
    expect(requestOf(asks, 60, [...TODAY]).find_spans).toBe('auto');
    expect(requestOf(asks, 60, [...LATER]).find_spans).toBe('on');
  });
});

it('offers the search for places once the engine serves it', () => {
  expect(findChoices(undefined)).toEqual([]);
  expect(findChoices([...TODAY])).toEqual([]);
  expect(findChoices([...LATER]).map((c) => c.value)).toEqual(['auto', 'off', 'on']);
});

describe('problemOf', () => {
  const span = { start: 30, end: 31 };
  it.each<[string, Partial<SeparationForm>]>([
    ['Say which sound', { prompt: '  ' }],
    ['The part to work on: Give a start', { part: true }],
    ['None of the marked places', { part: true, from: '0', to: '10', spans: [span] }],
    ['The seed is a whole number', { seed: '-1' }],
    ['The seed is a whole number', { seed: '18446744073709551616' }],
  ])('%s', (said, over) => {
    expect(problemOf(form(over), 60)).toContain(said);
  });

  it('is empty for a form the server takes', () => {
    const over = { part: true, from: '0', to: '30.5', spans: [span], seed: '18446744073709551615' };
    expect(problemOf(form(over), 60)).toBe('');
  });
});

it('fills the form with how a result was made', () => {
  const again = formOf(made, 60)!;
  expect(requestOf(again, 60, [...TODAY])).toEqual({
    prompt: 'a dog',
    start_s: 5,
    end_s: 60,
    sound_spans: [{ start_s: 6, end_s: 7 }],
    find_spans: 'auto',
    preset: 'best',
    keep_residual: false,
    seed: SEED,
  });
  expect(formOf({ ...made, separated: null }, 60)).toBeNull();
  expect(formOf(null, 60)).toBeNull();
});

it.each([
  ['a dog barking', false],
  ['a café, “busy” – with people', false],
  ['un chien qui aboie', true],
  ['ein Hund', true],
  ['собака лает', true],
  ['犬の鳴き声', true],
  ['Tür', true],
])('%s: another language is %s', (prompt, foreign) => {
  expect(looksForeign(prompt)).toBe(foreign);
});

it('puts the sound and the rest of one run together', () => {
  const one = (id: string, derivation: string, job_id: string | null) =>
    ({ id, derivation, made_by: job_id && { ...made, job_id } }) as Recording;
  const found = extractions([
    one('s2', 'stem', 'j2'),
    one('r2', 'residual', 'j2'),
    one('r1', 'residual', 'j1'),
    one('old', 'stem', null),
  ]);
  expect(found.map((e) => [e.sound?.id, e.rest?.id])).toEqual([
    ['s2', 'r2'],
    [undefined, 'r1'],
    ['old', undefined],
  ]);
});

it('says how a result was made in words', () => {
  expect(Object.fromEntries(detailsOf(made, 60))).toEqual({
    Description: 'a dog',
    'Worked on': '0:05.000 to 1:00.000',
    'Marked places': '0:06.000 to 0:07.000',
    Quality: 'Best',
    Seed: SEED,
    Model: 'sam-audio-small, revision r7',
    Licence: 'SAM-License, its own terms apply',
    Watermark: 'Yes, code a1b2',
  });
  const bare = { ...made, licence: null, licence_use: 'a-new-code', separated: null };
  expect(detailsOf(bare, 60)).toEqual([
    ['Model', 'sam-audio-small, revision r7'],
    ['Licence', 'Not recorded'],
  ]);
});
