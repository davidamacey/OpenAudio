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
| `./openaudio.sh samples` | Download test samples into `samples/`. |
| `./openaudio.sh shell [service]` | A shell in a container. `db` opens psql, `redis` opens redis-cli. |
| `./openaudio.sh build [service]` | Build images from a checkout. |
| `./openaudio.sh clean` | Remove this instance's stopped containers and dangling images. |
| `./openaudio.sh purge` | Remove this instance's containers and data volumes. It asks first. |
| `./openaudio.sh help` | List the commands. |

## Services

`postgres`, `redis`, `backend`, `celery-cpu-worker`, `celery-gpu-worker`, `celery-query-worker`, `celery-beat`,
`flower` and `frontend`.

```bash
./openaudio.sh logs celery-gpu-worker
```

## Health

`./openaudio.sh health` shows each service. The API also answers on `/health` and `/health/ready`. The
**Models** page shows server health, workers, GPU memory and free disk.

With the audio engine set up (`ENGINE_URL`), `/health/ready` and the Models page also have a check `engine`. It
says `degraded: engine not reachable` and the reason when the engine does not answer or refuses the secret; the
server stays ready and the jobs wait. Without a worker for the queue `engine`, the server is not ready. The API
and the `cpu` worker both need the engine's secret: each decides which steps go to the engine.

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
