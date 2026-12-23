# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- A documentation site (`docs-site/`, published to GitHub Pages).
- `setup-openaudio.sh --dev`, `--build` and `--no-models`; `OPENAUDIO_DIR` for the one-line installer.
- A second instance beside the first, named by `COMPOSE_PROJECT_NAME`.
- README sections for installing, updating, backup and restore, uninstalling and running without a GPU.

### Changed

- The model download is 36 GB instead of 56 GB: models the code never loads are no longer in the manifest
  (the SAM Audio judge, which also needed a Hugging Face access request, its ImageBind, PE-A-Frame and
  LAION CLAP rankers with their text models, AST, WeSpeaker, CLAP2-small and Gemma). A store filled
  earlier keeps them; `scripts/download-models.sh --list-extra` names them.
- Each model's card says what OpenAudio uses it for and whether it runs on the CPU or the GPU.
- A new `.env` uses the published images, also in a clone. An existing `.env` keeps its mode.
- Setup pulls only images that are missing, so a local image is not replaced.
- `openaudio.sh update` rebuilds a build from a checkout instead of pulling the published images over it.
- The one-line installer also fetches `setup-openaudio.sh`.

### Fixed

- `openaudio.sh health` no longer fails on a machine without a GPU.
- The one-line installer no longer mistakes the folder it is run from for a clone.
- A model that fails to download (a gated one without `HF_TOKEN`) no longer stops setup.
- A build from a checkout is no longer replaced by a registry image on the first start.
- `setup-openaudio.sh --help` works when the script is piped to `bash`.

- Cancelling a job stops its whole tree, and a cancelled or failed ingest fails its recording instead of
  leaving it ingesting.
- Jobs lock parent before child everywhere, so a batch and its steps can no longer deadlock.
- A large batch is sent from a worker in bounded waves (`BATCH_WAVE_SIZE`) instead of all at once in the
  request.
- The stale-job reaper walks its index and no longer fails work that is only waiting.
- Two identical uploads at once make one recording; a tool upload of a file still ingesting answers
  `409 not_ready`.
- Uploads over `MAX_UPLOAD_MB` are refused while streaming, not after they are stored.
- Database connections, statements and locks have timeouts (`DB_*_TIMEOUT_S`); workers and migrations
  have their own limits.
- A URL import connects to the address it checked, so a changed DNS answer cannot reach a private address.
- Verifying an original runs as a job: `POST /api/v1/recordings/{id}/verify` answers `202`, poll
  `GET /api/v1/recordings/{id}/verify/{check_id}`.
- Fingerprint index updates take a lock without holding a database transaction open.
- Identity centroids are refreshed when their speakers change.
- Deleting many recordings or identities at once uses one request per 500, not one per item.
- List cursors carry public ids only; a page whose cursor row was deleted reloads from the start
  (`bad_cursor`).
- The interface reads its limits from the API and types every call from the API contract.
- Deleting recordings first ends their open jobs, so a batch never waits on a deleted step.
- Deleting many recordings runs as a job, one recording family at a time:
  `POST /api/v1/recordings/bulk-delete` answers `202`, poll `GET /api/v1/recordings/bulk-delete/{delete_id}`.
- A batch moves on from counts of its steps instead of reading every step, and the next wave comes from an
  index (migration `0003_job_children_order`).
- Two uploads or URL imports of the same failed file at once start one ingest; a URL import of a file still
  being ingested answers not ready, as uploads do.
- Pages of labels and transcript words neither skip nor repeat rows when a label on the page boundary is
  moved.
- A queued step is failed as lost only when a worker serves its queue and has taken nothing from it for 12
  hours. Steps for a queue no worker serves (the GPU queue on a machine without a GPU) wait.
- Retrying a failed ingest is refused once the recording was ingested again, so it never runs twice.
- A bulk delete reports how many recordings it deleted, skipped as busy or could not delete, and keeps going
  past one that fails; it is never dropped from the queue.

## [0.2.0]

### Added

- Manual labelling: create, edit, split, merge, reassign and bulk edit; label classes; review queue; import and
  export (RTTM, Audacity, CSV, JSON, SRT, VTT, TextGrid).
- Transcription with word timestamps (local, or OpenTranscribe).
- Cleaned, extracted, trimmed, split and redacted audio as new recordings; voice clip set export; batch jobs;
  microphone recording.
- Spectrogram and voice measurements, speech quality scores, language per turn and a synthetic-voice warning.
- Search by description, clip finding and duplicate detection (Olaf), and questions about a recording.
- `/v1` tool API with a status feed, an Open WebUI tool and network overlay.

### Changed

- Rebuilt interface, backend, database (PostgreSQL 18 with VectorChord) and containers; Python 3.13.
- Denoising uses DPDFNet and sound events use CED; files are stored on a volume.

### Removed

- User accounts, MinIO, YAMNet, BEATs, DeepFilterNet and the plugin routes. Old data is not migrated.
