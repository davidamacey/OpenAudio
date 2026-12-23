# Hardening plan (after the 0.2.0 review, 2026-12-22)

A whole-repo review of `main` found the structure sound: thin routes, cursor paging with no `OFFSET`, only
public UUIDs on the wire, a bounded pool that turns a timeout into a 503, clean layers, timeouts on every
subprocess and HTTP call, and no fail-open handlers. Hooks, unit tests and frontend checks pass. What
remains is below: job lifecycle and upload reliability in the backend, and contract drift in the frontend.
Each item names its files, the fix, and the test that must fail before the fix and pass after it.

Standards that apply: `database.md` (timeouts, lock order, no query per row, SQL only in repositories),
`api.md` (bounds everywhere, long work in a job, frontend types from the contract), `python.md`,
`svelte.md`; claude-setup standards 03 (test integrity) and 06 (lanes and one test wave). Database tests run
with `docker compose exec backend pytest -m db` against `openaudio_test` in the dev images.

## Lane A: job lifecycle (backend, Opus)

- (1) **Cancel walks the whole tree.** `app/jobs/flow.py` `cancel` / `_cancel_one`: a child that is itself a
  parent (`job_params.PARENT_KINDS`) is marked cancelled but its own steps keep running. Recurse into
  every parent child; revoke and cancel queued leaves, set running leaves to `cancelling`.
  Test (`tests/db/test_jobs_flow.py`): cancel a `batch` of two `analyze` chains; every leaf ends
  `cancelled` or `cancelling`, none stays `queued`.
- (2) **One lock order: parent before child.** `services/jobs.py` cancel locks parent then children;
  `workers/context.py` `_end` locks the child and then `flow.finish` locks the parent. Make `_end` take the
  parent lock first (`jobs_repo.lock(parent_id)`, then the child), so both paths agree. Test: two sessions,
  one cancelling the parent and one finishing a child, both finish with no deadlock error.
- (3) **The reaper does not fail work that is only waiting.** `workers/tasks.py` `QUEUED_GRACE` (12 h) fails a
  queued job that is waiting behind a long GPU queue (a backfill of thousands of recordings). Either
  enqueue a batch's children in bounded waves (the next wave when one finishes) or key "lost" on the
  broker: a queued job is lost only when its Celery id is unknown to the broker and to the workers.
  Prefer bounded waves: it also fixes (9). Test: a queued job older than the grace whose queue is still
  draining is not failed.
- (4) **A failed ingest fails its recording.** `workers/handlers/ingest.py`: only `JobFailed` calls
  `_fail_recording`. Fail the recording on any exception (re-raise after) and when the reaper ends an
  ingest job. `services/ingest.py` `register_upload`: a duplicate whose recording is `failed` is
  re-ingested instead of returned. Test: a write error in the handler leaves the recording `failed`; a
  re-upload of the same file starts a new ingest.
- (5) **One dedupe rule.** `services/tool.py` (around `431-448`) and `services/ingest.py` (`110-122`) decide
  differently; the tool path re-ingests a recording that is still `ingesting`. Move the rule into
  `services/ingest.py` and call it from both. Return the recording's ingest job, not
  `latest_for_recording` (which can be any kind). Test: both paths, same file, one ingest job.

## Lane B: uploads and database bounds (backend, Sonnet)

- (6) **Concurrent identical uploads.** `services/ingest.py`: the second `flush` violates
  `uq_recordings_source_sha256_original` and answers 500. Catch that `IntegrityError`, roll back and
  return the winner as the duplicate. Remove the staged scratch file on every error after `stage_upload`
  (`try/finally`). Test: the second insert of a sha returns the first recording; no scratch file remains.
- (7) **Upload bodies with no length.** `api/app.py` (65-85) checks `Content-Length` only; a chunked body is
  written whole before any count. Count bytes in the size-limit middleware as the body streams and stop
  at `MAX_UPLOAD_MB` with 413 (Starlette `Request.stream()`). Test: a chunked body over the limit gets 413
  and leaves nothing in scratch.
- (8) **Database timeouts.** `app/db/session.py`: add `connect_args` with `connect_timeout` and
  `options=-c statement_timeout=... -c lock_timeout=...` for the API engine (workers may use a longer
  statement timeout). Values in `core/config.py`, documented in `.env.example` only if they are settings.
  Test: a lock held by another session makes a request fail with 503 within the lock timeout.
