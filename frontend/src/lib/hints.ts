/** Wording shared by every place that shows a language or the synthetic voice hint. */

/** The sentence of the API contract: a hint, never a verdict. */
export const syntheticHint = (score: number): string =>
  `Possibly synthetic voice (score ${score.toFixed(2)}). Detectors are often wrong on new voices, phone audio and noisy recordings, so treat this as a hint, not proof.`;

const languages = new Intl.DisplayNames(['en'], { type: 'language' });

/** `de` as `German`; a code the browser does not know stays as it is. */
export function languageName(code: string): string {
  if (!code) return '';
  try {
    return languages.of(code) ?? code;
  } catch {
    return code;
  }
}
