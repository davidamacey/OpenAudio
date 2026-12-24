---
sidebar_position: 5
---

# Extract by description

Describe a sound and get two new recordings: that sound, and everything else. The audio engine does it,
with SAM Audio, and it needs a GPU.

## Steps

Open the **Extract** tab:

1. **Describe it.** Say what to pull out, for example "a dog barking".
2. Choose **The whole recording**, or a range you picked on the waveform.
3. Choose how much work to spend: **Fast**, **Balanced** (default) or **Best**.
4. Keep **Also keep everything else (the residual)** ticked if you want the rest.
5. Press **Extract**.

The results are new recordings named after the original and your description: "name: prompt" and
"name: without prompt".

> Screenshot pending: the Extract tab with a prompt and its two results.

## Notes

- A description is 1 to 200 characters, in English.
- The recording is worked on whole, not in pieces. How long it may be depends on the card; a longer one is refused
  with the longest that fits, and a range of it can be extracted.
- The job keeps the seed that was used. Through the API, the same `seed` gives the same result again.
- Through the API, `sound_spans` says where the sound is, when you know it.
- The model is given the text and the audio only, not video.
- The models have their own SAM License, which you accept when you install them: `./openaudio.sh engine-models`. See
  [Download the models](../installation/download-models.md).
- Extraction is imperfect. Listen to the result before you use it.
