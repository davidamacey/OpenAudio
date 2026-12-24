<!-- Start and end as text: the way to give a range without dragging on the waveform. -->
<script lang="ts">
  let {
    from = $bindable(),
    to = $bindable(),
    name,
    describedby,
  }: { from: string; to: string; name: string; describedby?: string } = $props();
</script>

<div class="flex gap-2">
  <label class="label min-w-0 flex-1">
    Start
    <input
      class="input mt-1 tabular-nums"
      bind:value={from}
      placeholder="0:00"
      autocomplete="off"
      aria-label="Start of {name}"
      aria-describedby={describedby}
    />
  </label>
  <label class="label min-w-0 flex-1">
    End
    <input
      class="input mt-1 tabular-nums"
      bind:value={to}
      placeholder="0:10"
      autocomplete="off"
      aria-label="End of {name}"
      aria-describedby={describedby}
    />
  </label>
</div>
