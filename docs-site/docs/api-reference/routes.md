---
sidebar_position: 2
---

# Route table

This page is generated from `backend/openapi.json` by `scripts/docs_reference.py`. Do not edit it by hand.

Every route of API version 0.2.0. Request and response fields are in the interactive
reference of a running instance at `http://localhost:5474/docs`. See the [overview](./overview.md) for
authentication, paging, errors and jobs.

## Recordings

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/recordings` | List Recordings |
| POST | `/api/v1/recordings` | Upload Recording |
| POST | `/api/v1/recordings/bulk-delete` | Queue a delete of the recordings with their versions and files, one family at a time; poll the answer's `delete_id`. |
| GET | `/api/v1/recordings/bulk-delete/{delete_id}` | Get Bulk Delete |
| POST | `/api/v1/recordings/import-url` | Import Url |
| GET | `/api/v1/recordings/{recording_id}` | Get Recording |
| PATCH | `/api/v1/recordings/{recording_id}` | Update Recording |
| DELETE | `/api/v1/recordings/{recording_id}` | Delete Recording |
| GET | `/api/v1/recordings/{recording_id}/audio` | Get Audio |
| GET | `/api/v1/recordings/{recording_id}/event-scores` | Whether the sound events can be found again at another threshold, and from which one on. |
| GET | `/api/v1/recordings/{recording_id}/event-scores/events` | The sound events at this threshold, from the stored scores: no model runs, nothing changes. |
| POST | `/api/v1/recordings/{recording_id}/event-scores/keep` | Make the events at this threshold the recording's own; the ones a person edited stay. |
| GET | `/api/v1/recordings/{recording_id}/peaks` | Get Peaks |
| POST | `/api/v1/recordings/{recording_id}/verify` | Queue a hash of the untouched original, compared with the sha256 stored at ingest. |
| GET | `/api/v1/recordings/{recording_id}/verify/{check_id}` | Get Verify |
| GET | `/api/v1/recordings/{recording_id}/versions` | Get Versions |

## Work on a recording (returns a job)

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/v1/batch` | Batch |
| POST | `/api/v1/recordings/{recording_id}/analyze` | Analyze |
| POST | `/api/v1/recordings/{recording_id}/clean` | Clean |
| POST | `/api/v1/recordings/{recording_id}/redact` | Redact |
| POST | `/api/v1/recordings/{recording_id}/separate` | Separate |
| POST | `/api/v1/recordings/{recording_id}/split` | Split |
| POST | `/api/v1/recordings/{recording_id}/trim` | Trim |
| GET | `/api/v1/sound-tools` | Whether noise removal and separation can be done now, and why not. |

## Labels and transcripts

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/v1/annotations/bulk` | Bulk Annotations |
| POST | `/api/v1/annotations/merge` | Merge Annotations |
| GET | `/api/v1/annotations/search` | Search Annotations |
| PATCH | `/api/v1/annotations/{annotation_id}` | Update Annotation |
| DELETE | `/api/v1/annotations/{annotation_id}` | Delete Annotation |
| POST | `/api/v1/annotations/{annotation_id}/split` | Split Annotation |
| GET | `/api/v1/label-classes` | List Label Classes |
| POST | `/api/v1/label-classes` | Create Label Class |
| PATCH | `/api/v1/label-classes/{class_id}` | Update Label Class |
| DELETE | `/api/v1/label-classes/{class_id}` | Delete Label Class |
| GET | `/api/v1/recordings/{recording_id}/annotations` | List Annotations |
| POST | `/api/v1/recordings/{recording_id}/annotations` | Create Annotation |
| POST | `/api/v1/recordings/{recording_id}/labels/import` | Import Labels |
| GET | `/api/v1/recordings/{recording_id}/transcript` | Get Transcript |
| GET | `/api/v1/review` | Review Queue |

## Speakers and identities

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/identities` | List Identities |
| POST | `/api/v1/identities` | Create Identity |
| POST | `/api/v1/identities/bulk-delete` | Delete Identities |
| GET | `/api/v1/identities/{identity_id}` | Get Identity |
| PATCH | `/api/v1/identities/{identity_id}` | Update Identity |
| DELETE | `/api/v1/identities/{identity_id}` | Delete Identity |
| GET | `/api/v1/identities/{identity_id}/appearances` | Identity Appearances |
| POST | `/api/v1/identities/{identity_id}/merge` | Merge Identities |
| GET | `/api/v1/recordings/{recording_id}/speakers` | List Speakers |
| POST | `/api/v1/speakers/merge` | Merge Speakers |
| PATCH | `/api/v1/speakers/{speaker_id}` | Update Speaker |
| DELETE | `/api/v1/speakers/{speaker_id}` | Remove a speaker who has no turn, word or other mark: one the newest analysis did not find, who was kept for the name or the link. |
| GET | `/api/v1/speakers/{speaker_id}/matches` | Speaker Matches |
| GET | `/api/v1/voiceprints` | Outdated Voiceprints |
| POST | `/api/v1/voiceprints/analyze` | Find the speakers of those recordings again, in one batch at a time. The text of transcripts and hand edits stay. Names and links go to the speaker who talks at the same times; one without such a speaker stays in the recording's list, and that recording's job names them. |

