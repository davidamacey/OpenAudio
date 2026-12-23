---
sidebar_position: 2
---

# Update

Make a [backup](./backup-restore.md) first. The database is migrated when the new version starts. `IMAGE_TAG` in
`.env` names the release of the images. Setup sets it to the release of the compose files, so the two always
match.

## Installed with the one-line installer

Run the installer of the newer release. The [releases page](https://github.com/davidamacey/OpenAudio/releases)
lists them; put its number in place of `0.2.0`. The installer refreshes the compose files and scripts, keeps
`.env` and moves `IMAGE_TAG` to that release. Then update.

```bash
curl -fsSL https://raw.githubusercontent.com/davidamacey/OpenAudio/v0.2.0/setup-openaudio.sh | bash -s -- --no-models
cd ~/openaudio
./openaudio.sh update
./openaudio.sh models
```

## A clone

Check out the release, and let setup move `IMAGE_TAG` to it.

```bash
git fetch --tags
git checkout v0.2.0
./setup-openaudio.sh --env-only
./openaudio.sh update
./openaudio.sh models
```

`update` pulls the images of `IMAGE_TAG`, or rebuilds them for a `--build` or development installation. Without
a newer installer first, it only fetches the same release again.

The [change log](https://github.com/davidamacey/OpenAudio/blob/main/CHANGELOG.md) lists what changed.
