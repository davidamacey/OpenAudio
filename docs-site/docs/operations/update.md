---
sidebar_position: 2
---

# Update

Make a [backup](./backup-restore.md) first. The database is migrated when the new version starts. `IMAGE_TAG` in
`.env` pins a release.

## Installed with the one-line installer

Run the installer again. It refreshes the compose files and scripts and keeps `.env`. Then update.

```bash
curl -fsSL https://raw.githubusercontent.com/davidamacey/OpenAudio/main/setup-openaudio.sh | bash -s -- --no-models
cd ~/openaudio
./openaudio.sh update
./openaudio.sh models
```

## A clone

```bash
git pull
./openaudio.sh update
./openaudio.sh models
```

`update` pulls the published images, or rebuilds them for a `--build` or development installation.

The [change log](https://github.com/davidamacey/OpenAudio/blob/main/CHANGELOG.md) lists what changed.
