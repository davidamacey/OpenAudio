---
sidebar_position: 1
---

# Models

This page is generated from `models/manifest.yaml` by `docs-site/scripts/gen-reference.mjs`. Do not edit it by hand.

The default download is 55.8 GB. Entries marked "on demand" add
10.7 GB and are fetched only with `--only`. See
[Download the models](../installation/download-models.md).

Each model keeps its own licence. Some are non-commercial. Read the card before you use the output
commercially.

| Model (card) | Task | Used for | Size | Licence | Gated | Runs on |
| --- | --- | --- | --- | --- | --- | --- |
| [dpdfnet](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/dpdfnet.md) | enhance | Noise removal | 25 MB | Apache-2.0 | no | CPU |
| [silero-vad](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/silero-vad.md) | vad | Speech detection | 2 MB | MIT | no | CPU |
| [ced-base](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/ced-base.md) | events | Sound events | 343 MB | Apache-2.0 | no | GPU |
| [ced-labels](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/ced-labels.md) | events | Class names for CED | under 1 MB | MIT | no | data file |
| [ast-audioset](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/ast-audioset.md) | events | Fallback sound tagger | 346 MB | BSD-3-Clause | no | Not loaded |
| [pyannote-community-1](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/pyannote-community-1.md) | diarization | Who spoke when | 33 MB | CC-BY-4.0 | yes | GPU |
| [wespeaker-resnet34-LM](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/wespeaker-resnet34-LM.md) | embedding | Speaker embeddings; the pyannote pipeline carries its own | 27 MB | CC-BY-4.0 | no | Not loaded |
| [emotion2vec-plus-large](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/emotion2vec-plus-large.md) | emotion | Emotion | 1.9 GB | FunASR model licence (Apache-2.0 in the ModelScope card) | no | GPU |
| [parakeet-tdt-0.6b-v3](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/parakeet-tdt-0.6b-v3.md) | transcription | Transcription, 25 European languages | 2.5 GB | CC-BY-4.0 | no | GPU |
| [whisper-large-v3-turbo](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/whisper-large-v3-turbo.md) | transcription | Transcription, other languages | 1.6 GB | MIT | no | GPU |
| [sam-audio-small](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/sam-audio-small.md) | separation | Extract by description (default) | 5.1 GB | SAM License | yes | GPU |
| [sam-audio-base](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/sam-audio-base.md) | separation | Extract by description (finer) | 7.7 GB | SAM License | yes | GPU |
| [sam-audio-judge](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/sam-audio-judge.md) | separation | SAM Audio re-ranker | 6.1 GB | SAM License | yes | Not loaded |
| [pe-a-frame-large](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/pe-a-frame-large.md) | separation | SAM Audio span predictor | 6.1 GB | Apache-2.0 | no | Not loaded |
| [laion-clap-checkpoints](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/laion-clap-checkpoints.md) | separation | SAM Audio re-ranker checkpoint | 1.9 GB | CC0-1.0 | no | Not loaded |
| [imagebind-huge](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/imagebind-huge.md) | separation | SAM Audio re-ranker | 4.8 GB | CC-BY-NC-SA-4.0 | no | Not loaded |
| [t5-base](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/t5-base.md) | separation | Text encoder of SAM Audio | 894 MB | Apache-2.0 | no | GPU |
| [roberta-base](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/roberta-base.md) | separation | Needed by the laion_clap package | 502 MB | MIT | no | support file |
| [bert-base-uncased](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/bert-base-uncased.md) | separation | Tokenizer for the laion_clap package | under 1 MB | Apache-2.0 | no | support file |
| [bart-base](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/bart-base.md) | separation | Tokenizer for the laion_clap package | 3 MB | Apache-2.0 | no | support file |
| [speechbrain-lid-voxlingua107](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/speechbrain-lid-voxlingua107.md) | language | Language of each turn | 85 MB | Apache-2.0 | no | GPU |
| [clap2-large](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/clap2-large.md) | audio_embedding | Search by description | 1.4 GB | Apache-2.0 | no | GPU; query text on CPU |
| [clap2-small](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/clap2-small.md) (on demand) | audio_embedding | Smaller search model | 416 MB | Apache-2.0 | no | Not loaded |
| [audiobox-aesthetics](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/audiobox-aesthetics.md) | quality | Quality scores | 415 MB | CC-BY-4.0 | no | GPU |
| [df-arena-1b](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/df-arena-1b.md) | antispoof | Synthetic voice hint | 4.6 GB | Non-commercial (LICENSE.txt in the repository) | no | GPU |
| [wav2vec2-xls-r-1b-config](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/wav2vec2-xls-r-1b-config.md) | antispoof | Configuration for DF Arena | under 1 MB | Apache-2.0 | no | data file |
| [voxtral-mini-3b](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/voxtral-mini-3b.md) | captioning | "Listen" questions and captions | 9.4 GB | Apache-2.0 | no | GPU |
| [gemma-4-e2b-it](https://github.com/davidamacey/OpenAudio/blob/main/models/cards/gemma-4-e2b-it.md) (on demand) | captioning | Fallback for Voxtral | 10.3 GB | Apache-2.0 | no | Not loaded |

"Not loaded" means the download includes the files, or offers them, but the current code does not load them.

## Not in the store

These ship inside the images or run elsewhere:

| Model or tool | Used for | Licence | Runs on |
| --- | --- | --- | --- |
| Distill-MOS | Speech quality score | MIT | CPU, inside the GPU worker |
| Olaf | Clip finding and duplicates (audio fingerprints) | AGPL-3.0 | CPU |
| Praat (Parselmouth) | Voice measurements | GPL-3.0 | CPU |
| Your language model (`TEXT_LLM_URL`) | "Read" questions | yours | your server |
| Your OpenTranscribe server | Transcription, when configured | yours | your server |