## Collections

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/collections` | List Collections |
| POST | `/api/v1/collections` | Create Collection |
| GET | `/api/v1/collections/{collection_id}` | Get Collection |
| PATCH | `/api/v1/collections/{collection_id}` | Update Collection |
| DELETE | `/api/v1/collections/{collection_id}` | Delete Collection |
| POST | `/api/v1/collections/{collection_id}/align` | Align |
| POST | `/api/v1/collections/{collection_id}/cluster` | Cluster |
| POST | `/api/v1/collections/{collection_id}/recordings` | Add Recordings |
| DELETE | `/api/v1/collections/{collection_id}/recordings` | Remove Recordings |

## Search, clips, quality, voice and questions

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/ask/engines` | Ask Engines |
| POST | `/api/v1/find-clip` | Find where an uploaded clip occurs in the library. |
| POST | `/api/v1/recordings/{recording_id}/ask` | Ask Question |
| GET | `/api/v1/recordings/{recording_id}/excerpt` | A stretch of at most 120 s as 16-bit WAV at the recording's own rate (spectrogram view). |
| POST | `/api/v1/recordings/{recording_id}/find-clip` | Find where else a stretch (at most 60 s) of this recording occurs. |
| GET | `/api/v1/recordings/{recording_id}/matches` | Other recordings that share audio with this one (duplicates, excerpts, overlaps), duplicates first. |
| GET | `/api/v1/recordings/{recording_id}/measure` | Pitch, formants, HNR, jitter and shimmer of at most 30 s (Praat via Parselmouth). |
| GET | `/api/v1/recordings/{recording_id}/quality` | Recording Quality |
| GET | `/api/v1/recordings/{recording_id}/questions` | List Questions |
| GET | `/api/v1/search` | Recordings and time ranges that sound like a description ("a dog barks near traffic"). |
| POST | `/api/v1/search/similar` | Audio that sounds like a range of a recording (its stored windows, no model call). |

## Jobs and exports

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/v1/exports` | Create Export |
| GET | `/api/v1/jobs` | List Jobs |
| GET | `/api/v1/jobs/{job_id}` | Get Job |
| POST | `/api/v1/jobs/{job_id}/cancel` | Cancel Job |
| POST | `/api/v1/jobs/{job_id}/retry` | Retry Job |
| GET | `/api/v1/outputs/{output_id}/download` | Download Output |

## System, models and settings

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/v1/limits` | Limits |
| GET | `/api/v1/models` | List Models |
| GET | `/api/v1/settings` | Get Settings |
| PUT | `/api/v1/settings` | Put Settings |
| GET | `/api/v1/system` | System Info |
| GET | `/health` | Health |
| GET | `/health/ready` | Ready |

## Tool API (/v1)

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/v1/jobs` | Submit Job |
| GET | `/v1/jobs/{job_id}` | Job Status |
| GET | `/v1/operations` | What this server can do for a chat tool: each operation, its parameters and whether its models are in the store. |
| GET | `/v1/outputs/{output_id}` | Output |
| GET | `/v1/search` | Recordings and time ranges that sound like a description, with a link to each. |
| GET | `/v1/status` | Load state of every model (open_speakers' /v1/status shape, kind audio-processing). |
