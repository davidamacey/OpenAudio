/** A model's licence in words. */
const USE: Record<string, string> = {
  any: 'any use',
  'non-commercial': 'not for commercial use',
  'research-only': 'for research only',
  'custom-terms': 'its own terms apply',
};

/** `use`: what it allows, as the audio engine's code; a newer code is left out. */
export const licenceInWords = (licence?: string | null, use?: string | null): string =>
  [licence ?? 'Not recorded', USE[use ?? '']].filter(Boolean).join(', ');
