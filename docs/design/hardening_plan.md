# Hardening plan (after the 0.2.0 review, 2026-12-22)

A whole-repo review of `main` found the structure sound: thin routes, cursor paging with no `OFFSET`, only
public UUIDs in responses, a bounded pool that turns a timeout into a 503, clean layers, timeouts on every
subprocess and HTTP call, and no fail-open handlers. Hooks, unit tests and frontend checks pass. What
remains is below: job lifecycle and upload reliability in the backend, contract drift in the frontend, and
a first install that does not yet work for a new user. Every item names its files, the fix, and a test that
fails before the fix and passes after it (red, then green). The cards were reviewed against the code at
38aecc9 before any lane started; the corrections are folded in.

Standards that apply: `database.md` (timeouts, lock order, no query per row, SQL only in repositories),
`api.md` (bounds everywhere, long work in a job, frontend types from the contract), `python.md`,
`svelte.md`, `shell.md`, `docker.md`; claude-setup standards 03 (test integrity), 06 (lanes and one test
wave), 10 (installers) and 17 (files and cleanup).

Owner decisions (2026-12-22): fix everything here before anything is pushed; a new user must be able to
download, install and run the app. Nothing is pushed to GitHub or Docker Hub in this round. The GPU may be
used when no other project is on it (GPU 2 at the time of writing).

## Rules for every lane

- Work only in the lane's worktree; the files in the ownership table are the lane's. Two lanes may touch
  one file only where the table says so, in different functions; the coordinator resolves those merges.
- An API change regenerates `backend/openapi.json` (`cd backend && ../.venv/bin/python -m
  app.cli.export_openapi`) and `frontend/src/lib/api/types.ts` (`npm --prefix frontend run gen:api`) in the
  same commit, so the contract test and the types hook stay green. The coordinator regenerates both again
  after merging.
- A new setting goes in `app/core/config.py` with a default, and a commented row in `.env.example` (and
  the `x-env` block of `docker-compose.yml` when a container must receive it).
- A deleted or renamed test gets a row in `tests/parity/ledger/ledger.tsv`. New test files in the existing
  folders are already covered by the globs in `scripts/guards/tiers.toml`.
- Database tests (`-m db`) are written by the lane and run in the wave; they must be marked.

## Ownership

| Lane | Model | Owns |
| --- | --- | --- |
| A jobs | Opus | `app/jobs/`, `app/workers/` (not `handlers/fingerprints.py` or `handlers/collections.py`), `app/services/ingest.py`, `services/work.py`, `services/jobs.py`, `services/tool.py`, `api/routes/tool.py`, `app/cli/backfill.py`, `repositories/jobs.py`, `backend/tests/db/conftest.py` (adds a committed two-session fixture and a query counter that B and C may use after merge) |
| B bounds | Sonnet | `api/app.py`, `app/db/session.py`, `app/db/migrate.py`, `app/sound/fetch.py`, `services/recordings.py` (`verify_original`), `api/routes/recordings.py` (verify route), `workers/handlers/fingerprints.py`, `repositories/matches.py` (`lock_index`), `app/cli/fingerprints.py`, `ml/runners/_common.py`, a new neutral hashing module |
| C tidy | Sonnet | `services/identities.py`, `services/speakers.py`, `services/labels.py`, `services/analysis_defaults.py`, `services/system.py`, `services/exports.py`, `services/ask.py`, `repositories/` except `jobs.py` and `matches.py`, `workers/handlers/collections.py` |
| D frontend | Sonnet | `frontend/**` (including `scripts/gen-api.mjs` and `e2e/`), `app/schemas/system.py`, a limits route, the bulk delete routes and schemas, and the bulk delete functions in `services/recordings.py` and `services/identities.py` (new functions only) |
| E install | Sonnet | `setup-openaudio.sh`, `openaudio.sh`, `scripts/common.sh`, `docker-compose*.yml`, `README.md`, `CHANGELOG.md`, `docs/market-research.md`, `tests/shell/` |
| F cursors | Sonnet | item (17), after A to E are merged |

`app/core/config.py` and `.env.example` take additions from every lane (new rows only); the coordinator
resolves them at merge.

## Lane A: job lifecycle

- (1) **Cancel walks the whole tree.** `app/jobs/flow.py` `cancel` / `_cancel_one` (around 223-247): a
  child that is itself a parent (`job_params.PARENT_KINDS`) is marked cancelled but its own steps keep
  running, and `_cancel_one` never calls `on_child_finished`. Recurse into every parent child; revoke and
  cancel queued leaves; set running leaves to `cancelling`; finish each cancelled parent through the same
  path a finished child takes. Test (`tests/db/test_jobs_flow.py`): cancel a `batch` of two `analyze`
  chains; every leaf ends `cancelled` or `cancelling`, none stays `queued`.
