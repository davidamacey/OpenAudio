# OpenAudio

Clean, extract, analyse and label audio on your own machine, with no cloud service.

Documentation: <https://davidamacey.github.io/OpenAudio/> (source in [`docs-site/`](docs-site/README.md)).

## What it does

- **Clean:** remove background noise, set loudness, compare before and after.
- **Extract:** describe a sound ("car horn") and get it, and everything else, as new files.
- **Label:** who spoke when, speech, sound events, emotion and words, all editable by hand; export to RTTM,
  Audacity, CSV, JSON, SRT, VTT or TextGrid.
- **Understand:** spectrogram and voice measurements, speech and sound quality scores and the language of each turn.
- **Find:** search by describing a sound, find where a clip occurs in other recordings, and spot duplicates.
- **Ask:** put a question about a recording to a small audio model, or to a language model you run yourself,
  which gets the text of the analysis and never the audio.
- **Organise:** collections, people recognised across recordings, batch work, microphone recording.
- **Automate:** a small tool API (`/v1`) that a chat assistant such as Open WebUI can call.

Originals are never changed: every cleaned or cut version is a new recording linked to its source.

## Requirements

- Linux on x86_64.
- Docker Engine with the Compose plugin, version 2.24.4 or newer (tested with 5.8), and `curl`.
- Disk: about 11 GB for the images and 31 GB for the full set of models, plus your audio.
- Optional: an NVIDIA GPU (8 GB or more) with the
  [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).
  See [Without a GPU](#without-a-gpu).

The containers run as user 1000. If your user has another id, give user 1000 write access to the model store
folders (`MODEL_STORE_DIR`, `ENGINE_MODELS_DIR`), or the models cannot be downloaded, and make it the owner of
the file `secrets/ot_engine_client_openaudio`.

## Install

One line: it fetches the compose files and scripts into `~/openaudio` (it asks), writes `.env` with new
passwords, pulls the images and downloads the models.

```bash
curl -fsSL https://raw.githubusercontent.com/davidamacey/OpenAudio/v0.2.0/setup-openaudio.sh | bash
cd ~/openaudio
./openaudio.sh start
```

Or from a clone:

```bash
git clone https://github.com/davidamacey/OpenAudio.git
cd OpenAudio
./setup-openaudio.sh
./openaudio.sh start
```

Both use the published images. From a clone, `./setup-openaudio.sh --build` builds them from the checkout
instead; do that too if an image cannot be pulled. `./setup-openaudio.sh --help` lists the options, for
example `--yes` to install without questions.

## First start

`./openaudio.sh start` returns when the services are healthy; the API prepares the database on the way.
`./openaudio.sh health` shows each service. Then open <http://localhost:5473>. API documentation is at
<http://localhost:5474/docs>.

There are no user accounts, and the web UI and API listen on every network interface: run it on a network you
trust, or set `API_BIND_ADDRESS=127.0.0.1` in `.env`. Setup generates `API_TOKEN`, which protects `/v1`.
Open it from any device on your network by IP address or machine name (`http://my-server:5473`,
`http://nas.local:5473`); only a public domain name pointing at it has to be added to `ALLOWED_HOSTS`.

`./openaudio.sh help` lists the other commands (stop, logs, restart and so on).

## Models and the Hugging Face token

Most models download without an account. These are gated on Hugging Face:

- [pyannote community-1](https://huggingface.co/pyannote/speaker-diarization-community-1): who spoke when.
- SAM Audio ([small](https://huggingface.co/facebook/sam-audio-small) and
  [base](https://huggingface.co/facebook/sam-audio-base)): extract by description.

For them, accept the licence on each page, create a token, put `HF_TOKEN=...` in `.env` and run:

```bash
./openaudio.sh models
```

The same command downloads anything that is missing or damaged. The audio engine (`ot-engine`) has a store of
its own, which setup offers to fill and which it needs before the first start:

```bash
./openaudio.sh engine-models
```

One engine does everything on one card. With a second card, a second engine can remove noise and extract sounds while
the first goes on with speech: see [The audio engine](docs/engine.md).

If OpenTranscribe runs on the same machine, OpenAudio can use its engine and start none:
`./setup-openaudio.sh --engine shared --opentranscribe <folder>`. See
[The engine of OpenTranscribe](docs/engine.md#the-engine-of-opentranscribe).

Some licences are non-commercial: see the
cards in `models/cards/`.

## Without a GPU

`./openaudio.sh start` leaves the GPU worker and the audio engine out, and `./openaudio.sh health` says so.

- **Works:** upload and import, noise removal, speech detection, trim, split and redact, spectrogram and voice
  measurements, manual labelling and export, collections, clip finding and duplicates, and "Read" questions.
- **Needs the GPU:** who spoke when, sound events, emotion, transcription,
  extract by description, language, quality scores, search by description and "Listen" questions. Such a job
  stays queued and is marked failed after 12 hours. Cleaning asks for quality scores by default, so those wait
  too.

## Questions and older recordings

For "Read" questions, point `TEXT_LLM_URL` at an OpenAI-compatible server (see `.env.example`). Recordings
analysed before these features existed get their results with:

```bash
docker compose exec backend python -m app.cli.backfill --steps fingerprint,quality,embed --dry-run
docker compose exec backend python -m app.cli.backfill --steps fingerprint,quality,embed
```

A quality score is a hint from a model, not proof.

## Update

Make a [backup](#backup-and-restore) first. The database is migrated when the new version starts. `IMAGE_TAG`
in `.env` names the release of the images; setup sets it to the release of the compose files, so the two always
match.

An installation made with the one-line installer: run the installer of the newer release (the
[releases page](https://github.com/davidamacey/OpenAudio/releases) lists them; put its number in place of
`0.2.0`). It refreshes the compose files and scripts, keeps `.env` and moves `IMAGE_TAG` to that release.
Then update.

```bash
curl -fsSL https://raw.githubusercontent.com/davidamacey/OpenAudio/v0.2.0/setup-openaudio.sh | bash -s -- --no-models
cd ~/openaudio
./openaudio.sh engine-models
./openaudio.sh update
./openaudio.sh models
```

A clone: check out the release, and let setup move `IMAGE_TAG` to it.

```bash
git fetch --tags
git checkout v0.2.0
./setup-openaudio.sh --env-only
./openaudio.sh engine-models
./openaudio.sh update
./openaudio.sh models
```

`update` pulls the images of `IMAGE_TAG`, or rebuilds them for a `--build` or development installation. Without
a newer installer first, it only fetches the same release again.

## Backup and restore

Back up the database, the audio files and `.env` (it holds the database password). Run in the installation
folder:

```bash
./openaudio.sh db backup
docker compose run --rm --no-deps -T --entrypoint tar backend -C /data --exclude=./scratch -czf - . > backups/media.tar.gz
cp .env backups/openaudio.env
```

To restore, install OpenAudio, then copy the `backups` folder back and run these, with the name of your dump
file. On a new machine, first run `cp backups/openaudio.env .env` before the first start.

```bash
./openaudio.sh start
./openaudio.sh db restore backups/openaudio_YYYYMMDD_HHMMSS.dump
docker compose run --rm --no-deps -T --entrypoint tar backend -C /data -xzf - < backups/media.tar.gz
./openaudio.sh restart
```

## Uninstall

This removes the containers and **all recordings and labels**; it asks first.

```bash
./openaudio.sh purge
docker image rm davidamacey/openaudio-backend davidamacey/openaudio-gpu davidamacey/openaudio-frontend davidamacey/openaudio-postgres
```

Then delete the installation folder, and the model store if `MODEL_STORE_DIR` points elsewhere.

## A second instance

Give it another name (`COMPOSE_PROJECT_NAME`, which names its containers, volumes and data), its own folder
and its own ports. It can share the model store of the first:

```bash
curl -fsSL https://raw.githubusercontent.com/davidamacey/OpenAudio/v0.2.0/setup-openaudio.sh |
    COMPOSE_PROJECT_NAME=openaudio2 OPENAUDIO_DIR="$HOME/openaudio2" MODEL_STORE_DIR="$HOME/openaudio/model_store" \
        FRONTEND_PORT=6473 BACKEND_PORT=6474 FLOWER_PORT=6475 POSTGRES_PORT=6476 REDIS_PORT=6477 \
        PUBLIC_BASE_URL=http://localhost:6473 bash -s -- --no-models
cd ~/openaudio2
./openaudio.sh start
```

Both instances use the same images, and their GPU workers share the card's memory. On an Open WebUI network the
second API is named `openaudio2-api`.

## Screenshots

![Library](docs/screenshots/library.png)

![Recording workbench](docs/screenshots/workbench.png)

## Models

| Job | Model |
| --- | --- |
| Noise removal | DPDFNet, in the audio engine |
| Speech detection | Silero VAD (CPU) |
| Who spoke when | speakrs, in the audio engine |
| Sound events | CED-base |
| Emotion | emotion2vec+ large |
| Words with timestamps | Parakeet TDT v3 or Whisper, in the audio engine |
| Extract by description | SAM Audio, in the audio engine |
| Language of each turn | SpeechBrain VoxLingua107 |
| Search by description | CLAP2 large |
| Speech quality | Distill-MOS |
| Sound quality | Audiobox Aesthetics, in the audio engine |
| Questions about the audio | Voxtral Mini 3B |
| Clip finding and duplicates | Olaf audio fingerprints (CPU, no model) |

Each model has a card in `models/cards/` with its source and licence.

## Development

From a clone, this builds the development images (with the test tools), mounts the sources and reloads on
change:

```bash
./setup-openaudio.sh --dev
./openaudio.sh start
```

On an existing installation `--dev` and `--build` change the mode in `.env`; for the published images again,
set `COMPOSE_FILE` as `.env.example` has it.

See [`CLAUDE.md`](CLAUDE.md) for commands and layout and [`docs/design/revival_plan.md`](docs/design/revival_plan.md)
for the design. Licence: AGPL-3.0.
