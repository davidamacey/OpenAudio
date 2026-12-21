<script lang="ts">
  import { onMount } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import type { AnalysisStep, Settings } from '#lib/api/models.js';
  import { getSettings, putSettings } from '#lib/api/system.js';
  import CopyBlock from '#lib/components/CopyBlock.svelte';
  import StepPicker from '#lib/components/StepPicker.svelte';
  import ErrorState from '#lib/components/ui/ErrorState.svelte';
  import PageHeader from '#lib/components/ui/PageHeader.svelte';
  import PageShell from '#lib/components/ui/PageShell.svelte';
  import Skeleton from '#lib/components/ui/Skeleton.svelte';
  import { toast } from '#lib/stores/toast.svelte.js';

  const LANGUAGES = ['en', 'de', 'es', 'fr', 'it', 'pt', 'nl', 'pl', 'ru', 'uk', 'zh', 'ja', 'ar'];
  const names = new Intl.DisplayNames(['en'], { type: 'language' });

  let settings = $state<Settings | null>(null);
  let steps = $state<AnalysisStep[]>([]);
  let language = $state('');
  let speakers = $state<number | null>(null);
  let events = $state(0.3);
  let vad = $state(0.5);
  let problem = $state('');
  let saving = $state(false);

  function show(next: Settings) {
    settings = next;
    steps = [...(next.steps ?? [])];
    language = next.options?.language ?? '';
    speakers = next.options?.num_speakers ?? null;
    events = next.options?.event_threshold ?? 0.3;
    vad = next.options?.vad_threshold ?? 0.5;
  }

  async function load() {
    problem = '';
    try {
      show(await getSettings());
    } catch (err) {
      problem = errorText(err);
    }
  }

  onMount(() => {
    void load();
  });

  async function save() {
    if (!settings || saving) return;
    saving = true;
    try {
      show(
        await putSettings({
          auto_analyze: settings.auto_analyze,
          steps,
          options: {
            ...settings.options,
            language: language || null,
            num_speakers: speakers || null,
            event_threshold: events,
            vad_threshold: vad,
          },
        })
      );
      toast.success('Settings saved');
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      saving = false;
    }
  }

  const origin = location.origin;
  const curl = `curl -F file=@interview.wav -F operation=clean -F wait_s=60 \\
  ${origin}/v1/jobs`;
  const webui = `Tool file: integrations/openwebui/openaudio_tools.py
Valve base_url: http://openaudio-api:8080
Valve api_key: the API_TOKEN of this server, if one is set`;
</script>

<PageShell title="Settings">
  <PageHeader
    title="Settings"
    description="Analysis defaults, and how other apps call OpenAudio."
  />

  <div class="grid items-start gap-4 lg:grid-cols-2">
    <section class="surface p-4">
      <h2 class="mb-3 text-title font-semibold">Analysis defaults</h2>
      {#if problem}
        <ErrorState message={problem} onretry={load} />
      {:else if !settings}
        <Skeleton count={1} height="h-64" />
      {:else}
        <form
          class="space-y-4"
          onsubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <label class="flex items-center gap-2 text-body">
            <input type="checkbox" bind:checked={settings.auto_analyze} />
            Analyze every upload
          </label>
          <StepPicker bind:value={steps} legend="Steps an upload runs" />
          <label class="label">
            Spoken language
            <select class="select mt-1" bind:value={language}>
              <option value="">Detect</option>
              {#each LANGUAGES as code (code)}
                <option value={code}>{names.of(code)}</option>
              {/each}
            </select>
          </label>
          <label class="label">
            Number of speakers, if always the same
            <input
              class="input mt-1 w-28"
              type="number"
              min="1"
              max="50"
              placeholder="Detect"
              bind:value={speakers}
            />
          </label>
          <label class="label">
            Sound event threshold: {events.toFixed(2)}
            <input type="range" class="range" min="0" max="1" step="0.05" bind:value={events} />
          </label>
          <label class="label">
            Speech detection threshold: {vad.toFixed(2)}
            <input type="range" class="range" min="0.05" max="0.95" step="0.05" bind:value={vad} />
          </label>
          <button type="submit" class="btn btn-primary" aria-disabled={saving}>Save</button>
        </form>
      {/if}
    </section>

    <div class="space-y-4">
      <section class="surface space-y-3 p-4">
        <h2 class="text-title font-semibold">Connect a chat tool</h2>
        <p class="text-body text-fg-2">
          The tool API at <code>/v1</code> cleans, extracts, transcribes and labels a file in one call.
          When the server has an API token, send it as a bearer token.
        </p>
        <CopyBlock label="Try it" text={curl} />
        <CopyBlock label="Open WebUI" text={webui} />
      </section>
      <section class="surface space-y-2 p-4 text-body text-fg-2">
        <h2 class="text-title font-semibold text-fg-1">About</h2>
        <p>
          OpenAudio cleans, separates, analyses and labels audio with open models on your own
          hardware. Licensed AGPL-3.0; each model keeps its own licence.
        </p>
        <p class="text-meta text-fg-3">
          Interface styling from OpenSpeakers and Cropwright (AGPL-3.0). Icons by Lucide (ISC).
          Fonts Inter and JetBrains Mono (OFL-1.1).
        </p>
        <a class="text-accent-text underline" href="/docs" target="_blank" rel="noopener">
          API documentation
        </a>
      </section>
    </div>
  </div>
</PageShell>
