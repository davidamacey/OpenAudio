---
sidebar_position: 3
---

# Download the models

Models live in the folder `MODEL_STORE_DIR` on the host (`./model_store` by default). The containers mount it
read-only at `/models` and run offline. Only the model downloader writes to it.

```bash
./openaudio.sh models
```

This downloads anything that is missing or damaged and writes a card for each model into the store. Every file
is pinned to a revision and checked against its size and checksum.

## Size

The full set is about 31 GB. [Models](../models/overview.md) lists each model with its size and licence.

## Gated models

Most models download without an account. These are gated on Hugging Face:

- [pyannote community-1](https://huggingface.co/pyannote/speaker-diarization-community-1): who spoke when.
- SAM Audio [small](https://huggingface.co/facebook/sam-audio-small) and
  [base](https://huggingface.co/facebook/sam-audio-base): extract by description.

To get them:

1. Sign in to Hugging Face and accept the licence on each page. SAM Audio pages need manual approval.
2. Create an access token.
3. Put `HF_TOKEN=...` in `.env`.
4. Run `./openaudio.sh models`.

Only the downloader container receives the token. The app never does.

A model that fails to download does not stop the others.

## Other commands

| Command | What it does |
| --- | --- |
| `./openaudio.sh models --verify` | Check the store against the manifest, offline. |
| `./openaudio.sh models --verify --quick` | Check file sizes only. |
| `./openaudio.sh models --only dpdfnet` | Fetch one entry. Repeat `--only` for more. |
| `./openaudio.sh models --cards` | Write the model cards only. |
| `./openaudio.sh models --list-extra` | List files in the store that the manifest does not account for. |

## Licences

Model weights are third-party. Their licences differ and some are non-commercial. Read the cards before you use
the output commercially.

## The audio engine's models

The audio engine, the service `ot-engine`, has a store of its own: `ENGINE_MODELS_DIR` on the host
(`./engine_models` by default). `./openaudio.sh start` stops with this command while it is empty:

```bash
./openaudio.sh engine-models
```

It installs what the engine starts with (transcription, speakers and text search), what `ENGINE_CAPABILITIES`
and `ENGINE_MODEL_SETS` ask for, and repairs sets that are damaged or of another version. Sizes and free space
are shown first. Restart the engine afterwards: `./openaudio.sh restart ot-engine`.

| Command | What it does |
| --- | --- |
| `./openaudio.sh engine-models --choose` | Ask which capabilities to add, keep the answer in `.env`, then install. |
| `./openaudio.sh engine-models --list` | List capabilities, model sets, sizes, licences and state. |
| `./openaudio.sh engine-models --status` | Check the sets of this installation. Exit code 1 if one is not whole. |

Some sets have a licence of their own, for example the ones for separation. It is shown, and you accept it
before anything is downloaded. Without a terminal, name it in `ENGINE_ACCEPT_LICENCES`. A set whose licence
restricts its use is marked and is only installed when you ask for it.
