---
sidebar_position: 8
---

# Transcription

A transcript holds words with their times, grouped into turns per speaker.

## Make a transcript

Open the **Transcript** tab and press **Transcribe**. This runs speaker detection and transcription. It needs a
GPU.

## Read and correct

- Click a word to hear it. Shift-click to pick a run of words.
- Correct the text of a turn with the pencil.
- Rename a speaker in place.
- Press **Export** for SRT, VTT and other [formats](./import-export.md).

> Screenshot pending: the Transcript tab.

## Which model transcribes

| Case | Model |
| --- | --- |
| 25 European languages | Parakeet TDT 0.6b v3 |
| Other languages, or Parakeet cannot be loaded | Whisper large-v3-turbo |
| `TRANSCRIPTION_PROVIDER=opentranscribe` | Your OpenTranscribe server |

Parakeet covers: bg, hr, cs, da, nl, en, et, fi, fr, de, el, hu, it, lv, lt, mt, pl, pt, ro, sk, sl, es, sv, ru
and uk.

## Using OpenTranscribe

Set these in `.env` and start again:

```ini
TRANSCRIPTION_PROVIDER=opentranscribe
OPENTRANSCRIBE_URL=http://<your-opentranscribe-server>
OPENTRANSCRIBE_API_TOKEN=<service token>
```

The token needs the scopes `media:submit`, `media:read` and `media:delete`. OpenAudio uploads the audio, waits
for the result, fetches it and deletes the upload. It waits at most `OPENTRANSCRIBE_TIMEOUT_S` seconds. No
language is passed with the upload.

The transcription job still runs on the GPU worker, so the GPU worker must be running.
