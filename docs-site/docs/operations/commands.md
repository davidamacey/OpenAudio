---
sidebar_position: 1
---

# Commands

Run these in the installation folder.

| Command | What it does |
| --- | --- |
| `./openaudio.sh start` | Start the stack and wait until it is healthy. `--build` builds first. |
| `./openaudio.sh stop` | Stop the stack. Data is kept. |
| `./openaudio.sh restart [service]` | Restart and wait until healthy. |
| `./openaudio.sh status` | List the containers. |
| `./openaudio.sh logs [service]` | Follow the logs. |
| `./openaudio.sh health` | Health of every service. Exit code 1 if one is not healthy. |
| `./openaudio.sh update` | Pull the images of `IMAGE_TAG`, or rebuild a checkout, and restart. |
| `./openaudio.sh db backup` | Write `backups/openaudio_<time>.dump`. |
| `./openaudio.sh db restore FILE` | Restore a dump. It asks first. |
| `./openaudio.sh db reset` | Delete the database and create an empty one. It asks first. |
| `./openaudio.sh models [options]` | Fill the model store. See [Download the models](../installation/download-models.md). |
| `./openaudio.sh engine-models [options]` | Fill the audio engine's model store. See [The audio engine's models](../installation/download-models.md#the-audio-engines-models). |
| `./openaudio.sh samples` | Download test samples into `samples/`. |
| `./openaudio.sh shell [service]` | A shell in a container. `db` opens psql, `redis` opens redis-cli. |
| `./openaudio.sh build [service]` | Build images from a checkout. |
| `./openaudio.sh clean` | Remove this instance's stopped containers and dangling images. |
| `./openaudio.sh purge` | Remove this instance's containers and data volumes. It asks first. |
| `./openaudio.sh help` | List the commands. |

## Services

`postgres`, `redis`, `backend`, `celery-cpu-worker`, `celery-engine-worker`, `ot-engine`, `ot-engine-sound` (a second engine), `celery-gpu-worker`,
`celery-query-worker`, `celery-beat`, `flower` and `frontend`.

```bash
./openaudio.sh logs celery-gpu-worker
```

## Health

`./openaudio.sh health` shows each service. The API also answers on `/health` and `/health/ready`. The
**Models** page shows server health, workers, GPU memory and free disk.

`/health/ready` and the Models page also have a check `engine`, for the audio engine (`ot-engine`):

- `not deployed`: this install runs without the engine. Without a GPU its steps are skipped at once.
- `degraded: engine not reachable`, with the reason: it does not answer or refuses the secret. Its jobs wait up
  to 15 minutes.
- `degraded: models not installed`, with their names: run the command it shows. An optional model is named when a
  step in use needs it: one of the saved steps, or one asked for lately.
- `the engine's model folder is read-only`: somebody asked the engine itself to install or convert a model.
  It cannot: only `./openaudio.sh engine-models` writes there. The models it has run as before.
- `engine not ready`, with a model or step and the engine's reason, such as paused or being verified.

An install with [a second engine](../installation/gpu-cards.md#a-second-engine) has the check `sound engine` too. When
that engine is down, noise removal and extraction wait for it and everything else works. The Models page shows each
engine with its card and what it does.

The answer's `status` is the worst of its checks. `fail` (HTTP 503) means that the server cannot do its own work:
uploads, playback, labels and exports. `degraded` (HTTP 200) means that it can, and that some analysis is skipped,
waits or fails. Without a worker for the queue `engine`, the server is not ready.

The engine publishes no port. The API, the `cpu` and the `engine` worker show it a secret, the file
`secrets/ot_engine_client_openaudio`, which setup or the first start makes. Its owner must be user 1000. To
replace it, delete the file and run `./openaudio.sh restart`. A second engine has a secret of its own,
`secrets/ot_engine_client_openaudio_sound`.

With [the engine of OpenTranscribe](../installation/gpu-cards.md#the-engine-of-opentranscribe) there is no service `ot-engine`
here, `engine-models` is refused, and the secret is setup's copy of OpenTranscribe's:
`secrets/ot_engine_client_openaudio_shared`. The check `engine` then sends you to OpenTranscribe's model library.

> Screenshot pending: the Models page.

## Flower

Flower shows the task queues at `http://localhost:5475`. It listens on 127.0.0.1 only and has no login.

## Backfill older recordings

Recordings analyzed before a step existed get its results with:

```bash
docker compose exec backend python -m app.cli.backfill --steps fingerprint,quality,embed --dry-run
docker compose exec backend python -m app.cli.backfill --steps fingerprint,quality,embed
```

`--originals-only` skips derived recordings.