- (2) **One lock order: parent before child**, in all four places that lock a child first: `_end`
  (`workers/context.py` around 248-253), `_claim` (around 222-230), `cancel` then `finish` on a job that
  has a parent (`flow.py` around 232-236 then 155), and the reaper (`repositories/jobs.py` `stale()`
  locks child rows with `skip_locked`, then `finish` locks each parent). Lock the parent (when there is
  one) before the child everywhere. Tests: a unit test that records the order of lock calls on each path,
  and a two-session db test in which a cancel and a child finish both complete without a deadlock.
- (3) **A batch does not flood the queue and the reaper does not fail waiting work.**
  `services/work.py` (around 149-173) creates about 11 jobs per recording with a `flush` each inside the
  request, and every first step is enqueued at once; with one GPU worker a long backfill outlives
  `QUEUED_GRACE` (12 h, `workers/tasks.py`) and is failed while it waits.
  - The request creates the batch parent only and sends a plain Celery task on the `cpu` queue (no new
    `JobKind`, so no enum migration) that creates the children with a bulk insert. Set the parent's
    `celery_id` to that task so the reaper's queued branch (`repositories/jobs.py` around 128-132) catches a
    lost send; `enqueue()` refuses parent kinds today (`flow.py` around 100), so allow this one send.
  - Children are sent in bounded waves: a setting `BATCH_WAVE_SIZE` (default 8) caps how many of a
    batch's chains are queued or running; each finished chain starts the next. Unsent children have no
    `celery_id`, so the reaper never touches them.
  - `flow._start` reads a parent's children once, not once per child (around 125).
  - `app/cli/backfill.py` goes through the same path.
  - Tests: a query-count test for a 50-recording batch request (bounded, not per recording); at most the
    wave size is ever queued; a lost fan-out send is reaped. The batch response may now report 0 children:
    lane D checks `frontend/e2e/batch.spec.ts`.
- (4) **A failed ingest fails its recording.** `workers/handlers/ingest.py` (around 108-112, 166-170):
  only `JobFailed` calls `_fail_recording`. Fail the recording on any exception (re-raise after) and when
  the reaper ends an ingest job. `services/ingest.py` `register_upload` (110-122): a duplicate whose
  recording is `failed` is re-ingested instead of returned. Tests: a write error in the handler leaves the
  recording `failed`; a re-upload of the same file starts a new ingest.
- (5) **One dedupe rule.** `services/tool.py` (431-448) and `services/ingest.py` (110-122) decide
  differently; the tool path re-ingests a recording that is still `ingesting`. Move the rule into
  `services/ingest.py` and call it from both. Return the recording's ingest job, not
  `latest_for_recording` (which can be any kind). Test: both paths, same file, one ingest job.
- (6) **Concurrent identical uploads.** The `IntegrityError` on `uq_recordings_source_sha256_original`
  comes from `create_original`'s flush (`services/ingest.py` around 78), called by both upload paths
  (also `services/tool.py` around 442). Catch it in the shared rule, roll back and return the winner as
  the duplicate. Remove the staged scratch file on every error after `stage_upload` (`try/finally`). Test:
  the second insert of a sha returns the first recording; no scratch file remains.
- (15a) One `output_file`: delete `services/tool.py`'s copy (around 525) and use
  `services/exports.output_file` (around 58), also in `api/routes/tool.py` (around 162). One listen-model
  lookup: `workers/handlers/asking.py` (around 136) calls `services/ask.listen_key`.

## Lane B: bounds

- (7) **Upload bodies with no length.** `api/app.py` (around 64-80) checks `Content-Length` only.
  `stage_upload` already counts bytes and deletes on too large, so the gap is that the whole body is read
  (and spooled by the multipart parser) before that count. Wrap `receive` in an ASGI middleware that
  counts body bytes and answers 413 once past `MAX_UPLOAD_MB`. Test: a chunked body over the limit gets
  413 after the app has read no more than about the limit from `receive`.
