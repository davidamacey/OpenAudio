<!-- How hard to clean and whether to level the loudness. Used by one recording and by a batch. -->
<script lang="ts">
  import { rangeFill } from '#lib/actions/rangeFill.js';
  import type { CleanSettings } from '#lib/api/models.js';
  import Segmented from './ui/Segmented.svelte';

  let { value = $bindable() }: { value: CleanSettings } = $props();
  const uid = $props.id();

  const TARGETS = [
    { value: '-14', label: 'Streaming -14' },
    { value: '-16', label: 'Podcast -16' },
    { value: '-23', label: 'Broadcast -23' },
  ];
  const strengthWord = $derived(
    value.strength >= 0.85 ? 'Maximum' : value.strength >= 0.55 ? 'Strong' : 'Gentle'
  );
</script>

<div class="space-y-3">
  <div>
    <label class="label" for="{uid}-strength">
      Noise removal: {strengthWord} ({Math.round(value.strength * 100)}%)
    </label>
    <input
      id="{uid}-strength"
      class="range"
      type="range"
      min="0"
      max="1"
      step="0.05"
      bind:value={value.strength}
      {@attach rangeFill(value.strength)}
    />
    <p class="text-meta text-fg-3">Lower keeps more of the room; higher removes more noise.</p>
  </div>
  <label class="flex items-center gap-2 text-body">
    <input
      type="checkbox"
      checked={value.normalize_lufs !== null}
      onchange={(e) => (value.normalize_lufs = e.currentTarget.checked ? -16 : null)}
    />
    Level the loudness
  </label>
  {#if value.normalize_lufs !== null}
    <div class="flex flex-wrap items-center gap-2">
      <Segmented
        label="Loudness target"
        options={TARGETS}
        value={String(value.normalize_lufs)}
        onchange={(v) => (value.normalize_lufs = Number(v))}
      />
      <label class="flex items-center gap-2 text-meta text-fg-2">
        LUFS
        <input
          class="input w-20"
          type="number"
          min="-40"
          max="-5"
          step="0.5"
          bind:value={value.normalize_lufs}
        />
      </label>
    </div>
  {/if}
  <label class="flex items-center gap-2 text-body">
    <input type="checkbox" bind:checked={value.score_quality} />
    Score quality before and after
  </label>
</div>
