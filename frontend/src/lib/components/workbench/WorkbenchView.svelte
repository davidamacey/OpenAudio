<!-- One recording: timeline on the left, the Label, Clean and Extract tools beside it. -->
<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import { goto } from '$app/navigation';
  import { page } from '$app/state';
  import { ALL_STEPS, STEPS } from '#lib/analysis.js';
  import { errorText } from '#lib/api/client.js';
  import type { AnalysisStep, ExportKind } from '#lib/api/models.js';
  import { analyze, deleteRecording, renameRecording } from '#lib/api/recordings.js';
  import { formatTime } from '#lib/format.js';
  import { isFinished } from '#lib/jobs.js';
  import { DERIVATION_LABEL, descendants, formatLine } from '#lib/recordings.js';
  import { labelClassStore } from '#lib/stores/labelClasses.svelte.js';
  import { listenStore } from '#lib/stores/listen.svelte.js';
  import { toast } from '#lib/stores/toast.svelte.js';
  import { buildLanes } from '#lib/workbench/lanes.js';
  import { toMs, type Region } from '#lib/workbench/region.js';
  import { ignoresShortcut, shortcutFor, type Action } from '#lib/workbench/shortcuts.js';
  import { Workbench } from '#lib/workbench/state.svelte.js';
  import ConfirmDialog from '../ConfirmDialog.svelte';
  import ExportDialog from '../export/ExportDialog.svelte';
  import JobProgress from '../JobProgress.svelte';
  import Modal from '../Modal.svelte';
  import EmptyState from '../ui/EmptyState.svelte';
  import ErrorState from '../ui/ErrorState.svelte';
  import Icon from '../ui/Icon.svelte';
  import Menu from '../ui/Menu.svelte';
  import PageHeader from '../ui/PageHeader.svelte';
  import PageShell from '../ui/PageShell.svelte';
  import Skeleton from '../ui/Skeleton.svelte';
  import Tabs from '../ui/Tabs.svelte';
  import AskTab from './AskTab.svelte';
  import CleanTab from './CleanTab.svelte';
  import EditTab from './EditTab.svelte';
  import ExtractTab from './ExtractTab.svelte';
  import FindTab from './FindTab.svelte';
  import JobsTab from './JobsTab.svelte';
  import LabelLanes from './LabelLanes.svelte';
  import LabelsTab from './LabelsTab.svelte';
  import MeasureTab from './MeasureTab.svelte';
  import RangeBar from './RangeBar.svelte';
  import ShortcutsDialog from './ShortcutsDialog.svelte';
  import Spectrogram from './Spectrogram.svelte';
  import SpeakersTab from './SpeakersTab.svelte';
  import TranscriptTab from './TranscriptTab.svelte';
  import Transport from './Transport.svelte';
  import Waveform from './Waveform.svelte';

  let { id }: { id: string } = $props();

  // The page keys this component on the id, so one instance serves one recording.
  const workbench = new Workbench(untrack(() => id));
  const player = workbench.player;
  const editor = workbench.editor;

  const TABS = [
    'labels',
    'transcript',
    'speakers',
    'measure',
    'ask',
    'find',
    'clean',
    'extract',
    'edit',
    'jobs',
  ] as const;
  type Tab = (typeof TABS)[number];

  let dialog = $state<'' | 'export' | 'rename' | 'delete' | 'keys'>('');
  let exportKind = $state<ExportKind>('labels');
  let newName = $state('');
  let spectrogram = $state(false);

  const recording = $derived(workbench.recording);
  const tab = $derived<Tab>(TABS.find((t) => t === page.url.searchParams.get('tab')) ?? 'labels');
  const lanes = $derived(buildLanes(editor.items, workbench.speakers, labelClassStore.list));
  const parent = $derived(workbench.versions.find((v) => v.id === recording?.parent_id));
  const removedWithIt = $derived(descendants(workbench.versions, id));
  const analysis = $derived(workbench.latestJob('analyze'));
  const ingest = $derived(workbench.latestJob('ingest', 'url_import'));
  const analysing = $derived(!!analysis && !isFinished(analysis.status));

  const tabItems = $derived([
    { id: 'labels', label: 'Labels', count: editor.items.length || undefined },
    { id: 'transcript', label: 'Transcript' },
    { id: 'speakers', label: 'Speakers', count: workbench.speakers.length || undefined },
    { id: 'measure', label: 'Measure' },
    { id: 'ask', label: 'Ask' },
    { id: 'find', label: 'Find' },
    { id: 'clean', label: 'Clean' },
    { id: 'extract', label: 'Extract' },
    { id: 'edit', label: 'Edit' },
    { id: 'jobs', label: 'Jobs' },
  ]);

  onMount(() => {
    void workbench.load();
    void labelClassStore.refresh();
    void listenStore.refresh();
    return workbench.watch();
  });

  // A link with `?t=` opens the recording at that moment, once the audio can seek.
  $effect(() => {
    const at = page.url.searchParams.get('t');
    if (!player.ready || at === null) return;
    untrack(() => player.seek(Number(at) || 0));
  });

  function show(next: string) {
    const url = new URL(page.url.href);
    url.searchParams.set('tab', next);
    void goto(url, { replace: true, reset: false });
  }

  function run(steps: AnalysisStep[]) {
    void workbench.start(() => analyze(id, steps));
  }

  const analyzeItems = $derived([
    {
      id: 'all',
      label: 'Full analysis',
      hint: 'Every step below that is not optional',
      onselect: () => run(ALL_STEPS),
    },
    ...STEPS.map((s) => {
      const off = listenStore.stepOff(s.value);
      return {
        id: s.value,
        label: s.label,
        hint: off || (s.optional ? `Optional. ${s.hint}` : s.hint),
        disabled: !!off,
        onselect: () => run([s.value]),
      };
    }),
  ]);

  /** Other audio that sounds like the picked range. */
  function findSimilar() {
    const range = player.region;
    if (!range) return;
    const query = `similar=${id}&start=${toMs(range.start)}&end=${toMs(range.end)}`;
    void goto(`/search?${query}`);
  }

  function openExport(kind: ExportKind) {
    exportKind = kind;
    dialog = 'export';
  }

  /** Label the picked range, or one second from the playhead, then type its text. */
  async function addLabel(labelClassId?: string) {
    if (!player.ready) return;
    const range = player.region ?? {
      start: Math.min(player.time, Math.max(0, player.duration - 1)),
      end: Math.min(player.duration, player.time + 1),
    };
    player.region = null;
    show('labels');
    await editor.create({
      layer: 'label',
      start_s: toMs(range.start),
      end_s: toMs(range.end),
      label_class_id: labelClassId ?? null,
    });
    // With a class the label is complete; without one the next thing is its text.
    if (!labelClassId) requestAnimationFrame(() => document.getElementById('label-text')?.focus());
  }

  function setBounds(annotationId: string, bounds: Region) {
    void editor.update(annotationId, { start_s: toMs(bounds.start), end_s: toMs(bounds.end) });
  }

  function setEdge(side: 'start' | 'end') {
    const label = editor.selected;
    if (!label) return player.setBound(side);
    const at = toMs(player.time);
    const ok = side === 'start' ? at < label.end_s : at > label.start_s;
    if (!ok) return void toast.info('The start has to come before the end.');
    void editor.update(label.id, side === 'start' ? { start_s: at } : { end_s: at });
  }

  function step(dir: 1 | -1) {
    const at = editor.items.findIndex((a) => a.id === editor.selectedId);
    const next =
      at < 0 ? editor.items.find((a) => a.start_s >= player.time) : editor.items[at + dir];
    if (!next) return;
    editor.select(next.id);
    player.seek(next.start_s);
  }

  function act(action: Action) {
    const label = editor.selected;
    switch (action.type) {
      case 'playPause':
        return player.playPause();
      case 'seek':
        return player.seek(player.time + action.delta);
      case 'step':
        return step(action.dir);
      case 'add':
        return void addLabel();
      case 'bound':
        return setEdge(action.side);
      case 'split':
        if (label) void editor.split(label.id, toMs(player.time));
        return;
      case 'merge':
        if (editor.checked.size > 1) void editor.merge([...editor.checked]);
        else toast.info('Tick two or more labels to merge them.');
        return;
      case 'delete':
        if (label) {
          void editor.remove([label.id]).then(() => {
            if (!editor.saveError) {
              toast.success('Label deleted', { label: 'Undo', run: () => void editor.undo() });
            }
          });
        }
        return;
      case 'undo':
        return void editor.undo();
      case 'clear':
        player.region = null;
        return editor.select('');
      case 'help':
        dialog = 'keys';
        return;
      case 'class':
        if (label) void editor.update(label.id, { label_class_id: action.id });
        else void addLabel(action.id);
    }
  }

  function onkeydown(e: KeyboardEvent) {
    if (recording?.status !== 'ready' || e.defaultPrevented || ignoresShortcut(e.target, e.key)) {
      return;
    }
    const action = shortcutFor(e, labelClassStore.list);
    if (!action) return;
    e.preventDefault();
    act(action);
  }

  async function rename() {
    try {
      workbench.recording = await renameRecording(id, newName.trim());
      dialog = '';
      await workbench.refreshVersions();
    } catch (err) {
      toast.error(errorText(err));
    }
  }

  async function remove() {
    dialog = '';
    try {
      await deleteRecording(id);
      toast.success('Recording deleted');
      await goto('/library');
    } catch (err) {
      toast.error(errorText(err));
    }
  }
