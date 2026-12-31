# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- `docker-compose.media-dir.yml` with `MEDIA_DATA_DIR` keeps the library in a folder of your choice. Without it: the Docker
  volume, as before.
- `DB_DATA_DIR` keeps the PostgreSQL data in a folder of your choice, for example on a fast disk. Empty: the
  Docker volume, as before.
- OpenAudio can use the audio engine of an OpenTranscribe on the same machine instead of starting one:
  `./setup-openaudio.sh --engine shared --opentranscribe <folder>`, and `--engine own` goes back without losing a
  recording or a result. Setup copies the secret OpenTranscribe made for this app, checks its network and adds
  `docker-compose.engine-shared.yml`; it changes nothing when one is missing. No card, engine image or engine models are
  needed for it, and with `GPU_DEVICE_ID=none` the engine's steps run. The Models page and every message about a missing
  model name OpenTranscribe's model library, and `engine-models` is refused. Voxtral needs a card the shared engine does
  not use (`LISTEN_LAYOUT=off_shared_engine`). `purge` does not begin while the shared engine has the recordings.
- `OT_ENGINE__GPU__VRAM_BUDGET_MB` in `.env`: the most memory the audio engine takes of its card, for a card that other
  programs use too. Setup counts what lies outside the limit when it looks for room for Voxtral.
- The app speaks version 1.25 of the audio engine's contract (it was 1.13). The engine says with every error whether
  to wait, to try again or to stop, and the app does that: a full disk of the engine is waited for, a fault of its
  card is a counted try, and a fault of its program ends the job at once. Every reason has a sentence; the engine's
  own text chooses none any more, so "too long" no longer names the limit. An engine that has a model no job can use
  yet says so (`no_job`). A job says what it waits for inside the engine (`waiting`, now also while it runs), and an
  engine that has no time for the loudness of a recording is asked again for two minutes. The engine keeps the result
  of an analysis until it is stored here, so a worker that dies in between costs nothing. A missing file, a file that
  takes too much to read, a card without room in all the time a job may wait, and memory the card refused each have a
  sentence of their own. A reason of a newer engine is shown by its code; it ended the job with an error of the
  program.
- The audio engine and the GPU worker can each have a card: `ENGINE_GPU_DEVICE_ID` and `LISTEN_GPU_DEVICE_ID`;
  `GPU_DEVICE_ID` stays the default of both. Setup works out where the model that hears audio questions (Voxtral)
  runs: on its own card, on the engine's with a fixed 11 GB kept for it (`GPU_MEMORY_LIMIT_GB` and
  `ENGINE_RESERVED_EXTERNAL_MB`, both or neither), or not at all (`LISTEN_LAYOUT`). Where it is off, also
  without a GPU, "Listen" questions and captions are refused with the reason instead of queued.
- A second audio engine, for noise removal and extraction only, on a card of its own: `ENGINE_SOUND_GPU_DEVICE_ID` with
  setup, which adds `docker-compose.engine-sound.yml`. It has its own secret and working files. Each engine says what it
  serves and gets only that; work of an engine that is down waits for it and never moves to the other. One card for
  both is refused. The Models page shows each engine with its card, `/health/ready` has a check `sound engine`, and
  `docs/engine.md` explains the layouts and every reason code.
- The audio engine runs beside the app: service `ot-engine`, with its own worker `celery-engine-worker`. It reads
  the recordings from the media volume, read-only, and publishes no port. `./openaudio.sh engine-models` installs
  its models (`ENGINE_MODELS_DIR`, `ENGINE_CAPABILITIES`, `ENGINE_MODEL_SETS`, `ENGINE_ACCEPT_LICENCES`), licences
  first. The Models page names the models that are missing; the app works without them.
- A client for the OpenTranscribe audio engine (`app/engine`): jobs with progress and cancel, separation,
  noise removal, loudness, search text, and the engine's features and models.
- With that engine set up (`ENGINE_URL`), an analysis asks it for sound events, emotion and language in one job
  that reads the recording once (job kind `understand`, queue `engine`). No model of this app does such a step
  instead: what the engine lacks is skipped with its reason, and the other steps run. The results of all steps are saved together; a step without one, or with a part of one, keeps a
  complete earlier result, and the job says why. A busy engine is asked again for up to 6 hours, one that does
  not answer for 15 minutes, and the job shows what it waits for (`waiting`). An install without a GPU has no
  engine, so these steps are skipped at once. Setting `engine_steps_off` (API only) switches steps off.
  The server is not ready without a worker for the queue `engine`.
  A job whose worker was killed is sent again within minutes and finds its work in the engine, instead of failing.
