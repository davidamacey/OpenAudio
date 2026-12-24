/** Wording shared by every place that shows a language. */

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
