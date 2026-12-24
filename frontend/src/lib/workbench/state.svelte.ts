/** Everything the workbench knows about one recording, shared by its panels. */
import { ApiError, errorText } from '#lib/api/client.js';
import { listJobs } from '#lib/api/jobs.js';
import type {
  Derivation,
  Job,
  JobKind,
  Recording,
  Speaker,
  SpeakerUpdate,
  Word,
} from '#lib/api/models.js';
import { listTranscript } from '#lib/api/annotations.js';
import { SvelteMap } from 'svelte/reactivity';
import { getRecording, listVersions } from '#lib/api/recordings.js';
import { listSpeakers, patchSpeaker } from '#lib/api/speakers.js';
import { formatTimestamp } from '#lib/format.js';
import { startJob } from '#lib/jobActions.js';
import { concerns, isFinished } from '#lib/jobs.js';
import { jobStore } from '#lib/stores/jobs.svelte.js';
import { toast } from '#lib/stores/toast.svelte.js';
import { AnnotationEditor } from './editor.svelte';
import { Player } from './player.svelte';
import { emptyForm, type SeparationForm } from './separation';

export class Workbench {
  recording = $state.raw<Recording | null>(null);
  problem = $state('');
  missing = $state(false);
  versions = $state.raw<Recording[]>([]);
  speakers = $state.raw<Speaker[]>([]);
  /** Word times of each transcript segment, by its label id. */
  words = new SvelteMap<string, Word[]>();
  #jobs = $state.raw<Job[]>([]);
  /** Goes up when the results were read again, for panels that keep a reading of their own. */
  revision = $state(0);
  /** The form of the Extract tab: it outlives the tab, and the waveform draws its places. */
  separation = $state<SeparationForm>(emptyForm());
  readonly player = new Player();
  readonly editor: AnnotationEditor;

  constructor(readonly id: string) {
    this.editor = new AnnotationEditor(id, undefined, (message) =>
      toast.error(`Not saved: ${message}`)
    );
  }

  /** Extract from the picked range only. */
  workOnPicked(): void {
    const range = this.player.region;
    if (!range) return;
    this.separation.part = true;
    this.separation.from = formatTimestamp(range.start);
    this.separation.to = formatTimestamp(range.end);
    // Free for the next one, which may say where the sound is.
    this.player.region = null;
  }

  /** Jobs of this recording, newest first, with their live state. */
  get jobs(): Job[] {
    return this.#jobs
      .map((j) => jobStore.get(j.id) ?? j)
      .sort((a, b) => b.created_at.localeCompare(a.created_at));
  }

  latestJob(...kinds: JobKind[]): Job | undefined {
    return this.jobs.find((j) => kinds.includes(j.kind));
  }

  /** Results made from this recording, newest first. */
  results(...derivations: Derivation[]): Recording[] {
    return this.versions
      .filter((v) => v.parent_id === this.id && derivations.includes(v.derivation))
      .sort((a, b) => b.created_at.localeCompare(a.created_at));
  }

  async load(): Promise<void> {
    this.problem = '';
    try {
      this.recording = await getRecording(this.id);
    } catch (err) {
      this.missing = err instanceof ApiError && err.status === 404;
      this.problem = errorText(err);
      return;
    }
    await Promise.all([this.refreshJobs(), this.refreshResults()]);
  }

  /** What jobs change: labels, speakers and derived recordings. */
  async refreshResults(): Promise<void> {
    if (this.recording?.status !== 'ready') return;
    await Promise.all([
      this.editor.load(),
      this.refreshSpeakers(),
      this.refreshWords(),
      this.#read(async () => (this.versions = await listVersions(this.id))),
    ]);
    this.revision += 1;
  }

  refreshSpeakers(): Promise<void> {
    return this.#read(async () => (this.speakers = await listSpeakers(this.id)));
  }

  refreshWords(): Promise<void> {
    return this.#read(async () => {
      const segments = await listTranscript(this.id);
      this.words.clear();
      for (const s of segments) this.words.set(s.annotation.id, s.words);
    });
  }

  refreshVersions(): Promise<void> {
    return this.#read(async () => (this.versions = await listVersions(this.id)));
  }

  async refreshJobs(): Promise<void> {
    await this.#read(async () => {
      this.#jobs = (await listJobs({ recording: this.id, limit: 50 })).items;
      for (const job of this.#jobs) if (!isFinished(job.status)) jobStore.track(job);
    });
  }

  /** A speaker is renamed in one place; lanes, list and transcript all read this copy. */
  async updateSpeaker(id: string, body: SpeakerUpdate): Promise<void> {
    await this.#read(async () => {
      const saved = await patchSpeaker(id, body);
      this.speakers = this.speakers.map((s) => (s.id === id ? saved : s));
    });
  }

  addJob(job: Job): void {
    this.#jobs = [job, ...this.#jobs.filter((j) => j.id !== job.id)];
  }

  async start(request: () => Promise<Job>): Promise<Job | null> {
    const job = await startJob(request);
    if (job) this.addJob(job);
    return job;
  }

  /** Reload what a job changed when it ends, and what each of its steps changed as it succeeds, so
   * speakers show while the transcript is still running. Returns the unsubscribe. */
  watch(): () => void {
    const offJob = jobStore.onFinished((job) => {
      const own = job.recording_id === this.id || this.#jobs.some((j) => j.id === job.id);
      if (!own && !concerns(job, this.id)) return;
      // A batch is not one of this recording's jobs, but what it changed is shown.
      if (own) this.addJob(job);
      void (async () => {
        if (this.recording?.status !== 'ready') await this.load();
        else await this.refreshResults();
      })();
    });
    const offStep = jobStore.onStepFinished((job, step) => {
      // The job's own end reloads everything once, so a step ending with it adds nothing.
      if (isFinished(job.status) || step.status !== 'succeeded') return;
      if (step.recording_id !== this.id && job.recording_id !== this.id) return;
      void this.refreshResults();
    });
    return () => {
      offJob();
      offStep();
    };
  }

  async #read(read: () => Promise<unknown>): Promise<void> {
    try {
      await read();
    } catch (err) {
      toast.error(errorText(err));
    }
  }
}