- `/health/ready` has a third state, `degraded` (HTTP 200): the server works, and some analysis is off or waits. The
  check `engine` names the models that a step in use lacks and what does not run, with the engine's reason. A server
  without a GPU worker is `degraded` too; it was `ok`.
- An analysis by the audio engine is followed by one more reading of the file for its loudness (table
  `recording_loudness`), for playing and exporting at an even level later. Nothing shows it yet. A failure of it is
  a line in the log and never one of the analysis.
- **Find the sound for me** on the Extract tab: the audio engine listens for the sound you describe and works on the
  places where it hears it. You choose when no place is marked, always or never (`find_spans`). Where the engine has no
  model for it, the tab and `GET /api/v1/sound-tools` (`find_spans_reason`) say why, and a request that insists is
  refused with that sentence. More than 4 hours at once is refused before the engine is asked.
- Analysis step `sound_quality`, off by default: enjoyment, usefulness, complexity and production quality of the whole
  recording, about 1 to 10 each, from the audio engine. The Measure tab shows them with their meaning, the model and its
  licence, or why there are none. `GET /recordings/{id}/quality` has the same (`aesthetics.model`,
  `sound_quality_reason`), and `/v1` has the operation `sound_quality`.
- Analysis step `noise`, which only the engine does: how far speech is above the background, and loud sounds.
- Database tables for runs made by that engine: which analysis it was, how it ended and why something is
  missing, the engine's version, what the model's licence allows, and the scores of every window (a file in
  the recording's folder, deleted with it). Label layer `sound_span` and model tasks `sound_spans` and `noise`
  are new in the API; nothing writes `sound_span` yet.
- The Speakers page says how many recordings have voiceprints of an older model, with a button that finds their
  speakers again (`GET /voiceprints`, `POST /voiceprints/analyze`). Nothing is analysed until you press it.
- A job of the engine lists what it did other than asked (`notices` in its result): the only recogniser installed, a
  language it did not check, a number of speakers it did not use, a recording with more than one language.
- A sensitivity slider for sound events on the timeline, for recordings the audio engine analysed: it previews the
  events of another threshold from the stored scores, without another analysis, and "Keep this" makes them the
  recording's (`/recordings/{id}/event-scores`). Kept events are approximate and stay marked as such (`approximate` in
  the API); only a new analysis brings back the engine's own. The slider follows the rule the engine declares with
  its scores (contract 1.13). It is off, with the reason, when the engine declares none, or says that a model's events
  cannot be recomputed from its scores.

- The Extract tab has the places where the sound is, a seed, and typed start and end times beside dragging. Results are
  compared with the original and the rest by ear, without a gap and at about the same loudness, and show the
  model, its licence, the settings and the watermark.
- `GET /api/v1/sound-tools` says whether noise removal and separation can be done now, and why not. The Clean and Extract
  tabs and the batch dialog show the reason and switch the action off, instead of failing on a click.
- A recording made by a model says how (`made_by`). `seed` of a separation may be sent as digits in a string, because
  a browser rounds numbers above 2^53.

### Changed

