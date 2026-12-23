---
sidebar_position: 7
---

# Analysis

Analysis steps add labels and measurements to a recording. Start them from the **Analyze** menu in the
workbench, from the bulk bar in the library, or automatically after upload.

## Steps

| Step | What you get | Model | Needs a GPU | In a full analysis |
| --- | --- | --- | --- | --- |
| Speech detection | Where somebody is speaking | Silero VAD | no | yes |
| Speakers | Who speaks when, and overlaps | pyannote community-1 | yes | yes |
| Transcript | Words with times | Parakeet, Whisper or OpenTranscribe | yes | yes |
| Sound events | Music, applause, animals, traffic and more | CED-base | yes | yes |
| Emotion | An emotion for each speech turn | emotion2vec+ large | yes | yes |
| Measurements | Loudness, peak, tempo and key | ffmpeg and librosa | no | yes |
| Quality score | How clear the speech and sound are | Distill-MOS, Audiobox Aesthetics | yes | yes |
| Search by description | Lets Search find the recording | CLAP2 | yes | yes |
| Duplicates | Copies and shared stretches | Olaf | no | yes |
| Language | The language of each part | VoxLingua107 | yes | no |
| Voice measurements | Pitch, formants and clarity per speaker | Praat | no | no |
| Synthetic voice hint | Voices that may be generated | DF Arena 1B | yes | no |
| Captions | A sentence about what is heard | Voxtral Mini | yes | no |

The last four run only when you ask for them.

The GPU runs one job at a time. A model loads when it is first needed, which can take a minute.

## Running again

A new run replaces the marks a model made. Marks you edited are kept.

## Speakers

Speaker detection gives "Speaker 1", "Speaker 2" and so on, and marks overlapped speech. See
[Speakers and people](./speakers.md). You can set a number or range of speakers, from 1 to 50.

## Sound events

Sound events use the 527 AudioSet classes. The default threshold is 0.3; raise it on the Settings page for fewer
marks.

## Emotion

Each speech turn gets one of: angry, disgusted, fearful, happy, neutral, other, sad, surprised or unknown.
Treat it as a hint.

## Language

VoxLingua107 names one of 107 languages along the recording. It is less reliable on short, noisy or accented
speech. With the local transcriber, a transcript run with no language given detects the language first and picks
the transcriber per language.

## Quality scores

- **Speech quality:** a 1 to 5 opinion score (Distill-MOS).
- **Production quality, complexity, enjoyment and usefulness:** about 1 to 10 (Audiobox Aesthetics).

They are a model's estimate. Use them to compare two versions of a recording, not as an absolute grade.

## Synthetic voice hint

A voice can be marked "Possibly synthetic voice" with a score. Detectors are often wrong on new voices, phone
audio and noisy recordings. It is a hint, never proof. The model has a non-commercial licence.

## Settings

The steps that run after upload, the spoken language, the number of speakers and the thresholds are on the
[Settings page](../configuration/app-settings.md).
