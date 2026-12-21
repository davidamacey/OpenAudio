/**
 * The one place jobs are polled. It reads only unfinished jobs, waits longer while nothing
 * moves, and stops when there is nothing left to watch.
 */
import { SvelteMap, SvelteSet } from 'svelte/reactivity';
import { ApiError } from '#lib/api/client.js';
import { getJob } from '#lib/api/jobs.js';
import type { Job } from '#lib/api/models.js';
import { isFinished } from '#lib/jobs.js';

export const MIN_DELAY_MS = 1000;
export const MAX_DELAY_MS = 5000;

export class JobStore {
  jobs = new SvelteMap<string, Job>();
  #listeners = new SvelteSet<(job: Job) => void>();
  #finished = new SvelteSet<string>();
  #timer: ReturnType<typeof setTimeout> | undefined;
  #delay = MIN_DELAY_MS;

  constructor(private readonly read: (id: string) => Promise<Job> = getJob) {}

  get(id: string | undefined): Job | undefined {
    return id ? this.jobs.get(id) : undefined;
  }

  get active(): Job[] {
    return [...this.jobs.values()].filter((j) => !isFinished(j.status));
  }

  /** Watch a job until it ends; listeners hear of the end once. */
  track(job: Job): void {
    this.jobs.set(job.id, job);
    if (isFinished(job.status)) {
      this.#end(job);
      return;
    }
    this.#finished.delete(job.id);
    this.#delay = MIN_DELAY_MS;
    clearTimeout(this.#timer);
    this.#timer = undefined;
    this.#schedule();
  }

  /** Called for every tracked job that reaches an end state. Returns the unsubscribe. */
  onFinished(listener: (job: Job) => void): () => void {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  }

  async tick(): Promise<void> {
    let moved = false;
    await Promise.all(
      this.active.map(async (before) => {
        try {
          const job = await this.read(before.id);
          if (job.status !== before.status || job.progress !== before.progress) moved = true;
          this.jobs.set(job.id, job);
          if (isFinished(job.status)) this.#end(job);
        } catch (err) {
          // A deleted job stops being watched; any other failure is retried more slowly.
          if (err instanceof ApiError && err.status === 404) this.jobs.delete(before.id);
        }
      })
    );
    this.#delay = moved ? MIN_DELAY_MS : Math.min(this.#delay * 1.5, MAX_DELAY_MS);
  }

  stop(): void {
    clearTimeout(this.#timer);
    this.#timer = undefined;
  }

  #end(job: Job): void {
    if (this.#finished.has(job.id)) return;
    this.#finished.add(job.id);
    for (const listener of this.#listeners) listener(job);
  }

  #schedule(): void {
    if (this.#timer !== undefined || !this.active.length) return;
    this.#timer = setTimeout(async () => {
      await this.tick();
      this.#timer = undefined;
      this.#schedule();
    }, this.#delay);
  }
}

export const jobStore = new JobStore();
