<!-- How many recordings have voiceprints of an older model. Nothing is analysed until the button is pressed. -->
<script lang="ts">
  import { onMount } from 'svelte';
  import { errorText } from '#lib/api/client.js';
  import { analyzeVoiceprintsAgain, outdatedVoiceprints } from '#lib/api/speakers.js';
  import { plural } from '#lib/format.js';
  import { jobStore } from '#lib/stores/jobs.svelte.js';
  import { toast } from '#lib/stores/toast.svelte.js';

  let count = $state(0);
  let busy = $state(false);

  onMount(() => {
    // Only a hint: a failure here must not stand in the way of the people below.
    outdatedVoiceprints().then(
      (n) => (count = n),
      () => {}
    );
  });

  async function analyze() {
    if (busy) return;
    busy = true;
    try {
      jobStore.track(await analyzeVoiceprintsAgain());
      count = 0;
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      busy = false;
    }
  }
</script>

{#if count}
  <section class="surface mb-4 space-y-2 p-4" data-testid="old-voiceprints">
    <h2 class="text-title font-semibold">
      {plural(count, 'recording')} to analyze again
    </h2>
    <p class="text-body text-fg-2">
      Their voices were stored by an older speaker model and are only matched with each other.
      People, names, links and your edits stay. A named speaker who is not found again stays in the
      recording's list, and its job says so.
    </p>
    <button type="button" class="btn" aria-disabled={busy} onclick={analyze}>Analyze again</button>
  </section>
{/if}
