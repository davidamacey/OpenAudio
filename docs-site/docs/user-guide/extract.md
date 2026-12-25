---
sidebar_position: 5
---

# Extract by description

Describe a sound and get two new recordings: that sound, and everything else. The audio engine does it,
with SAM Audio, and it needs a GPU.

## Steps

Open the **Extract** tab:

1. **Describe it.** Say in English what to pull out, for example "a dog barking".
2. **Where.** Choose **The whole recording** or **Only a part**. Drag on the waveform and press **Work on**, or
   type the start and the end.
   Under **The sound is here** you can mark places where you hear the sound. This is optional and helps the model.
   Drag over the sound and press **Mark**, or type the times. Marked places are drawn on the waveform.
   **Find the sound for me** lets a model listen for the sound and use the places where it hears it:
   **When no place is marked** (default), **Always**, which adds them to the places you marked, or **Never**. It
   looks in at most 4 hours at once; for a longer part the form says so before you start. When the audio engine has no
   model for this, the tab says why, and extraction works from your description and your places.
3. **Quality.** Choose how much work to spend: **Fast**, **Balanced** (default) or **Best**.
   **Advanced** has the seed, and whether to keep everything else (the rest).
4. Press **Extract**. You can cancel it, or leave the page while it runs.

The results are new recordings named after the original and your description: "name: prompt" and
"name: without prompt". The original is never changed.

## Compare by ear

**Compare and keep** plays the original, the sound and the rest together, and you hear one of them. Switch at any
moment: the position stays and there is no gap. **Play all at about the same loudness** turns the louder ones down in
the player only, so that louder does not sound better.

**How this was made** shows the description, the places you marked, whether the sound was to be found
for you, quality, seed, model, licence and watermark of a result.
**Use these settings again** puts them back in the form.

> Screenshot pending: the Extract tab with a prompt and its two results.

## Notes

- A description is 1 to 200 characters, in English.
- The recording is worked on whole, not in pieces. How long it may be depends on the card; a longer one is refused
  with the longest that fits, and a range of it can be extracted.
- The same seed with the same settings gives the same result again.
- When the audio engine cannot do this, the tab says why. `GET /api/v1/sound-tools` answers the same, and whether it
  can find the sound for you (`find_spans`, with `find_spans_reason` when it cannot).
- The audio engine does not tell where it found a sound, so a result says only what was asked for.
- The model is given the text and the audio only, not video.
- The models have their own SAM License, which you accept when you install them: `./openaudio.sh engine-models`. See
  [Download the models](../installation/download-models.md).
- Extraction is imperfect. Listen to the result before you use it.
