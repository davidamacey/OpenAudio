# OpenAudio

Clean, extract, analyse and label audio on your own machine, with no cloud service.

## What it does

- **Clean:** remove background noise, set loudness, compare before and after.
- **Extract:** describe a sound ("car horn") and get it, and everything else, as new files.
- **Label:** who spoke when, speech, sound events, emotion and words, all editable by hand; export to RTTM,
  Audacity, CSV, JSON, SRT, VTT or TextGrid.
- **Organise:** collections, people recognised across recordings, batch work, microphone recording.
- **Automate:** a small tool API (`/v1`) that a chat assistant such as Open WebUI can call.

Originals are never changed: every cleaned or cut version is a new recording linked to its source.

## Requirements

Docker with Compose. An NVIDIA GPU (8 GB or more) with the NVIDIA Container Toolkit for speaker, event, emotion,
transcription and extraction work; cleaning and editing run without one.

## Start

```bash
./setup-openaudio.sh              # writes .env and passwords
./openaudio.sh models             # fills the model store; gated models need HF_TOKEN
./openaudio.sh start
```

Then open <http://localhost:5473>. API documentation is at <http://localhost:5474/docs>.

There are no user accounts: run it on a network you trust. Set `API_TOKEN` to protect `/v1`.

## Screenshots

![Library](docs/screenshots/library.png)

![Recording workbench](docs/screenshots/workbench.png)

## Models

| Job | Model |
| --- | --- |
| Noise removal | DPDFNet (CPU) |
| Speech detection | Silero VAD (CPU) |
| Who spoke when | pyannote community-1 |
| Sound events | CED-base |
| Emotion | emotion2vec+ large |
| Words with timestamps | Parakeet TDT v3, Whisper large-v3-turbo, or an OpenTranscribe server |
| Extract by description | SAM Audio small or base |

Each model has a card in `models/cards/` with its source and licence.

## Development

See [`CLAUDE.md`](CLAUDE.md) for commands and layout and [`docs/design/revival_plan.md`](docs/design/revival_plan.md)
for the design. Licence: AGPL-3.0.
