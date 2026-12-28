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
| Speakers | Who speaks when, and overlaps | the audio engine | yes | yes |
| Transcript | Words with times | Parakeet or Whisper, in the audio engine | yes | yes |
| Sound events | Music, applause, animals, traffic and more | CED-base | yes | yes |
| Emotion | An emotion for each speech turn | emotion2vec+ large | yes | yes |
| Measurements | Loudness, peak, tempo and key | ffmpeg and librosa | no | yes |
| Speech quality | How clean the speech sounds, from 1 to 5 | Distill-MOS | yes | yes |
| Search by description | Lets Search find the recording | CLAP2 | yes | yes |
| Duplicates | Copies and shared stretches | Olaf | no | yes |
| Language | The language of each part | VoxLingua107 | yes | no |
| Voice measurements | Pitch, formants and clarity per speaker | the audio engine | no | no |
| Captions | A sentence about what is heard | Voxtral Mini | yes | no |
| Background noise | How far speech is above the background, and loud sounds | the audio engine | no | no |
| Sound quality | Enjoyment, usefulness, complexity and production quality, about 1 to 10 | Audiobox Aesthetics, in the audio engine | yes | no |

The last five run only when you ask for them. Background noise, voice
measurements and sound quality need the audio engine.

The GPU runs one job at a time. A model loads when it is first needed, which can take a minute.

## Running again

A new run replaces the marks a model made. Marks you edited are kept.

## With the audio engine

When a server has the audio engine, speakers, transcript, sound events, emotion, language, voice measurements,
background noise and sound quality run as one job, "Sound and voice analysis", which reads the recording once. No
other model does one of these steps instead. One the engine cannot do is skipped, and the job says why: its model
is not installed, it is paused or switched off, or this server has no engine. The other steps run all the same.
When one of them has no result, or only a part of one, a complete earlier result stays and the job says why. A
partial result is used only when there is no complete one. For a recording of more than about two hours, the
scores of the 20 most likely sounds of every second are kept instead of all 527.

You can merge speakers and edit turns while the job runs: the results go to the speakers who are there when it
ends.

While the engine is busy, the job waits and tries again, for up to 6 hours; while it cannot be reached, for up to
15 minutes. The job shows what it waits for, and when it gives up, the steps after it still run. If the engine stops twice while it works on the job, the job fails. If the engine
refuses the job, the job fails at once with the reason. Cancelling the job or deleting the recording also stops
the work in the engine.

## Speakers

Speaker detection gives "Speaker 1", "Speaker 2" and so on, and marks overlapped speech. See
[Speakers and people](./speakers.md).

The audio engine finds the number of speakers itself. It cannot be told one: when you give a number or a range, the
job says that it was not used.

## Sound events

The audio engine reports the sounds for which it has a threshold of their own, chosen by measurement, and uses that
threshold for each. To have one threshold for all of them instead, choose **One for all sounds** on the Settings page:
a higher one gives fewer marks. **Measured for each sound** goes back. A sound the engine has no threshold for is not
reported either way.

A server without the audio engine uses its own model with the 527 AudioSet classes, and 0.3 for all of them unless you
choose another number.

When the audio engine did the analysis, the timeline has a **Sound event sensitivity** slider. Moving it shows the
events of another threshold in a preview lane at once, from the scores the analysis stored; nothing is analysed
again. The preview follows the rule the engine states for its model.

**Keep this** makes the previewed events the recording's events:

- They replace the events the audio engine found. Only a new analysis brings those back.
- Labels you made or edited stay. Events you deleted come back when they are among the previewed ones.
- They stay marked as approximate: on the timeline, in the label list and beside the slider.

For recordings of more than about 2 hours only the 20 highest scores of each window are stored, and the slider ends
at the threshold below which they are not enough.

The slider needs a model whose events can be recomputed from its stored scores, and the audio engine says for each
analysis whether they can. Models that hear in steps finer than a window, or whose windows overlap, do not allow
it: for another threshold, change the one on the Settings page and analyse the recording again. The engine's model for
named sounds is one of these. It sends no scores, and its laughter needs a second model to agree, which stored scores of
the first could not show. The slider is also off when an older engine says nothing, and when there are no stored scores.
The text beside it gives the reason.

Where the slider works, it is one threshold for all sounds. Until you move it, it says when each sound had its own.

## Emotion

Each speech turn gets one of: angry, disgusted, fearful, happy, neutral, other, sad, surprised or unknown.
Treat it as a hint.

With the audio engine this step is **experimental**. Its model knows only angry, happy and sad, and in tests it found
fewer than half of them. A turn without a strong enough score, such as a calm one, gets no emotion:
the timeline shows "No clear emotion", and the scores stay with the mark. The job says how many turns that were.

## Language

VoxLingua107 names one of 107 languages along the recording. It is less reliable on short, noisy or accented
speech. A transcript with no language given runs this step too, so the job can say when a recording has more than
one language. See [Transcription](./transcription.md#one-language-for-a-recording).

## Quality scores

**Speech quality** is a 1 to 5 opinion score of the speech (Distill-MOS).

**Sound quality** is four ratings of the whole recording, speech or not, about 1 to 10 each, by Audiobox Aesthetics
in the audio engine:

- **Enjoyment:** the impression on a listener: emotional impact, artistic skill and expression.
- **Usefulness:** how likely somebody would use it as material for something new.
- **Complexity:** how many parts the sound has. Low is not worse.
- **Production quality:** the technical side: clarity, fidelity, dynamics, frequencies and spatial sound.

The meanings are from [the paper of the model](https://arxiv.org/abs/2502.05139). The numbers are shown as the model
gives them, with its name and licence. Press **Rate the sound** on the **Measure** tab, or tick **Sound quality** in the
settings to rate every upload and every cleaned recording. When the model did not run, the tab says why, for example
that it is not installed on the engine. Ratings made before the audio engine did this stay, without a model's name.

Both are a model's estimate. Use them to compare two versions of a recording, not as an absolute grade.

## Settings

The steps that run after upload, the spoken language, the number of speakers and the thresholds are on the
[Settings page](../configuration/app-settings.md).
