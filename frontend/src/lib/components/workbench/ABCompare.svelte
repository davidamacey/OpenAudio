<!--
  Two waveforms of the same moment. Only one is heard at a time; switching keeps the position
  and, when playing, keeps playing.
-->
<script lang="ts">
  import WaveSurfer from 'wavesurfer.js';
  import { untrack } from 'svelte';
  import type { Recording } from '#lib/api/models.js';
  import { audioUrl, getPeaks } from '#lib/api/recordings.js';
  import { formatTime } from '#lib/format.js';
  import { switchSource } from '#lib/workbench/compare.js';
  import Icon from '../ui/Icon.svelte';
  import Segmented from '../ui/Segmented.svelte';

  let {
    original,
    result,
    resultLabel,
  }: { original: Recording; result: Recording; resultLabel: string } = $props();

  type Side = 'a' | 'b';
  const players: Partial<Record<Side, WaveSurfer>> = {};
  let ready = $state({ a: false, b: false });
  let active = $state<Side>('b');
  let playing = $state(false);
  let time = $state(0);

  const both = $derived(ready.a && ready.b);
  const other = (side: Side): Side => (side === 'a' ? 'b' : 'a');

  function choose(side: Side) {
    const from = players[active];
    const to = players[side];
    if (side === active || !from || !to) return;
    active = side;
    switchSource(from, to);
  }

  function waveform(side: Side, id: string) {
    return (node: HTMLElement) =>
      untrack(() => {
        let gone = false;
        let ws: WaveSurfer | undefined;
        const color = (name: string) => getComputedStyle(node).getPropertyValue(name);
        ready[side] = false;
        void getPeaks(id)
          .catch(() => undefined)
          .then((peaks) => {
            if (gone) return;
            ws = WaveSurfer.create({
              container: node,
              url: audioUrl(id),
              peaks: peaks?.peaks,
              duration: peaks?.duration_s,
              height: 56,
              normalize: true,
              waveColor: color('--color-field-line'),
              progressColor: color(side === 'a' ? '--color-fg-2' : '--color-success'),
              cursorColor: color('--color-fg-1'),
            });
            players[side] = ws;
            ws.on('ready', () => (ready[side] = true));
            ws.on('play', () => active === side && (playing = true));
            ws.on('pause', () => active === side && (playing = false));
            ws.on('timeupdate', (t) => active === side && (time = t));
            // A click on either waveform listens to it from there.
            ws.on('interaction', (t) => {
              choose(side);
              players[other(side)]?.setTime(t);
              ws?.setTime(t);
              time = t;
            });
          });
        return () => {
          gone = true;
          ready[side] = false;
          delete players[side];
          ws?.destroy();
        };
      });
  }
</script>

<div class="space-y-2" data-testid="ab-compare">
  <div class="flex flex-wrap items-center gap-2">
    <button
      type="button"
      class="btn btn-primary btn-icon"
      aria-label={playing ? 'Pause the comparison' : 'Play the comparison'}
      disabled={!both}
      onclick={() => void players[active]?.playPause()}
    >
      <Icon name={playing ? 'pause' : 'play'} />
    </button>
    <Segmented
      label="Listen to"
      options={[
        { value: 'a', label: 'Original', disabled: !both },
        { value: 'b', label: resultLabel, disabled: !both },
      ]}
      value={active}
      onchange={(v) => choose(v as Side)}
    />
    <span class="text-meta text-fg-3 tabular-nums">{formatTime(time)}</span>
  </div>
  {#each [['a', original, 'Original'], ['b', result, resultLabel]] as const as [side, recording, name] (recording.id)}
    <div
      class="rounded-control border p-1 {active === side
        ? 'border-accent-line bg-surface-2'
        : 'border-line opacity-70'}"
    >
      <p class="px-1 text-caption text-fg-3">{name}{active === side ? ', playing this one' : ''}</p>
      <div
        aria-label="Waveform of {name}"
        role="group"
        {@attach waveform(side, recording.id)}
      ></div>
    </div>
  {/each}
</div>
