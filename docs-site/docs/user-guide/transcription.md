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

The audio engine does, in the same job as the speakers and the rest of the analysis. It chooses the model from the
language of the recording:

| Case | Model |
| --- | --- |
| 25 European languages | Parakeet TDT 0.6b v3 |
| Other languages | Whisper |

Parakeet covers: bg, hr, cs, da, nl, en, et, fi, fr, de, el, hu, it, lv, lt, mt, pl, pt, ro, sk, sl, es, sv, ru
and uk.

When only one of the two is installed on the engine, that one transcribes everything, and the job says so. With
Parakeet alone the engine does not check the language either, and the job says that too.

## One language for a recording

A recording is transcribed in one language: the one on the Settings page, or the one the engine hears. Parts in
another language can come out wrong. When the language step hears more than one, the job names them; split the
recording there and transcribe the parts.

## Who said which word

The engine names the speaker of every word, and that is what is stored. A turn you made or changed yourself
decides for the words in it.

Running speaker detection alone, later, keeps that: a word stays with the speaker the engine named for it, and your
own turns still decide. Only words in a turn of a speaker who is new go to that one, by their times. A transcript of
another model has no speaker per word, so there the times decide.

A server without the audio engine set up (`ENGINE_URL` empty) uses the models in the app's own store, on the GPU
worker.
