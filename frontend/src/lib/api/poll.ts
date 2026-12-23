import { http } from './client';

/** A task the server runs in a worker and the page polls: pending until done or failed. */
interface Polled {
  status: 'pending' | 'done' | 'failed';
}

export interface PollOptions {
  everyMs: number;
  /** A task the server has dropped reads "pending" for ever, so every wait is bounded. */
  deadlineMs: number;
  /** The error when the deadline passes. */
  late: string;
  signal?: AbortSignal;
}

/** Asks `url` again every `everyMs` while the answer is pending; answers the settled one. */
export async function pollUntilSettled<T extends Polled>(
  first: T,
  url: string,
  { everyMs, deadlineMs, late, signal }: PollOptions
): Promise<T> {
  let current = first;
  const deadline = Date.now() + deadlineMs;
  while (current.status === 'pending') {
    if (Date.now() >= deadline) throw new Error(late);
    await new Promise((resolve) => setTimeout(resolve, everyMs));
    signal?.throwIfAborted();
    current = (await http.get<T>(url, { signal })).data;
  }
  return current;
}
