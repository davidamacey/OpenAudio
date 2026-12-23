---
sidebar_position: 10
---

# Clips and duplicates

OpenAudio uses Olaf audio fingerprints to find the same audio again. It runs on the CPU and needs no model.

## Find a clip

In the workbench, pick a range of up to 60 seconds, open the **Find** tab and press **Find this selection**. The
results are the other recordings that contain the same audio, with the times.

## Duplicates and shared audio

The **Find** tab also lists recordings that share audio with this one: duplicates, excerpts and overlaps. Press
**Check for duplicates** to run the check again.

Fingerprints are made for every uploaded or imported recording. Derived recordings, such as cleaned copies, are
not added automatically.

> Screenshot pending: the Find tab with matches.

## Older recordings

Recordings added before fingerprinting existed are filled with a backfill:

```bash
docker compose exec backend python -m app.cli.backfill --steps fingerprint --dry-run
docker compose exec backend python -m app.cli.backfill --steps fingerprint
```

## Rebuild the index

The index is kept on the media volume. To remake it:

```bash
docker compose exec celery-cpu-worker python -m app.cli.fingerprints rebuild
```
