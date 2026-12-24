---
sidebar_position: 4
---

# Without a GPU

With `GPU_DEVICE_ID=none` in `.env`, `./openaudio.sh start` leaves the GPU worker and the audio engine out, and
`./openaudio.sh health` says so. Setup writes `none` on a machine without an NVIDIA driver and runtime. On another
machine you say so yourself: `GPU_DEVICE_ID=none ./setup-openaudio.sh`. A card that does not answer never
counts as none: setup and `start` stop with the reason and change nothing.

## What works

- Upload and import.
- Noise removal.
- Speech detection.
- Trim, split and redact.
- Spectrogram and voice measurements of a selection.
- Manual labelling and export.
- Collections.
- Clip finding and duplicates.
- "Read" questions, with `TEXT_LLM_URL` set.

## What needs the GPU

- Who spoke when, and the voice measurements of each speaker.
- Sound events.
- Emotion.
- Transcription.
- Extract by description.
- Language of each turn.
- Quality scores.
- Search by description.
- "Listen" questions and captions.

With `GPU_DEVICE_ID=none`, sound events, emotion, language, voice measurements and background noise are skipped
at once, and the job says that the audio engine is not deployed. "Listen" questions and captions are refused with
the reason. Any other job for the GPU worker stays queued and is marked failed after 12 hours.

Only the audio engine measures the voices of speakers and background noise. With `ENGINE_URL` empty there is no
engine at all, and a request for either is refused with that reason.

Cleaning asks for quality scores by default, so those wait too. Untick **Score quality before and after** in the
Clean tab.

Uploads are analysed automatically with speech detection, speakers, measurements, quality and search. On a
machine without a GPU, choose the steps on the Settings page. See [App settings](../configuration/app-settings.md).
