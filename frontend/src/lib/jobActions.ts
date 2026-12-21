import { errorText } from '#lib/api/client.js';
import { cancelJob, retryJob } from '#lib/api/jobs.js';
import type { Job } from '#lib/api/models.js';
import { jobStore } from '#lib/stores/jobs.svelte.js';
import { toast } from '#lib/stores/toast.svelte.js';

/** Run a request that returns a job and watch it. A failure becomes a toast and `null`. */
export async function startJob(request: () => Promise<Job>): Promise<Job | null> {
  try {
    const job = await request();
    jobStore.track(job);
    return job;
  } catch (err) {
    toast.error(errorText(err));
    return null;
  }
}

export const cancel = (job: Job) => startJob(() => cancelJob(job.id));
export const retry = (job: Job) => startJob(() => retryJob(job.id));
