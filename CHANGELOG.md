# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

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