</script>

<svelte:window {onkeydown} />

<PageShell title={recording?.name ?? 'Recording'} wide>
  {#if workbench.missing}
    <EmptyState
      icon="audio-lines"
      title="Recording not found"
      description="It may have been deleted."
    >
      {#snippet action()}
        <a href="/library" class="btn btn-primary">Go to the library</a>
      {/snippet}
    </EmptyState>
  {:else if workbench.problem}
    <ErrorState message={workbench.problem} onretry={() => workbench.load()} />
  {:else if !recording}
    <Skeleton count={3} height="h-40" />
  {:else}
    <PageHeader title={recording.name}>
      {#snippet actions()}
        {#if recording.status === 'ready'}
          <Menu
            label="Analyze"
            icon="audio-waveform"
            triggerClass="btn btn-primary"
            items={analyzeItems}
          />
          <button type="button" class="btn" onclick={() => openExport('labels')}>
            <Icon name="download" /> Export
          </button>
        {/if}
        <button
          type="button"
          class="btn btn-icon"
          aria-label="Rename the recording"
          onclick={() => {
            newName = recording.name;
            dialog = 'rename';
          }}
        >
          <Icon name="pencil" />
        </button>
        <button
          type="button"
          class="btn btn-icon"
          aria-label="Delete the recording"
          onclick={() => (dialog = 'delete')}
        >
          <Icon name="trash-2" />
        </button>
      {/snippet}
    </PageHeader>

    <div class="-mt-3 mb-4 flex flex-wrap items-center gap-2 text-meta text-fg-3">
      <a href="/library" class="btn-sm btn-ghost">
        <Icon name="arrow-left" size={14} /> Library
      </a>
      {#if recording.derivation !== 'original'}
        <span class="chip chip-accent">{DERIVATION_LABEL[recording.derivation]}</span>
        {#if recording.parent_id}
          <a class="text-accent-text underline" href="/r/{recording.parent_id}">
            from {parent?.name ?? 'the original'}
          </a>
        {/if}
      {/if}
      {#if recording.duration_s != null}<span>{formatTime(recording.duration_s)}</span>{/if}
      <span>{formatLine(recording)}</span>
    </div>

    {#if recording.status === 'ingesting'}
      <div class="surface space-y-2 p-4">
        <p class="text-body">Preparing the audio. This page updates when it is ready.</p>
        {#if ingest}<JobProgress job={ingest} />{/if}
        <button type="button" class="btn-sm" onclick={() => workbench.load()}>
          <Icon name="refresh-cw" size={14} /> Check again
        </button>
      </div>
    {:else if recording.status === 'failed'}
      <div class="surface space-y-2 p-4">
        <ErrorState message={recording.error ?? 'The audio could not be read.'} />
        {#if ingest}
          <JobProgress job={ingest} onretried={(job) => workbench.addJob(job)} />
        {/if}
      </div>
    {:else}
      {#if analysis && (analysing || analysis.status === 'failed')}
        <div class="surface mb-4 p-3">
          <JobProgress job={analysis} onretried={(job) => workbench.addJob(job)} />
        </div>
      {/if}
      <div class="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_28rem]">
        <!-- Not sticky with the spectrogram open: the column can then outgrow the window. -->
        <div class="surface min-w-0 space-y-3 p-3 {spectrogram ? '' : 'xl:sticky xl:top-4'}">
          <div class="relative md:pl-28">
            <p class="absolute top-6 left-0 hidden text-caption text-fg-3 md:block">Waveform</p>
            <Waveform
              {player}
              recordingId={id}
              selected={editor.selected
                ? { start: editor.selected.start_s, end: editor.selected.end_s }
                : null}
              marks={tab === 'extract' ? workbench.separation.spans : []}
              onselectedchange={(bounds) => setBounds(editor.selectedId, bounds)}
            />
          </div>
          <Transport {player} {spectrogram} onspectrogram={() => (spectrogram = !spectrogram)} />
          <RangeBar
            {player}
            onlabel={() => addLabel()}
            onextract={() => {
              workbench.workOnPicked();
              show('extract');
            }}
            onredact={() => show('edit')}
            onexport={() => openExport('audio')}
            onsimilar={findSimilar}
          />
          {#if spectrogram}
            <Spectrogram {player} recordingId={id} />
          {/if}
          <LabelLanes
            {lanes}
            {player}
            selectedId={editor.selectedId}
            onselect={(annotationId) => {
              editor.select(annotationId);
              show('labels');
            }}
            onbounds={setBounds}
            recordingId={id}
            revision={workbench.revision}
            onresults={() => void workbench.refreshResults()}
          />
        </div>

        <aside class="surface min-w-0" aria-label="Tools">
          <Tabs items={tabItems} value={tab} label="Tools" idPrefix="tools" onselect={show} />
          <div id="tools-panel" role="tabpanel" aria-labelledby="tools-tab-{tab}" class="p-3">
            {#if tab === 'labels'}
              <LabelsTab
                {workbench}
                onadd={() => addLabel()}
                onanalyze={() => run(ALL_STEPS)}
                onhelp={() => (dialog = 'keys')}
              />
            {:else if tab === 'transcript'}
              <TranscriptTab {workbench} onexport={() => openExport('labels')} />
            {:else if tab === 'speakers'}
              <SpeakersTab
                {workbench}
                onanalyze={() => run(ALL_STEPS)}
                onclips={() => openExport('speaker_clips')}
              />
            {:else if tab === 'measure'}
              <MeasureTab {workbench} />
            {:else if tab === 'ask'}
              <AskTab {workbench} />
            {:else if tab === 'find'}
              <FindTab {workbench} />
            {:else if tab === 'clean'}
              <CleanTab {workbench} />
            {:else if tab === 'extract'}
              <ExtractTab {workbench} />
            {:else if tab === 'edit'}
              <EditTab {workbench} />
            {:else}
              <JobsTab {workbench} />
            {/if}
          </div>
        </aside>
      </div>
    {/if}
  {/if}
</PageShell>

{#if dialog === 'export'}
  <ExportDialog
    recordingIds={[id]}
    initialKind={exportKind}
    region={player.region}
    speakers={workbench.speakers}
    onclose={() => (dialog = '')}
  />
{:else if dialog === 'keys'}
  <ShortcutsDialog onclose={() => (dialog = '')} />
{:else if dialog === 'rename'}
  <Modal title="Rename the recording" onclose={() => (dialog = '')}>
    <form
      class="space-y-3"
      onsubmit={(e) => {
        e.preventDefault();
        if (newName.trim()) void rename();
      }}
    >
      <label class="label">
        Name
        <input class="input mt-1" bind:value={newName} required maxlength="200" />
      </label>
      <div class="flex justify-end gap-2">
        <button type="button" class="btn" onclick={() => (dialog = '')}>Cancel</button>
        <button type="submit" class="btn btn-primary" aria-disabled={!newName.trim()}>Save</button>
      </div>
    </form>
  </Modal>
{:else if dialog === 'delete' && recording}
  <ConfirmDialog
    title="Delete {recording.name}?"
    message={removedWithIt.length
      ? 'Its labels and these versions are deleted too. This cannot be undone.'
      : 'Its labels are deleted too. This cannot be undone.'}
    items={removedWithIt.map((c) => `${DERIVATION_LABEL[c.derivation]}: ${c.name}`)}
    onconfirm={remove}
    oncancel={() => (dialog = '')}
  />
{/if}
