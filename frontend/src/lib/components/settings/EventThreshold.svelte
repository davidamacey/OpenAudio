<!--
  The score a sound event needs. Null, the default: the audio engine's own for each sound. One number takes
  the place of all of them.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import { rangeFill } from '#lib/actions/rangeFill.js';

  let { value = $bindable() }: { value: number | null } = $props();

  const uid = $props.id();
  /** What the slider was left at, for who goes back and forth. */
  let one = untrack(() => value ?? 0.3);

  function choose(all: boolean) {
    if (value !== null) one = value;
    value = all ? one : null;
  }
</script>

<fieldset class="space-y-1">
  <legend class="label">Sound event threshold</legend>
  <label class="flex items-start gap-2">
    <input
      type="radio"
      class="mt-1"
      name="{uid}-events"
      checked={value === null}
      onchange={() => choose(false)}
    />
    <span>
      <span class="block text-body">Measured for each sound</span>
      <span class="block text-meta text-fg-3">
        The audio engine has a threshold for every sound it reports. A server without it uses 0.30
        for all.
      </span>
    </span>
  </label>
  <label class="flex items-start gap-2">
    <input
      type="radio"
      class="mt-1"
      name="{uid}-events"
      checked={value !== null}
      onchange={() => choose(true)}
    />
    <span>
      <span class="block text-body">One for all sounds</span>
      <span class="block text-meta text-fg-3">
        Takes the place of the measured ones. Lower finds more sounds, and more that are not there.
      </span>
    </span>
  </label>
  {#if value !== null}
    <label class="label block pl-6">
      Threshold for all sounds: {value.toFixed(2)}
      <input
        type="range"
        class="range"
        min="0"
        max="1"
        step="0.05"
        bind:value
        {@attach rangeFill(value)}
      />
    </label>
  {/if}
</fieldset>
