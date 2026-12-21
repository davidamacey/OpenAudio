/** What a finished clip search found: the matches it leaves in the job's result. */
import type { Job } from './api/models';

/** A job result is free-form, so the API document has no type for this one. */
export interface ClipMatch {
  recording_id: string;
  name: string;
  /** Where the clip sits in that recording. */
  start_s: number;
  end_s: number;
  score: number;
}

export function clipMatches(job: Pick<Job, 'result'>): ClipMatch[] {
  const matches = job.result.matches;
  return Array.isArray(matches) ? (matches as ClipMatch[]) : [];
}
