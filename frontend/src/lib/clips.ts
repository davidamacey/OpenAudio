/** What a finished clip search found: the matches it leaves in the job's result. */
import type { Job, RecordingMatch } from './api/models';

/** `start_s` and `end_s` are in the clip; `other_*` are in the recording found. */
export type ClipMatch = Omit<RecordingMatch, 'kind'>;

export function clipMatches(job: Pick<Job, 'result'>): ClipMatch[] {
  const matches = job.result.matches;
  return Array.isArray(matches) ? (matches as ClipMatch[]) : [];
}