- Search by description finds more: the description is asked in three forms ("a dog barking", "the sound of a dog
  barking", "audio of a dog barking") and their mean is searched for. Recordings need no new analysis.
- The speech quality score (Distill-MOS) is worked out on the card of the GPU worker, with 0.4 GB of its memory. It ran
  on the processor, where a recording of an hour could take most of an hour on a busy machine.
- Sound events have the threshold the audio engine measured for each sound. Until now the app sent one number, 0.3, for
  all of them with every analysis. It sends one only when somebody chose it: **One for all sounds** on the Settings
  page (`event_threshold` in the API, null by default), and **Measured for each sound** goes back. This app's own model,
  on a server without the engine, keeps 0.3. A run says which it was, and the sensitivity slider names no number for
  events that had none. The slider no longer shows sounds the engine keeps off, and where a model sends no scores it
  says so and what to do.
- The quality step scores speech only (Distill-MOS). The four ratings by Audiobox Aesthetics come from the audio engine,
  in the step `sound_quality`, so a server whose engine lacks that model gets no new ones; those already there stay.
  Cleaning rates the sound too only when `sound_quality` is one of the steps in the settings. In the API, `scorer` may be
  empty, and the windows of a quality score have the speech score only. Migration `0009_sound_quality`.
- With the audio engine, the transcript, the speakers and their voiceprints come from it, in the same job as the rest
  of the analysis. The speaker of every word is the one the engine names, no longer worked out from times; turns
  made by hand decide for their words.
- The voice measures of each speaker (pitch, jitter, shimmer, clarity, formants) come from the audio engine, in the
  same job as the rest, over all of a speaker's turns instead of the first minute of speech. `voice_stats` keeps its
  names and has `source` (`engine` or `praat`), `rules_version`, `pitch_spread_st` and `loudness_db`
  besides. Figures Praat made stay until the step runs again. Step `voice` now needs the engine:
  without one a request for it is refused. The measures of a selection are still Praat's.
- Noise removal and extraction by description are done by the audio engine, on the whole file or range instead of
  25-second pieces, with its own progress and a cancel that stops the work. The run keeps the model, the settings and
  the seed that were used. A busy engine is asked again; what it refuses is said in a sentence, such as the longest
  recording its card takes. The new recordings and their run are stored together or not at all.
- `separate` takes `preset` (`fast`, `balanced`, `best`), `seed` and `sound_spans` (where the sound is). The model
  `size` of before is still understood: `small` is `fast`, `base` is `balanced`.
- **Breaking:** cleaning needs the audio engine, so an install without a GPU no longer cleans. Cleaning and extraction
  are refused there with the reason (`409 not_ready`).
- Emotion by the audio engine is marked experimental. Its model knows angry, happy and sad only, so a turn whose best
  score is below the model's own threshold (0.5), such as a calm one, now has no emotion ("No clear emotion"; `label`
  and `confidence` are null, the scores stay in `attrs`) instead of the least unlikely of the three. The job says how
  many. SRT and VTT files leave out marks without words.
- The engine finds the number of speakers itself. `num_speakers`, `min_speakers` and `max_speakers` are used only
  without it; the job says so.
- One language per recording: before, a recording in several languages was transcribed part by part, each with its
  own language. The job names the languages it heard, so the recording can be split.
- Voiceprints are only compared, averaged and grouped with those of the same model. People keep their names, notes,
  links and the voice they are known by.
- A new speaker analysis carries a typed name, a link to a person and hand-edited marks over to the speaker who talks
  at the same times. A named or linked speaker without such a one stays in the list with no turns, to merge or to
  remove (`DELETE /speakers/{id}`), and the job names them (`speaker_not_heard`, `speaker_split` in `notices`).
- Merged speakers keep the voiceprint of the newest analysis, and a name or link that only one of them had.
- The upgrade makes every person's stored voice again from the voiceprints of one model. Going back removes the
  voiceprints the audio engine made: the older version would compare them with others.
- `GPU_DEVICE_ID` has no default and `ENGINE_IMAGE` is new; `./openaudio.sh start` refuses without them, and the
  commands that read or stop work with an old `.env`. Run `./setup-openaudio.sh` once: it shows the cards with their
  free memory and asks, also when `.env` still has the `0` of an earlier version. It never takes one in use by
  itself; with `--yes` it stops and says how to name the card. `GPU_DEVICE_ID=none` needs no engine image.
- `start` looks at the card again and stops, naming the program, when something else works on it.
  `GPU_SHARE_CARD=true` starts all the same.
- A card or a Docker that does not answer stops setup, `start`, `restart`, `update` and `db reset` before they change
  anything. It no longer counts as a machine without a GPU. `none` is written only on a machine without
  an NVIDIA driver and runtime, or by you.
- Images built from a checkout carry the instance's name (`COMPOSE_PROJECT_NAME`), so a second instance does not
  replace those of the first; the names of the default instance are unchanged. The release round tags its images
  with the commit only, and `scripts/build-push.sh` moves `latest` only when it pushes.
- The audio engine is on a network of its own with the API and the two workers that call it, without the internet.
- Stopping the engine's worker gives its jobs back to the queue at once, without counting a try. The engine goes on
  with them, and the next worker takes them over. A worker that lost a job no longer cancels it in the engine.
- `~` and relative paths in `ENGINE_MODELS_DIR` mean the same folder for the scripts as for compose, and an engine
  secret the containers cannot read stops `start` with the command that fixes it.
- A job that is not running any more stops at its next progress and writes nothing, also when it waits for
  another try.

### Removed

