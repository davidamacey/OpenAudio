# The audio engine

OpenAudio leaves its model work to OpenTranscribe's audio engine: transcription, speakers, sound events, emotion,
language, voice measures, background noise, sound quality, noise removal and extraction by description. The engine is a service of the
same compose project. It publishes no port, has no way out to the internet and reads your recordings, never writes them.

If you run OpenTranscribe on the same machine, OpenAudio can use its engine instead of a second one: see
[The engine of OpenTranscribe](#the-engine-of-opentranscribe).

## One engine or two

| | A: one engine | B: two engines |
| --- | --- | --- |
| Services | `ot-engine` | `ot-engine` and `ot-engine-sound` |
| Cards | one | one each |
| Speech and analysis | `ot-engine` | `ot-engine` |
| Noise removal and extraction | `ot-engine`, by turns with the rest | `ot-engine-sound`, at the same time as the rest |
| Choose it when | you have one card, or extract sounds now and then | you have a second card and extract sounds often |

A is the default. Extraction by description (SAM Audio) takes the memory it finds free on the card. With one engine it
waits until speech gives memory back, and speech loads its model again afterwards.

Two engines on one card are refused. Each plans its memory when it starts and neither knows what the other takes
later. One engine does all the work of one card.

### Set it up

`nvidia-smi -L` lists the cards. A, on card `<a>`:

```bash
GPU_DEVICE_ID=<a> ./setup-openaudio.sh
```

B, with the second engine on card `<b>`:

```bash
ENGINE_SOUND_GPU_DEVICE_ID=<b> ./setup-openaudio.sh
./openaudio.sh engine-models --choose      # noise removal and separation are not installed by default
./openaudio.sh restart
```

Setup adds `docker-compose.engine-sound.yml` to `COMPOSE_FILE` and makes the second engine's secret. Back to A:

```bash
ENGINE_SOUND_GPU_DEVICE_ID=none ./setup-openaudio.sh
./openaudio.sh restart
```

Setup and `./openaudio.sh start` stop with the reason when both engines have the same card, also when one is named by its number and
the other by its UUID; when `nvidia-smi` does not list both; when the card for audio questions (Voxtral,
`LISTEN_GPU_DEVICE_ID`) is the second engine's; or when `.env` has the card without the compose file or the reverse.

### Which engine gets a job

Each engine says itself what it serves, and OpenAudio asks before it sends anything.

1. An analysis always goes to `ot-engine`. A step it does not serve is skipped with the reason.
2. For noise removal and extraction the second engine is asked first, then `ot-engine`. The first that has the work gets
   it, so when both have it, it is the second engine.
3. An engine that has the work but cannot do it now, for example paused or without room, keeps it: the job fails with
   that reason. An engine that does not answer keeps it too: the job waits up to 15 minutes, says so, and then fails.
   Nothing moves to `ot-engine` then, because that would load extraction beside speech.

When one engine is down, only its own work waits. `/health/ready` and the Models page name the engine.

### An engine you run yourself

OpenAudio's API and its worker for the engine read `ENGINE_SOUND_URL` (`http://<host>:8711`) and
`ENGINE_SOUND_SECRET_FILE`, the file with that engine's secret; `docker-compose.engine-sound.yml` sets both. They do not
start with an address without a secret file, with a file that is not there, with the first engine's secret file, or with
the first engine's address.

## The engine of OpenTranscribe

One engine then works for both apps. OpenAudio starts none, needs no card for it and downloads no engine models.

### Set it up

In the folder of OpenTranscribe, with every app that shares its engine in the list:

```bash
./opentr.sh start prod --with-engine-share openaudio
```

It stops when it does not know the volume of your recordings yet. The first setup below makes that volume, also when it
then stops because the secret is missing. So for a new OpenAudio run the setup first, then the line above, then the setup again:

```bash
./setup-openaudio.sh --engine shared --opentranscribe <folder of OpenTranscribe>
./openaudio.sh start
```

Without options, setup of a new install asks. `--opentranscribe` also takes the secret file itself, when you may not
read the folder. Setup copies that secret to `secrets/ot_engine_client_openaudio_shared` (mode 0600), checks that the network
`ot-engine-shared` is there, and adds `docker-compose.engine-shared.yml` to `COMPOSE_FILE`. When one of them is missing it
stops, says what to do in OpenTranscribe and leaves OpenAudio as it was. The next runs of setup keep the shared engine.

An instance that is not called `openaudio` has another volume. Setup then names the line for the `.env` of OpenTranscribe
(`ENGINE_SHARE_LIBRARY_VOLUME=<instance>_media`). Only one OpenAudio can share an engine.

### What changes

- **Start OpenTranscribe first.** While it is stopped, `./openaudio.sh start` stops with the reason. When its engine goes
  away later, the engine's jobs wait up to 15 minutes, as with an engine of your own.
- **OpenTranscribe manages the models**, in its model library (Settings, Transcription). `./openaudio.sh engine-models` is
  refused, and the Models page and every message about a missing model send you there. It also decides which speech model runs.
- **Four jobs at a time, after what a person waits for in OpenTranscribe.** More jobs wait in OpenAudio's queue; a busy
  engine is asked again for up to 6 hours. Nothing fails because the engine is shared.
- **Without a card** (`GPU_DEVICE_ID=none`) everything the engine does works. Only the GPU worker's part is missing: "Listen"
  questions, captions, speech quality and search by description.
- **Audio questions (Voxtral)** need a card that the shared engine does not use, because that engine does not know of
  Voxtral's memory. On the same card they are off (`LISTEN_LAYOUT=off_shared_engine`).
- **There is no second engine.** `ENGINE_SOUND_GPU_DEVICE_ID` is emptied; the shared engine removes noise and extracts too.
- **The other apps that share the engine can reach OpenAudio's API** over that network, as anybody on your own network can.
  OpenAudio has no user accounts, so share only with apps you trust.

### Back to an engine of your own

```bash
./setup-openaudio.sh --engine own
./openaudio.sh engine-models      # when its models were never installed here
./openaudio.sh start
```

Setup asks for a card when none was chosen. Recordings, labels and results are in OpenAudio's own volumes and stay, both
ways. Then start OpenTranscribe without `openaudio` in its list, or without the flag. Do that before `./openaudio.sh purge` too:
Docker does not delete a volume that the shared engine still has, so `purge` stops first and names the container.

### When OpenTranscribe has a new secret

OpenAudio says that the engine does not accept its secret. Run `./setup-openaudio.sh`, which copies the new one, then
`./openaudio.sh restart`.

## Memory

| What | Memory of the card |
| --- | --- |
| Speech and analysis, with Whisper at full speed | about 8 to 9 GB; it runs on a card of 12 GB |
| Audio questions (Voxtral), which run in the GPU worker | about 11 GB more on the same card, always kept free, or a card of its own |
| Noise removal | small beside the others |
| Extraction by description | all that is free, within the need of the model you choose; more gives more speed |

An engine takes at most `OT_ENGINE__GPU__VRAM_BUDGET_MB` of its card when `.env` has that line:
[A limit for the engine](../docs-site/docs/installation/gpu-cards.md#a-limit-for-the-engine).

`./openaudio.sh engine-models --list` shows the models of extraction by size. When one does not fit the card, the
engine says `does_not_fit`: choose a smaller one in `ENGINE_MODEL_SETS`. How Voxtral fits in:
[Which card does what](../docs-site/docs/installation/gpu-cards.md).

## Licences

Model weights are third-party, and `./openaudio.sh engine-models --list` shows the licence of each set. Some have terms
of their own: SAM Audio has the SAM License, and some sets are for non-commercial use only. Such a set is downloaded
after you accept its licence, at the prompt or in `ENGINE_ACCEPT_LICENCES`. The engine keeps the record of who accepted
it beside the models. See also the cards in `models/cards/`.

## Where the files are

| In the engine | From | Access |
| --- | --- | --- |
| `/scratch/openaudio` | the volume `<instance>_media`, your recordings | read-only |
| `/models/engine` | `ENGINE_MODELS_DIR` on the host, shared by both engines | read-only |
| `/var/lib/ot-engine/spool` | the volume `<instance>_engine_spool`, or `<instance>_engine_sound_spool` of the second: working files, compiled GPU code and what the engine measured on its card | its own |
| `/run/secrets/...` | `secrets/ot_engine_client_openaudio`, or `secrets/ot_engine_client_openaudio_sound` of the second | read-only |

Results come back over the network of the compose project, and OpenAudio writes them. Each engine has only its own
secret. To replace one, delete its file and run `./openaudio.sh restart`.

The engine of OpenTranscribe sees the same volume at `/scratch/clients/openaudio`, read-only, and has the secret from
`secrets/ot_engine_client_openaudio` in OpenTranscribe's folder. Everything else of it is in OpenTranscribe.

## Update

The engine's image is `ENGINE_IMAGE` in `.env`, pinned by its digest, and both engines run the same one. A release of
OpenAudio names the digest it was tested with: setup of the new release writes it, and `./openaudio.sh update` fetches it.
See [Update](../README.md#update). To run another build: `ENGINE_IMAGE=<name>@sha256:<digest> ./setup-openaudio.sh`,
then `./openaudio.sh engine-models` and `./openaudio.sh restart`. An engine whose contract is too old is refused with the
two versions. An engine shared with OpenTranscribe is updated there: update OpenTranscribe first, then OpenAudio.

## Switch parts off

| To switch off | Do |
| --- | --- |
| The engine of OpenTranscribe | `./setup-openaudio.sh --engine own`, then `./openaudio.sh start` |
| The second engine | `ENGINE_SOUND_GPU_DEVICE_ID=none ./setup-openaudio.sh`, then restart |
| Noise removal or extraction | Do not install its models: leave it out in `./openaudio.sh engine-models --choose` |
| A step of the analysis | `engine_steps_off` in the settings of the API (`PUT /api/v1/settings`) |
| Audio questions | `LISTEN_LAYOUT=off ./setup-openaudio.sh` |
| The engine | `GPU_DEVICE_ID=none ./setup-openaudio.sh`; its steps are then skipped |

## Reasons, and what to do

A job, the Models page and the API give these reasons in words. The code is in the API and in the engine's log. With the
engine of OpenTranscribe, models and licences are its model library's, and its log and restart are `./opentr.sh`'s, not
`./openaudio.sh`'s.

| Code | Meaning | What to do |
| --- | --- | --- |
| `not_deployed` | This install runs without an engine | Name a card: `GPU_DEVICE_ID=<number> ./setup-openaudio.sh` |
| `unreachable` | The engine did not answer for 15 minutes | `./openaudio.sh health`, then `./openaudio.sh logs ot-engine` or `ot-engine-sound` |
| `not_installed` | Its model is not in the store | `./openaudio.sh engine-models --choose`, then restart |
| `after_restart` | Its model was installed while the engine ran | `./openaudio.sh restart` |
| `licence` | The licence of its model is not accepted | `./openaudio.sh engine-models` |
| `load_failed` | Its model is there and could not be loaded | `./openaudio.sh engine-models` repairs damaged files; the engine's log has the cause |
| `does_not_fit` | Its model is larger than the card | Choose a smaller model, or a larger card |
| `no_room` | The card's memory was taken | Run it again later; see what else is on the card with `nvidia-smi` |
| `paused` | An administrator paused it on the engine | Resume it there, or restart the engine |
| `live_open` | Live sessions had the card | Run it again later |
| `not_in_stack` | The engine has no model for it | Nothing: this engine is not made for it. With two engines, look at the other one |
| `not_offered` | The engine cannot do it, for example in this build or on this card | Update the engine, or use another card |
| `transcript_without_language` | The same job made the transcript with Parakeet, which tells no languages | Run Language alone; it needs a Whisper model on the engine |
| `no_job` | The engine has its model, but no job can use it yet | Update the engine when a newer one can; with two engines, the other one is asked |
| `deadline` | It did not finish in time | Run it again; for a long recording choose a part |
| `switched_off` | It is in `engine_steps_off` | Remove it from that setting |
| `no_turns` | There was no speech to judge | Nothing; run speech or speaker detection first if there is speech |
| `needs_original` | It needs the original file | Import the original file again |
| `hits_truncated` | More was found than a result holds | Raise the threshold, or analyse a part |
| `result_too_large` | The recording is too long to keep every score | Nothing: the result is there, only its details are missing |
| `malformed_result` | OpenAudio could not read the engine's answer | Update both to one release |
| `no_report` | The engine did not say how it ended | Run it again, and look at the engine's log |

A call or a job that fails has a reason too, and the engine says with it what to do: wait, try again, or stop. What waits
("the engine is busy", "the engine's disk for working files is full") comes back for up to 6 hours and spends no try; an
engine that is starting, stopping or cannot be reached is waited for up to 15 minutes. What is tried again (a fault of
the card, a storage that did not answer, a deadline) is tried at most `JOB_MAX_DELIVERIES` times in all. What stops
fails at once and says why. A reason or an action that OpenAudio does not know is never waited for: it stops, or it is
tried again and counted. A job that runs can wait inside the engine too: for a live session, for other work on its
card, or for the jobs before it. The page says which; after two hours (the engine's `admission.job_wait_s`) it fails and
says that there was no room. A code in brackets behind a sentence comes from an engine that is
newer than OpenAudio: update OpenAudio. With two engines the text starts with "sound engine" when it is the second.
