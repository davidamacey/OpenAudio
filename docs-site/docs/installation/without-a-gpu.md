---
sidebar_position: 4
---

# Without a GPU

With `GPU_DEVICE_ID=none` in `.env`, `./openaudio.sh start` leaves the GPU worker and the audio engine out, and
`./openaudio.sh health` says so. Setup writes `none` on a machine without an NVIDIA driver and runtime. On another
machine you say so yourself: `GPU_DEVICE_ID=none ./setup-openaudio.sh`. A card that does not answer never
counts as none: setup and `start` stop with the reason and change nothing.

With [the engine of OpenTranscribe](./gpu-cards.md#the-engine-of-opentranscribe) most of the second list below works
without a card for OpenAudio. Only speech quality, search by description, "Listen" questions and captions are missing.

## What works

- Upload and import.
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
- Extract by description, and noise removal: both are the audio engine's.
- Language of each turn.
- Speech quality and sound quality.
- Search by description.
- "Listen" questions and captions.

With `GPU_DEVICE_ID=none`, sound events, emotion, language, voice measurements, background noise and sound quality are skipped
at once, and the job says that the audio engine is not deployed. Cleaning, extraction, "Listen"
questions and captions are refused with the reason. Any other job for the GPU worker stays queued and is marked failed after 12 hours.

Only the audio engine measures the voices of speakers and background noise and rates the sound. With `ENGINE_URL`
empty there is no engine at all, and a request for one of them is refused with that reason.

Uploads are analysed automatically with speech detection, speakers, measurements, quality and search. On a
machine without a GPU, choose the steps on the Settings page. See [App settings](../configuration/app-settings.md).