- **Breaking:** transcription through a separate OpenTranscribe server. The audio engine transcribes in the same job
  as the rest of the analysis, so no audio is uploaded anywhere for it. `TRANSCRIPTION_PROVIDER`,
  `OPENTRANSCRIBE_URL`, `OPENTRANSCRIBE_API_TOKEN` and `OPENTRANSCRIBE_TIMEOUT_S` are gone: `./setup-openaudio.sh`
  removes them from `.env` and says so, and `./openaudio.sh start` warns while they are there.
- Fake-voice detection in the web interface and the documentation: the analysis step, the warning on speakers
  and labels, the timeline lane and the export choice. Old results are no longer shown.
- **Breaking:** fake-voice detection in the server. The analysis step, job kind and label layer `synthetic`,
  the option `synthetic_threshold` and the speaker field `synthetic_score` are gone from the API, and the
  `/v1` operation `synthetic` answers `404 unknown_operation`. DF Arena 1B is no longer downloaded (4.6 GB
  less); a copy already in the model store is not deleted.

### Upgrading

- Migration `0010_event_threshold` takes a saved sound event threshold of 0.3 out of the settings and out of jobs that
  can still run or be retried. The Settings page saved it with every other change, so it was the default and not a
  choice. Any other number stays. Who wants 0.3 for all sounds chooses it once more on the Settings page.
- Run `./openaudio.sh stop` before `./openaudio.sh update`: the database upgrade rewrites the labels and jobs
  tables under a lock, which can take minutes in a large library, and `update` alone leaves the old workers
  running meanwhile.
- The upgrade deletes the detector's own labels, scores and jobs (also its sentences in the summaries of old
  analysis jobs), and chat requests for `synthetic`. Labels of that layer that a person made or edited become
  ordinary labels. Recordings and all other results stay, and old jobs can still be retried, without the
  removed step. An analysis whose fake-voice step was running fails; retry it.

### Fixed

- `./openaudio.sh start` refuses an audio engine that is too old for the app and names the contract version it needs. That
  engine ended at every start, and the app said only that it cannot be reached.
- A file whose audio has no length is refused as empty. It was called longer than `MAX_AUDIO_SECONDS`.
- Languages asked for together with a transcript that Parakeet wrote are missing for a reason the job now says: that
  model tells none, so run Language alone. It said that the engine does not offer the step.
- An analysis started from a recording or for many recordings uses the saved defaults (language, number of speakers,
  thresholds), as the documentation said. It used the built-in ones; only uploads read the saved ones. A request to the
  API with `options` of its own is as before.
- That the engine could not install or convert a model because its model folder is read-only is said in the check
  `engine` on the Models page, and its refusal to remove one has the same sentence.
- `/health/ready` answers 200 for `degraded`, as documented. It answered 503, so a server that was only limited, for
  example one without a GPU, counted as down.
- Finding a recording's current results reads only the current ones, not every earlier run of the recording.
- A search that timed out no longer leaves its query to the query worker, which takes one at a time:
  the worker skips a query not started within `SEARCH_TIMEOUT_S`, so under load the searches behind it
  no longer all pass the timeout (`503`).

## [0.2.0] - 2026-12-23

### Upgrading

From an install of the `main` branch before this release:

- Running setup again on an existing `.env` generates `API_TOKEN` while it is empty, so the tool API (`/v1`)
  needs `Authorization: Bearer <API_TOKEN>`: put the token in the `api_key` Valve of the Open WebUI tool,
  or it answers `401`.
- A browser that opens OpenAudio by a public domain name that is not the host of `PUBLIC_BASE_URL` or in
  `ALLOWED_HOSTS` gets `400 host_not_allowed`. IP addresses, bare machine names and names ending in
  `.local`, `.lan`, `.home`, `.home.arpa` or `.internal` always work, so the LAN needs no list.
- `IMAGE_TAG` is now the release's version (`0.2.0`), set by setup on every run, instead of `latest`.

### Security

- The API refuses DNS rebinding (a browser request naming an unknown host) and writes from another site's
  page (`403 cross_site_request`, with `Sec-Fetch-Site` or `Origin`); `/v1/jobs` accepts only JSON
  (`415 unsupported_media_type`).
- The PostgreSQL image no longer ships GnuPG and the libraries only it needed, and the GPU image no longer
  ships orjson (both carried unfixed HIGH or CRITICAL findings). Every remaining unfixed finding in the
  images is listed with its reason in `scripts/release/trivy-allowlist.txt`, and the release gate fails
  on any other.