- (9) **Batch fan-out off the request.** `services/work.py` (149-173) creates about 11 jobs per recording with
  a `flush` each inside the request. Create the batch parent in the request and fan out in a `cpu` job,
  with a bulk insert of the children; `flow._start` reads children once per parent, not per child.
  Test: a query-count test for a 50-recording batch.
- (10) **URL import.** `app/sound/fetch.py`: connect to the address that `check_url` resolved (an httpx
  transport bound to it, `Host` header kept) so a rebinding host cannot pass, and add an overall
  deadline. Test: a resolver that answers public then private is refused.
- (11) **Long work out of requests.** `services/recordings.py` `verify_original` hashes the whole file in the
  request: make it a `cpu` job and reuse `workers/context.py` `sha256_file` (one hashing helper; also
  `ml/runners/_common.file_revision`).
- (12) **Fingerprint transaction.** `workers/handlers/fingerprints.py` (40-42) holds the advisory-lock
  transaction across the `olaf` subprocess; take a lease row or a Redis lock instead and commit first.

## Lane C: smaller backend items (Haiku or Sonnet)

- (13) Voice centroids: `services/identities.py` `create_identity` and `services/speakers.py`
  `merge_speakers` refresh the centroid of every identity they take speakers from (as `update_speaker`
  does). Test: the old identity's centroid changes.
- (14) SQL into repositories: `services/analysis_defaults.py`, `services/system.py` (raw `text()`),
  `db.get(Identity, ...)` in `services/speakers.py` and `workers/handlers/collections.py`.
- (15) Duplicates: one `recording_refs` (`repositories/labels.py`, `repositories/speakers.py`), one
  `output_file` (`services/tool.py`, `services/exports.py`), one listen-model lookup
  (`handlers/asking.py`, `services/ask.listen_key`), `tool._ask_ready` calls `ask.require_engine`.
- (16) `services/labels.py` merge deletes words one row at a time: one `annotation_id IN (...)` delete in
  `repositories/labels.py`.
- (17) Cursors carry the integer id (`repositories/paging.py`): put the public UUID in the cursor and order by
  `(created_at, public_id)` with a matching index, or sign the cursor. Needs a migration if an index is
  added (`migration-safety` skill).

## Lane D: frontend (Sonnet)

- (18) Typed calls: `frontend/src/lib/api/*` posts untyped bodies and reads `.data` as `any`. Use the
  generated request and response types for every call; drop the hand-written copies in
  `collections.ts`, `speakers.ts`, `ask.ts` and `Page<T>` in `models.ts` once the contract names them.
- (19) Limits and lists from the backend: the 60/120/30 s limits (`api/search.ts`, `workbench/measure.ts`),
  `LANGUAGES` (`routes/settings/+page.svelte`) and `STEPS` (`lib/analysis.ts`) come from the contract or
  a settings endpoint, not constants.
- (20) Lists cut silently: `CollectionView.svelte` stops at 300 recordings (`allPages(..., 3)`) and the library
  collection filter at 100. Page on scroll or say that the list is cut.
- (21) Bulk delete: library and speakers pages delete one item per request. Add a bulk endpoint in the
  backend (bounded ids, one transaction) and call it once.

## Docs and release (owner decisions marked)

- (22) **Owner:** the README quick start gives the development stack (`.env.example` `COMPOSE_FILE` includes
  the override). Decide whether a clone defaults to production images, then document development
  separately.
- (23) **Owner:** `docs/market-research.md` describes the old architecture (OpenSearch, YAMNet,
  DeepFilterNet, MinIO). Delete it, or add a dated note that it predates 0.2.0.
- (24) CHANGELOG: date the 0.2.0 heading and add `[Unreleased]` and compare links in the release round
  (`release-round` skill), then an annotated `v0.2.0` tag.

## Order and verification

Lanes A, B and D touch different files and run in parallel worktrees (`lane-waves` skill); C follows A and B.
Each lane runs its own unit tests and the hooks on touched files. The coordinator merges with `--no-ff`
and runs one wave on the merged tree: `pre-commit run --all-files` (both stages), backend unit tests,
`pytest -m db`, `pytest -m e2e` against the dev stack, frontend `check`, `lint`, `test`, `build` and
`test:e2e`. GPU tests only with a GPU booked for OpenAudio.
