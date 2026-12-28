---
sidebar_position: 6
---

# Troubleshooting

Start with these two:

```bash
./openaudio.sh health
./openaudio.sh logs
```

## There is no GPU worker

`start` warns and leaves the GPU worker out when Docker cannot see an NVIDIA GPU. It needs all of:

- `nvidia-smi` runs on the host;
- the NVIDIA Container Toolkit is installed, so `docker info` mentions `nvidia`.

Fix that and run `./openaudio.sh start` again. See [Without a GPU](../installation/without-a-gpu.md).

## Jobs stay queued

- The GPU worker runs one job at a time. Check the **Jobs** page for a long job ahead.
- No GPU worker: see above. A queued job is failed after 12 hours.
- The **Models** page says when no worker answers.

## A step says "Waiting for the audio engine" or was skipped

- Waiting: the text gives the reason. A busy engine is asked for up to 6 hours, one that does not answer for up to 15
  minutes. Then the step fails and the others still run.
- Skipped: its model is not installed, it is paused or switched off, or this install has no engine. No other model
  does the step instead.

`./openaudio.sh health` names the missing models and the command to run. See
[Commands](commands.md).

## A model is missing

A job fails or a request answers `not_ready`, and the **Models** page shows the model as not in the store.

```bash
./openaudio.sh models --verify
./openaudio.sh models
```

For a gated model, accept its licence on Hugging Face and set `HF_TOKEN` in `.env` first. See
[Download the models](../installation/download-models.md).

## The download cannot write

The containers run as user 1000. Give that user write access to `MODEL_STORE_DIR`.

## A port is in use

Change the port in `.env`, for example `FRONTEND_PORT` or `BACKEND_PORT`, then run `./openaudio.sh start`. If you
change the web port, change `PUBLIC_BASE_URL` and `CORS_ALLOW_ORIGINS` to match.

## The disk is full

The images take about 11 GB and the full model set about 31 GB, plus your audio.

- Delete recordings you no longer need. This also deletes their derived versions.
- `./openaudio.sh clean` removes stopped containers and dangling images.
- Move the models to a larger disk with `MODEL_STORE_DIR`.

## Out of GPU memory

The worker unloads idle models and tries once more. If it still fails, close other programs that use the card, or
pick another card with `GPU_DEVICE_ID`.

"Listen" questions and captions need about 11 GB. On a card shared with the audio engine that room is reserved:
see [Which card does what](../installation/gpu-cards.md).

## The app does not start after editing .env

A placeholder or empty `POSTGRES_PASSWORD` or `REDIS_PASSWORD` is refused. So is
`*` in `CORS_ALLOW_ORIGINS`. The log of `backend` names the setting.

`no card chosen` means that `GPU_DEVICE_ID` is empty: set it to a card of `nvidia-smi -L`, or to `none`.
`this .env is from before the audio engine` means that setup has to run once, to ask for the card.

## The card cannot be used now

`start` and `restart` stop, and what runs goes on, when `nvidia-smi` fails, Docker does not have the NVIDIA runtime,
or another program works on the card. Fix that, or choose another card with `GPU_DEVICE_ID=<number> ./setup-openaudio.sh`.

## The audio engine is not reachable

The Models page gives the reason. The rest of the app works meanwhile, and the engine's jobs wait up to 15 minutes.

- It does not run: `./openaudio.sh logs ot-engine`. It needs an NVIDIA card with free memory.
- It does not accept the secret: `./openaudio.sh restart`, so that both sides read the same file.
- "sound engine" in the text: it is the second one, `./openaudio.sh logs ot-engine-sound`. Only noise removal and
  extraction wait for it.
- It is [OpenTranscribe's](../installation/gpu-cards.md#the-engine-of-opentranscribe): start OpenTranscribe with
  `--with-engine-share openaudio`; its log is `./opentr.sh logs ot-engine` there. When it does not accept the secret, run
  `./setup-openaudio.sh`, which copies it again, then `./openaudio.sh restart`.
- `start` says that the secret belongs to another user: `sudo chown 1000 secrets/ot_engine_client_openaudio`.

## The database password no longer matches

Passwords are stored in the database volume when it is first created. Restore your old `.env`. Do not run
`--new-passwords` on an existing volume.

## Ask for help

Open an issue on [GitHub](https://github.com/davidamacey/OpenAudio/issues). Remove tokens and passwords from any
log you post.