- (8) **Database timeouts.** One cached `get_engine()` (`app/db/session.py` around 19) serves the API,
  workers, CLI, migrations and readiness. Split it: an API engine with `connect_args` (`connect_timeout`,
  `options=-c statement_timeout=... -c lock_timeout=...`), a worker engine with a longer statement timeout,
  and migrations with no statement or lock timeout (`migrate.py` around 20-24 passes the URL to Alembic and
  waits on `pg_advisory_lock`; it uses its own connection without the options). Keep the name
  `get_engine()` for the API engine so callers outside B's files keep working. A lock or statement timeout
  on a request becomes 503 with `Retry-After`, like the pool timeout. Settings with defaults. Test (db,
  committed sessions from A's fixture, or its own engine): a row lock held by another connection makes a
  request fail with 503 within the lock timeout.
- (10) **URL import.** `app/sound/fetch.py` (around 38-50, 67-69): connect to the address that `check_url`
  resolved, keeping the hostname for TLS (`sni_hostname` request extension) and the `Host` header, with
  `trust_env=False` so a proxy setting cannot skip the pin; add an overall deadline. Tests: a resolver
  that answers public then private is refused; a server that trickles bytes is cut at the deadline.
- (11) **Long work out of requests; one hashing helper.** `services/recordings.py` `verify_original`
  (around 137-160) hashes the whole file in the request. Run it as a plain Celery task on the `cpu` queue;
  the route (`api/routes/recordings.py` around 122) answers 202 with something the UI polls (name the
  response in the hand-back for lane D, `JobsTab.svelte` around 16-20). Move `sha256_file` from
  `workers/context.py` (which imports the ML layer) to a neutral module, used by B's code and by
  `ml/runners/_common.file_revision`; lane A switches `context.py` and `services/ingest.py` (around 39) to
  it after merge (the coordinator does this if A is done first).
- (12) **Fingerprint lock.** `workers/handlers/fingerprints.py` (around 40-42) holds a transaction across
  the `olaf` subprocess. Use a session-level `pg_advisory_lock` on a connection with no open transaction
  and no lock timeout (`repositories/matches.py` `lock_index` around 20, also used by
  `cli/fingerprints.py` around 55), so the writer stays mutually exclusive without an open transaction.
  Test: two holders cannot hold the lock at once; no transaction is open while the subprocess runs.

## Lane C: smaller backend items

- (13) Voice centroids: `services/identities.py` `create_identity` (around 66-72) and
  `services/speakers.py` `merge_speakers` (around 98-100) refresh the centroid of every identity they take
  speakers from (as `update_speaker` does, around 70-78). Test: the old identity's centroid changes.
- (14) SQL into repositories: `services/analysis_defaults.py` (16, 22-28), `services/system.py` (around
  43-46, raw `text()`), `db.get(Identity, ...)` in `services/speakers.py` (77, 107) and
  `workers/handlers/collections.py` (61).
- (15b) One `recording_refs` (`repositories/labels.py` around 155 and `repositories/speakers.py` around 126).
- (16) `services/labels.py` merge (around 342-343) deletes words one row at a time: one
  `annotation_id IN (...)` delete in `repositories/labels.py`.
- (23b) Readiness without a GPU: `services/system.py` (around 108) fails `/health/ready` when no GPU worker
  answers. A missing GPU worker is reported (degraded, with a reason) but is not a readiness failure;
  missing CPU or query workers still are. Test: readiness with only the CPU and query workers is ready.

## Lane D: frontend

- (18) Typed calls: `frontend/src/lib/api/*` posts untyped bodies and reads `.data` as `any`.
  `gen-api.mjs` drops every operation (`exclude: ['/.*/']`), so only schema types exist: either generate
  the operation types too, or name the request and response schema on every call. No hand-written copy of
  a wire type (`collections.ts`, `speakers.ts`, `ask.ts`, `Page<T>` in `models.ts`).
- (19) Limits from the backend: the `MAX_*` values in `app/schemas/understanding.py` (around 14-17) are
  served by a small limits route (schema in `app/schemas/system.py`) and read by `api/search.ts` and
  `workbench/measure.ts`. `STEPS` (`lib/analysis.ts`) is checked against the generated `AnalysisStep`
  type (`satisfies Record<AnalysisStep, ...>`) so a new backend step fails the type check. `LANGUAGES`
  (`routes/settings/+page.svelte`) stays in the frontend unless a backend list exists without importing a
  model runner; say which in the hand-back.
- (20) Lists cut silently: `CollectionView.svelte` (around 57) stops at 300 recordings (`allPages(..., 3)`)
  and the library collection filter (`routes/library/+page.svelte` around 89) at 100. Page on demand, or
  say that the list is cut.
- (21) Bulk delete: library (`routes/library/+page.svelte` around 117) and speakers (`routes/speakers/
  +page.svelte` around 102) delete one item per request. Add bounded bulk routes (ids in the body, at most
  500, one transaction; files removed after the commit as the single delete does) with new service
  functions beside the single delete ones, and call each once. Tests: backend unit or db test per route
  (over the limit is 422; one transaction); frontend test that one request is sent.
- Check `e2e/batch.spec.ts` against lane A's batch change (3).

## Lane E: a new user can install and run it

- (22) **Production is the default.** A clone and the one-line installer both write `.env` for the
  published images (`docker-compose.yml:docker-compose.prod.yml`); `setup-openaudio.sh --dev` chooses the
  development overlay and `--build` a production build from the checkout (`docker-compose.yml` alone).
  Setup pulls with `docker compose pull --policy missing` (never replacing an image that is present) and,
  if an image cannot be pulled, says so and offers `--build`. `OPENAUDIO_RAW_BASE` accepts a `file://`
  base (curl supports it), which the wave uses. `tests/shell/test_setup.sh` (around 31-32 asserts the dev
  default today) covers each mode.
- (23a) **A machine with no GPU.** `start` already scales the GPU worker to 0; `health` reports it as "not
  started (no GPU)" and does not fail. Test in `tests/shell/test_openaudio.sh`.
- (24) **A second instance.** `COMPOSE_PROJECT_NAME` (default `openaudio`, so today's names and data are
  unchanged) sets the project (`name:`), every `container_name`, the volume names
  (`${COMPOSE_PROJECT_NAME:-openaudio}_pg18_data` and the others), and the Open WebUI alias. `openaudio.sh`
  (around 9, 12, 109), `setup-openaudio.sh` (around 121) and `tests/shell/test_openaudio.sh` (around 28)
  use the same name. A row in `.env.example`.
- (25) **README for a new user.** Requirements (Docker and Compose version, disk for images and models,
  GPU optional), install (one-liner and clone), first start, which models need `HF_TOKEN` and which
  features work without a GPU, update, backup and restore, uninstall, and a separate development section.
  Every command in it is one the wave runs.
- (26) `docs/market-research.md` gets a dated note that it predates 0.2.0 and describes the old design.
  `CHANGELOG.md` gets an `[Unreleased]` section listing this round's fixes (the coordinator completes it).

## Lane F: cursors without integer ids (after the merge)

- (17) Cursors are base64 JSON that include the integer id (`repositories/paging.py` around 16); they are
  built in the services (recordings, jobs, collections, labels, identities, ask). Keep every order key and
  index as it is (lists sort by `(created_at, id)`, `(start_s, id)`, `(confidence, id)` or `id`); the
  cursor carries only the last row's `public_id`, and the repository compares against the sort columns of
  that row (`(SELECT ... FROM t WHERE public_id = :p)`, served by the existing `uq_*_public_id`). No
  migration. The query-plan tests must still pass. Test: a decoded cursor holds no integer; a cursor of a
  deleted row gives 400 (or restarts) rather than a wrong page.

## Order and verification (the wave)

Lanes A to E run in parallel with light checks only and commit. The coordinator merges them with `--no-ff`,
applies the cross-lane follow-ups named in the hand-backs, regenerates `openapi.json` and `types.ts`, runs
lane F, and runs one wave on the merged tree:

1. `pre-commit run --all-files` for both stages; backend, script and tool unit tests; frontend `check`,
   `lint`, `test`, `build`; `tests/shell/*.sh`.
2. Dev images rebuilt; `pytest -m db` and `pytest -m e2e` in the dev images
   (`docker compose run --rm --no-deps` with the override file, so the running stack is not replaced).
3. `pytest -m gpu` on a free GPU.
4. Production images rebuilt from the merged tree and the running stack restarted on them; `health`,
   browser tests (`BASE_URL=http://localhost:5473 npm run test:e2e`).
5. **Fresh install as a new user**: the one-line installer with `OPENAUDIO_RAW_BASE=file://<merged
   checkout>`, into a scratch folder under `.claude/tmp/`, `COMPOSE_PROJECT_NAME=openaudio-fresh`, other
   ports, the local images (pull policy missing), the existing model store read-only; then `start`,
   `health`, upload a sample, clean it, check the result, `purge`. Also once with the GPU worker scaled to
   0, as on a machine without a GPU.

A red goes back to one lane. After green: remove worktrees and branches, finish `CHANGELOG.md`.

## Release (needs the owner's yes; not in this round)

Build, scan (Trivy) and push the four images as `0.2.0` and `latest`; push `main`; annotated tag `v0.2.0`;
watch CI go green on GitHub. Until then Docker Hub holds February's images and no GPU or Postgres image,
so the published one-line install cannot work until it is done.
