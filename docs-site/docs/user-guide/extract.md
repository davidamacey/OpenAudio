---
sidebar_position: 5
---

# Extract by description

Describe a sound and get two new recordings: that sound, and everything else. It uses SAM Audio and needs a GPU.

## Steps

Open the **Extract** tab:

1. **Describe it.** Say what to pull out, for example "a dog barking".
2. Choose **The whole recording**, or a range you picked on the waveform.
3. Choose the model: **Small, faster** (default) or **Base, finer**.
4. Keep **Also keep everything else (the residual)** ticked if you want the rest.
5. Press **Extract**.

The results are new recordings named after the original and your description: "name: prompt" and
"name: without prompt".

> Screenshot pending: the Extract tab with a prompt and its two results.

## Notes

- A description is 1 to 200 characters.
- Long audio is processed in 25-second pieces and the output is 48 kHz.
- The model is given the text and the audio only, not video.
- The models are gated on Hugging Face and have their own SAM License. See
  [Download the models](../installation/download-models.md).
- Extraction is imperfect. Listen to the result before you use it.
