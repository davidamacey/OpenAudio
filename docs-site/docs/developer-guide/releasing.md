---
sidebar_position: 4
---

# Releasing

`scripts/test/round.sh` runs a release round: every test tier, the image scan and a fresh install, on one commit.
It never tags or pushes.

```bash
MODEL_STORE_DIR=/path/to/models ENGINE_MODELS_DIR=/path/to/engine/models GPU_DEVICE_ID=N \
    scripts/test/round.sh --expect-head "$(git rev-parse HEAD)"
```

| Option | Meaning |
| --- | --- |
| `--preflight` | Check tools, disk and the tree only. |
| `--only t1,t2` | Run only these tiers. |
| `--expect-head SHA` | Fail unless `HEAD` is that commit and the tree is clean. |
| `--out DIR` | Where to write `status.tsv`, the logs and `verdict.txt`. |

It needs Docker, Trivy, both model stores, a free GPU and ports 6473 to 6477. The stack tiers replace the
containers of the instance `COMPOSE_PROJECT_NAME` names. Beside another installation, give the round a name and
ports of its own; it refuses to run while a stack of that name runs from another folder.

The images carry the version and the commit as their tag, and the round runs them by it. No other tag is moved.

The tiers run in this order: hooks, unit, shell, frontend, images, database, stack, end to end, browser, GPU and
fresh install. A red tier is not run again until it passes; fix the cause.

The audio engine's image comes from OpenTranscribe. Before the round, set `ENGINE_IMAGE` in `.env.example` to the
published image by digest, on the line marked `RELEASE`; setup copies it to `.env`. That is the only place. While
the line is empty, a one-line install on a machine with a card stops and says that no image is published.

`scripts/build-push.sh` builds the four images, scans each with Trivy and pushes them. With `--no-push` it only
builds and scans, and `latest` stays where it is. Nothing is pushed unless every image passes.
