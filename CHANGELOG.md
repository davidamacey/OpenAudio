# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- `setup-openaudio.sh --dev`, `--build` and `--no-models`; `OPENAUDIO_DIR` for the one-line installer.
- A second instance beside the first, named by `COMPOSE_PROJECT_NAME`.
- README sections for installing, updating, backup and restore, uninstalling and running without a GPU.

### Changed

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

<!-- coordinator: add the fixes of the other lanes (jobs, bounds, backend, frontend, cursors) here. -->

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
