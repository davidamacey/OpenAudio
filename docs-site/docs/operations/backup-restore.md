---
sidebar_position: 3
---

# Backup and restore

Back up the database, the audio files and `.env`. The `.env` file holds the database password.

## Backup

Run in the installation folder:

```bash
./openaudio.sh db backup
docker compose run --rm --no-deps -T --entrypoint tar backend -C /data --exclude=./scratch -czf - . > backups/media.tar.gz
cp .env backups/openaudio.env
```

Keep the `backups` folder somewhere safe. It holds your password and your audio.

## Restore

Install OpenAudio, then copy the `backups` folder back. On a new machine, first run
`cp backups/openaudio.env .env` before the first start. Then run these, with the name of your dump file:

```bash
./openaudio.sh start
./openaudio.sh db restore backups/openaudio_YYYYMMDD_HHMMSS.dump
docker compose run --rm --no-deps -T --entrypoint tar backend -C /data -xzf - < backups/media.tar.gz
./openaudio.sh restart
```

Models are not part of the backup. `./openaudio.sh models` downloads them again.
