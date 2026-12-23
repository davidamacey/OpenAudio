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

The default set is about 56 GB. Two large fallback entries (about 11 GB together) are fetched only when named.
[Models](../models/overview.md) lists each model with its size and licence.

## Gated models

Most models download without an account. These are gated on Hugging Face:

- [pyannote community-1](https://huggingface.co/pyannote/speaker-diarization-community-1): who spoke when.
- SAM Audio [small](https://huggingface.co/facebook/sam-audio-small) and
  [base](https://huggingface.co/facebook/sam-audio-base): extract by description.
- SAM Audio [judge](https://huggingface.co/facebook/sam-audio-judge): part of the download set, although extraction does not
  load it today.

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