- Uploads are read only as audio or video containers from local files: FFmpeg refuses playlists and
  manifests (HLS, DASH, IMF), concat scripts, images and the SVG decoder, so an upload can neither reach
  libxml2 nor pull in another file. Formats now refused include MXF, DV, RealMedia, raw DTS, TrueHD,
  TTA, TAK, Musepack, SPHERE, DSF and tracker modules; convert them to WAV or FLAC first.
- The backend image no longer ships curl; its healthchecks use Python.
- The PostgreSQL image runs as the `postgres` user (999:999), never root, and no longer ships gosu. An
  existing database volume already belongs to that user and needs no change.

### Added

- Manual labelling: create, edit, split, merge, reassign and bulk edit; label classes; review queue; import and
  export (RTTM, Audacity, CSV, JSON, SRT, VTT, TextGrid).
- Transcription with word timestamps (local, or OpenTranscribe).
- Cleaned, extracted, trimmed, split and redacted audio as new recordings; voice clip set export; batch jobs;
  microphone recording.
- Spectrogram and voice measurements, speech quality scores, language per turn and a synthetic-voice warning.
- Search by description, clip finding and duplicate detection (Olaf), and questions about a recording.
- `/v1` tool API with a status feed, an Open WebUI tool and network overlay.
- A documentation site (`docs-site/`, published to GitHub Pages).
- `setup-openaudio.sh --dev`, `--build` and `--no-models`; `OPENAUDIO_DIR` for the one-line installer.
- A second instance beside the first, named by `COMPOSE_PROJECT_NAME`.
- README sections for installing, updating, backup and restore, uninstalling and running without a GPU.
- `ALLOWED_HOSTS`: public domain names a browser may use to open OpenAudio.

### Changed

- Rebuilt interface, backend, database (PostgreSQL 18 with VectorChord) and containers; Python 3.13.
- Denoising uses DPDFNet and sound events use CED; files are stored on a volume.
- The model download is 36 GB instead of 56 GB: models the code never loads are no longer in the manifest
  (the SAM Audio judge, which also needed a Hugging Face access request, its ImageBind, PE-A-Frame and
  LAION CLAP rankers with their text models, AST, WeSpeaker, CLAP2-small and Gemma). A store filled
  earlier keeps them; `scripts/download-models.sh --list-extra` names them.
- Each model's card says what OpenAudio uses it for and whether it runs on the CPU or the GPU.
- A new `.env` uses the published images, also in a clone. An existing `.env` keeps its mode.
- Setup pulls only images that are missing, so a local image is not replaced.
- `openaudio.sh update` rebuilds a build from a checkout instead of pulling the published images over it.
- The one-line installer also fetches `setup-openaudio.sh`.
- The installer fetches its files from the release's tag, so the compose files always match the images.
- The backend images hold only the code that runs (no requirements files or API contract).
- A step or ask engine whose model needs more GPU memory than the GPU worker's budget is shown as not
  available, with the reason, instead of failing when it runs.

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
- Decoding a file stops just past `MAX_AUDIO_SECONDS`, also when its header hides or understates its length,
  and a clip to find is decoded the same way before Olaf reads it.
- A search waits for the query worker without holding a thread, so a stopped worker no longer stalls the API.
- A model file replaced at the same path is hashed again, so runs record its new revision.
- The scripts read `.env` values the way Compose does (single quotes, escapes, inline comments).
- A first start on a slow or busy disk no longer fails: PostgreSQL and Redis get a start period before
  failed health checks count.
- A library with many copies of one file finds every match: Olaf answers up to 500 matches per query
  instead of its default 50. `GET /api/v1/recordings/{id}/matches` returns at most `limit` (default
  200), duplicates first, and `omitted` says how many were left out; the Find tab says so.
- Deleting a recording while another recording's fingerprint job runs no longer fails that job.
- Cancelling a job stops a step that is waiting on OpenTranscribe.
- `openaudio.sh restart` stops the services and starts them in dependency order, waiting until they are
  healthy, so the API no longer starts while PostgreSQL is still restarting (for example after a restore).
- During an analysis the recording page shows each step's results as soon as that step is done (speakers
  appear while the transcript is still running), instead of only when the whole analysis ends.

### Removed

- User accounts, MinIO, YAMNet, BEATs, DeepFilterNet and the plugin routes. Old data is not migrated.

[Unreleased]: https://github.com/davidamacey/OpenAudio/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/davidamacey/OpenAudio/releases/tag/v0.2.0
