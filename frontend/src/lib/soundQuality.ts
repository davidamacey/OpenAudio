/** The four ratings of the sound. What each asks is from the paper of the model, Audiobox Aesthetics:
 * https://arxiv.org/abs/2502.05139 */
import type { QualityScore } from '#lib/api/models.js';

type Ratings = NonNullable<QualityScore['aesthetics']>;

export const RATINGS: {
  key: 'pq' | 'pc' | 'ce' | 'cu';
  label: string;
  meaning: string;
}[] = [
  {
    key: 'ce',
    label: 'Enjoyment',
    meaning: 'The impression on a listener: emotional impact, artistic skill and expression',
  },
  {
    key: 'cu',
    label: 'Usefulness',
    meaning: 'How likely somebody would use it as material for something new',
  },
  {
    key: 'pc',
    label: 'Complexity',
    meaning: 'How many parts the sound has; low is not worse',
  },
  {
    key: 'pq',
    label: 'Production quality',
    meaning: 'The technical side: clarity, fidelity, dynamics, frequencies and spatial sound',
  },
];

/** As the model gives it, one decimal, also when it is above 10. */
export const showRating = (ratings: Ratings, key: (typeof RATINGS)[number]['key']): string =>
  ratings[key]?.toFixed(1) ?? 'none';
