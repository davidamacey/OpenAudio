# Understanding plan: see, measure, search, score, ask, match, flag and split by language

Fake-voice detection was removed.

Written 2026-12-21 on `main` (`ca0be19`) for branch `understand/2026-12`. Lanes, standards and checks follow
section 0 of `docs/design/revival_plan.md`: light checks in lanes, failing test first, `--no-ff`, no push, nobody
reads `.env`, and a `relay` grant for every GPU run. Research: `docs/research/audio-capabilities.md`. The database
holds real data, so schema changes go in a new revision on top of `0001_baseline`. Existing `/api/v1` routes and
`/v1` operation ids and fields stay; everything here is additive.

## 0. Changes from the coordinator (override what follows)

- Olaf: the owner approved building it into the images and running it, so item 6 includes clip finding as planned
  (B2 and every `find_clip` part). Real `query --fragmented --format json` output is in
  `.claude/work/olaf_query.json` (main checkout); `reference_start - query_start` is the offset.
- Read engine: the owner chose the Glimmer model already served by vLLM in the Open WebUI stack; `TEXT_LLM_URL`
  points there.
- Large models may use whichever GPU is granted over relay; the registry swaps them.

## 1. Owner choices (2026-12-21)

(1) Spectrogram view and voice measurements: pitch, formants, clarity. (2) Search by description, returning
recordings with time ranges. (3) Quality scores before and after cleaning. (4) Captions and questions with two
engines. "Listen" is a small audio-language model. "Read" is the optional local Muse Glimmer on vLLM, which takes no
audio and reasons only over our transcript, speakers, events, emotion and languages; it is reached through an
OpenAI-compatible URL in config and is off by default. (6) Duplicates and Shazam-like clip finding. (7) A
synthetic-speech hint. (8) Language per segment, routing transcription, behind an interface OpenTranscribe can
reuse (noted only; that repo is not edited). Not wanted: music analysis (item 5).

## 2. Models and libraries (read 2026-12-21 from cards, PyPI, GitHub and the Hub API)

Images: `openaudio-gpu` (Python 3.13, torch 2.14.1 cu130, torchaudio 2.11.0, transformers 5.27.1, numpy 2.5) and
`openaudio-backend` (API and CPU worker, no torch). **No new image is needed.** Every addition is pure Python on these
pins, a cp313 wheel or a static binary. Remote model code and torchaudio 2.11 I/O are the risks; each has a fallback
in the same image, and runners take arrays, never `torchaudio.load`.

| Feature | Pick (pin) | Size, runs on | Licence | Fallback | Evidence |
| --- | --- | --- | --- | --- | --- |
| Spectrogram | wavesurfer.js 8.1.2 Spectrogram plugin (installed; `scale` mel/linear, `useWebWorker`) | browser | BSD-3 | none needed | `spectrogram-setup.d.ts` |
| Voice measures | `praat-parselmouth` 0.4.7 (cp313 manylinux wheel, numpy only) | CPU, backend image | GPL-3.0 (fits AGPL) | librosa 1.1 `pyin` + LPC | PyPI 2025-11-27 |
| Search | `laion/clap2-large-audioxl-s1B` @ `38a42731` via `open_clip_torch` 4.3.0 (`open_clip.audio`; timm ≥ 1.0.30, tiktoken); dim 960; clips ≤ 30 s | 340M, ~1.4 GB; GPU, CPU for text | Apache-2.0 | `clap2-small-audioxl-s1B` (dim 512, same API); if open_clip will not resolve, `laion/larger_clap_general` @ `ada0c23a` via transformers `ClapModel` (dim 512), since 5.27.1 has no Clap2 class | card; arXiv:2611.11592 |
| Speech quality | `distillmos` 0.9.1, weights in the wheel (16.9 MB, `weights_only=True`); `xls-r-sqa` 0.1.0 code only | CPU | MIT | DNSMOS P.835 `sig_bak_ovr.onnx` (DNS-Challenge @ `e14b0109`, 1.2 MB, onnxruntime) | wheel read; arXiv:2502.05356 |
| General quality | `audiobox_aesthetics` 0.0.4 + `facebook/audiobox-aesthetics` @ `9b1dd8e5` (415 MB); scores production quality (PQ), production complexity (PC), content enjoyment (CE), content usefulness (CU) | 104M; GPU ~1 GB | CC-BY-4.0 | speech MOS only | card, README |
| Listen | `mistralai/Voxtral-Mini-3B-2507` @ `3060fe34`, `VoxtralForConditionalGeneration` (in transformers 5.27.1), `mistral-common[audio]` 1.13.1 | 4.68B, ~9.5 GB bf16 | Apache-2.0 | `google/gemma-4-E2B-it` @ `4adf1574` (speech-led, audio ≤ 30 s, 5.1B) | card |
| Read | Glimmer via vLLM `/v1/chat/completions`, `openai` SDK 3.74.1 (built-in retries and timeout) | remote | owner's | `httpx` 0.29 | vLLM server docs |
| Duplicates, clips | Olaf v4.1.2 CLI (`store --with-ids`, `query [--fragmented] --format json`, `delete`; LMDB). Release `olaf_cli-linux-x86_64.tar.gz` sha256 `0c9e7d708172e5a665ff91f10e2d42cd238581182ee780114194fd96a7a551c3` | CPU | AGPL-3.0 (Q5) | duplicates only: Chromaprint `fpcalc` 1.5.1 (Debian trixie); clip finding fails loudly | README, `cli.md`, `configuration.md` |
| Synthetic | `Speech-Arena-2025/DF_Arena_1B_V_1` @ `fb6ce85d`, `pipeline("antispoofing", trust_remote_code=True)`, 16 kHz | 1.15B, ~2.5 GB bf16 | non-commercial | `garystafford/wav2vec2-deepfake-voice-detector` @ `c6630602` (315M, Apache-2.0, unmeasured) | card: EER 1.1-4.7 % on ASVspoof 2019/21, 17.3 % on 2024 |
| Language | `speechbrain/lang-id-voxlingua107-ecapa` @ `0253049a`, `speechbrain` 1.1.2 (torch ≥ 2.7.1), 107 languages | 21M; GPU 0.5 GB | Apache-2.0 | Whisper `detect_language` on the stored turbo | card; PyPI 2026-10-14 |

Weights go only into the store (`MODEL_STORE_DIR`, the NAS audio folder), through `models/manifest.yaml` and
`scripts/download-models.sh`, mounted `:ro` with `HF_HUB_OFFLINE=1`. SpeechBrain's `savedir` goes under
`SCRATCH_DIR`, because it writes links. Olaf (pinned by sha256) and Distill-MOS (pinned by wheel hash) ship in the
images.

## 3. Contract (changes go through the coordinator)

### 3.1 Environment (B: compose and `.env.example`; A: `app/core/config.py`)

| Variable | Default | Meaning |
| --- | --- | --- |
| `TEXT_LLM_URL` | empty (off) | OpenAI-compatible base, e.g. `http://host.docker.internal:8000/v1`; read engine not ready while empty |
| `TEXT_LLM_MODEL`, `TEXT_LLM_API_KEY` | empty | model id (empty: first id of `GET {url}/models`); bearer key, never logged |
| `TEXT_LLM_TIMEOUT_S`, `TEXT_LLM_MAX_CONTEXT_CHARS` | `120`, `48000` | per call; longer context is cut, with a marker |
| `ASK_MAX_AUDIO_S` | `600` | most audio the listen engine hears in one call (section 7) |
| `SEARCH_TIMEOUT_S` | `15` | API wait for a text-query embedding |
| `FINGERPRINT_DIR` | `/data/media/fingerprints` | Olaf LMDB on `openaudio_media`, written only by the CPU worker |
| `GPU_MEMORY_LIMIT_GB` | empty | now also enforced with `torch.cuda.set_per_process_memory_fraction` |

The CPU worker also gets `extra_hosts: host.docker.internal:host-gateway`.

### 3.2 Schema: revision `0002_understanding` (A), down_revision `0001_baseline`

Enum values go in with `ALTER TYPE … ADD VALUE IF NOT EXISTS` in `op.get_context().autocommit_block()`, from frozen
literals: `model_task` += `quality, language, audio_embedding, captioning, antispoof, fingerprint, voice`;
`annotation_layer` += `language, caption, synthetic`; `job_kind` += `language, quality, embed, voice, synthetic,
caption, fingerprint, find_clip, ask_audio, ask_text`. New types: `match_kind (duplicate, contains, contained_in,
overlap)` and `ask_engine (listen, read)`. Downgrade drops the new tables, columns and types; enum values stay, and
`IF NOT EXISTS` keeps the round trip safe.

| Table | Key columns and constraints | Indexes |
| --- | --- | --- |
| `audio_windows` | `id` identity; `recording_id`, `run_id` cascade; `start_s`, `end_s` CHECK `0 <= start_s < end_s`; `embedding vector(960) NOT NULL` | `(recording_id, start_s)`; `(run_id)`; `vchordrq (embedding vector_cosine_ops)` (Q3) |
| `quality_scores` | `recording_id` PK/FK cascade; `run_id` SET NULL; `speech_mos real NULL` CHECK 1..5; `aes_pq`, `aes_pc`, `aes_ce`, `aes_cu real NULL`; `speech_s`; `scorer`; `windows jsonb` (≤ 1440 items) | `(run_id)` |
| `recording_matches` | `id`; `recording_id`, `other_recording_id` cascade, CHECK they differ; `run_id` cascade; `kind match_kind`; `start_s`, `end_s`, `other_start_s`, `other_end_s`, `score real`; one row per direction | unique `(recording_id, other_recording_id, start_s)`; `(recording_id, kind)`; `(other_recording_id)`; `(run_id)` |
| `recording_questions` | `id`, `public_id`; `recording_id` cascade; `job_id` SET NULL; `engine`; `model_version_id NULL`; `question` CHECK length 1..2000; `answer NULL`; `start_s`, `end_s NULL`; timestamps | `(recording_id, created_at DESC, id DESC)`; `(job_id)`; `(model_version_id)` |
| `speakers`, `recordings` (new columns) | `speakers.voice_stats jsonb NULL`, `speakers.synthetic_score real NULL` (0..1); `recordings.fingerprinted_at timestamptz NULL` | |

Re-run rule (revival 3.2), extended: when a run becomes current, the same transaction deletes the earlier run's
`audio_windows`, `recording_matches`, and model-made `language`, `caption` and `synthetic` annotations.

New layers: `caption` keeps its text in `label`, so the trigram index finds it. `language` puts an ISO 639-1 code
in `label` and the top 3 in `attrs.scores`. `synthetic` gets rows only for windows at or above the threshold, with
`confidence` as the spoof score. Every new query has an index above and a query-plan test (`enable_seqscan = off`
for `vchordrq`).

### 3.3 Runtime interfaces (A, `app/ml/runtime.py`; plain dataclasses; workers call only these)

```python
LanguageGuess(Span): language: str; confidence: float; scores: dict[str, float]
class LanguageIdentifier(ModelRunner): sample_rate; min_seconds; def identify(self, audio) -> LanguageGuess
class AudioEmbedder(ModelRunner): sample_rate; window_s; dim  # embed_audio(windows), embed_text(texts) -> (n, dim)
class QualityScorer(ModelRunner): sample_rate; def score(self, audio, *, speech: bool) -> QualityScores
class SpoofDetector(ModelRunner): sample_rate; window_s; def score(self, audio) -> SpoofScore  # 0..1
class AudioLanguageModel(ModelRunner): sample_rate; max_audio_s
    def generate(self, audio: np.ndarray | None, prompt: str, context: str) -> str
```

Pure, unit-tested modules in `app/analysis/` (no DB or model imports). `language_routing.plan_chunks(spans,
parakeet_langs) -> [Chunk(start_s, end_s, language, model_key)]`: a span under 3 s with confidence below 0.6 takes
its neighbour's language, gaps under 0.5 s merge, chunks are at least 2 s. `voice.py` wraps Parselmouth.
`matches.py` turns Olaf JSON into coverage: `duplicate` when both sides are ≥ 80 % covered at one offset,
`contains`/`contained_in` when one side is, `overlap` when ≥ 10 s match. `ask_context.py` builds the transcript
(speakers, times), events, emotion, languages, quality and captions within budget; its read prompt says the model did
not hear the audio and must say when the analysis lacks the answer. **OpenTranscribe reuse (note only):**
`LanguageIdentifier`, `LanguageGuess`, `language_routing.py` and the SpeechBrain runner need only numpy, torch and
speechbrain, so they copy unchanged; the coordinator tells OpenTranscribe over `relay` after the wave.

New `catalog.SPECS` (`vram_gb`, device): language `speechbrain/lang-id-voxlingua107-ecapa` (0.5, gpu);
audio_embedding `laion/clap2-large-audioxl-s1B` (2.0, gpu); quality `distillmos` (0, cpu) and
`facebook/audiobox-aesthetics` (1.0, gpu); antispoof `Speech-Arena-2025/DF_Arena_1B_V_1` (3.0, gpu); captioning
`mistralai/Voxtral-Mini-3B-2507` (10.5, gpu) and `text-llm` (remote, present when `TEXT_LLM_URL` is set);
fingerprint `olaf` (0, cpu); voice `praat-parselmouth` (0, cpu). Fallbacks, tried on a load or smoke failure as in
`transcriber_order`: `dnsmos-p835` (0, cpu), `garystafford/wav2vec2-deepfake-voice-detector` (1.5),
`google/gemma-4-E2B-it` (10.5).

### 3.4 Jobs, steps, queues (A)

**Steps.** `AnalysisStep` gains `language, quality, embed, voice, synthetic, caption, fingerprint`. `STEP_ORDER`:
vad, diarization, language, transcription, emotion, voice, synthetic, events, features, quality, embed,
fingerprint, caption. `ordered_steps` adds `vad` to `language`, `voice`, `synthetic` or `quality` when neither `vad`
nor `diarization` is requested. It adds `language` to `transcription` when `options.language` is unset.

**Queues.** `gpu`: language, quality, embed, synthetic, caption, ask_audio. `cpu`: voice, fingerprint, find_clip,
ask_text. A new `query` queue runs only `openaudio.embed_text`, the one task with a result: a Redis result backend
and per-task `ignore_result=False`, with the global `task_ignore_result=True` kept (Celery 5.7 tasks docs). The API
awaits it with `anyio.to_thread.run_sync(result.get, timeout=SEARCH_TIMEOUT_S)`.

**What the new steps do.**

| Step | Behaviour |
| --- | --- |
| `embed` | 10 s windows, 5 s hop, skipping windows under -60 dBFS RMS |
| `synthetic` | Windows of ≤ 8 s over each speaker's turns. A speaker's score is the duration-weighted mean. Threshold `AnalyzeOptions.synthetic_threshold`, default 0.8 |
| `quality` | MOS on speech regions, aesthetics on all audio, in 10 s windows |
| `caption` | One caption per chunk of ≤ `ASK_MAX_AUDIO_S`, with that chunk's events and transcript as context |
| `fingerprint` | Runs after each ingest of an original (derived recordings are not indexed). It runs `olaf store --with-ids <canonical> <public_id>` under a Postgres advisory lock (writes only), then `query --fragmented`, and writes matches for both sides |
| `find_clip` | Takes a range or an uploaded clip of ≤ 60 s. Up to 50 matches go in `job.result`, plus a JSON `report` output |

Fingerprint upkeep: matches to deleted ids are dropped at query time, and `app/cli/fingerprints.py rebuild`
re-indexes into a fresh folder and swaps it in, so deletes never touch the index. **Clean:**
`CleanRequest.score_quality: bool = True` queues `quality` for the child after a successful clean, and for the parent
if it has no current score. **Uploads:** `fingerprint` always runs; `quality` and `embed` join the default steps;
`language`, `voice`, `synthetic` and `caption` are opt-in in Settings; `app/cli/backfill.py --steps
fingerprint,quality,embed` makes one `batch` job for existing recordings.

**Transcription with a current `language` run.** One language becomes the hint. Several go through `plan_chunks`:
Parakeet gets its 25 languages and Whisper the rest, with the language forced; segments merge by time, each with
`attrs.language`. The OpenTranscribe provider is unchanged.

### 3.5 HTTP API (A provides; C uses generated types; B's tool uses `/v1`)

Cursor paging and `{"detail", "code"}` errors as today; handlers plain `def` or truly async, within these bounds.

| Route | Request | Response and bounds |
| --- | --- | --- |
| `GET /recordings/{id}/excerpt` | `start_s`, `end_s` | `audio/wav`, read by `soundfile` seeking in the canonical FLAC; ≤ 120 s, else 413 |
| `GET /recordings/{id}/measure` | `start_s`, `end_s` (≤ 30 s) | `{start_s, end_s, step_s: 0.01, pitch_hz[], formants_hz: {f1, f2, f3}, summary: {f0_median_hz, f0_min_hz, f0_max_hz, f1_hz, f2_hz, f3_hz, hnr_db, jitter_pct, shimmer_pct, voiced_fraction}}` |
| `GET /recordings/{id}/quality` | | `{current, parent, delta: {speech_mos, aes_pq}\|null}`; each score is `{speech_mos, aesthetics: {pq, pc, ce, cu}, speech_s, scorer, scored_at, windows}` |
| `GET /search` / `POST /search/similar` | `q`, `collection`, `limit` ≤ 50 / `{recording_id, start_s, end_s, limit}` (averages stored windows, no model call) | `{items: [{recording: {id, name, duration_s}, score, ranges: [{start_s, end_s, score}]}]}`; adjacent hits merge; timeout → 503 `query_unavailable` |
| `GET /recordings/{id}/matches` | | `{items: [{other: {id, name}, kind, start_s, end_s, other_start_s, other_end_s, score}]}` |
| `POST /recordings/{id}/find-clip` / `POST /find-clip` | `{start_s, end_s}` / multipart `file` ≤ 60 s | 202 `{job}` |
| `POST /recordings/{id}/ask` | `{question, engine: listen\|read, start_s?, end_s?}` | 202 `{question, job}`. Listen needs a range ≤ `ASK_MAX_AUDIO_S` (or a recording that short), else 400 `range_too_long`; an engine that is not ready → 409 `not_ready` |
| `GET /recordings/{id}/questions`, `GET /ask/engines` | `cursor` | the list; `[{engine, ready, reason, model_key}]` |
| `GET /v1/search` | `q`, `limit` | same shape as `/search`, plus a `url` per item |

Additive fields: `duplicate_count` and `speech_mos` on recording items; `voice_stats` and `synthetic_score` on
speakers. `/models` lists the new tasks, and analyze `steps` accepts the new values.

New `/v1` operation ids: `describe` (captions), `ask` (`{question, engine}`; the answer goes in the summary),
`quality`, `languages`, `synthetic`, `voice`, and `find` (the submitted audio is the clip; matches go in the summary
and a JSON report).

Contract wording: the synthetic hint everywhere reads "Possibly synthetic voice (score 0.91). Detectors are often
wrong on new voices, phone audio and noisy recordings, so treat this as a hint, not proof." Answers are labelled "AI
answer from the audio" (listen) or "AI answer from the analysis (transcript, speakers, events, emotion); it did not
hear the audio" (read).

## 4. Phase 0 (coordinator only)

1. `git switch -c understand/2026-12`. Add `praat-parselmouth==0.4.7` and `openai==3.74.1` to `api.in`, lock `api`
   and `dev` (`--exclude-newer 2026-12-22`) and install into `.venv`. If `openai` will not resolve, drop it (A uses
   `httpx`).
2. Fetch Olaf v4.1.2 into `.claude/tmp/olaf/` and check its sha256. Run `store`, then
   `query --fragmented --format json`, on two `samples/` files. Commit the output as
   `backend/tests/fixtures/olaf_query.json`, then delete the scratch.
3. Send `relay` heads-ups (GPU wave) to open_speakers and OpenTranscribe. Commit, then create the worktrees.

## 5. Lanes (one agent and worktree each; no file has two owners)

**Lane A, backend and ML (Opus).** Owns `backend/app/**`, `backend/alembic/**`, `backend/tests/**` and
`backend/openapi.json`. Checks: `ruff check`, `ruff format --check`, `mypy app` (strict on new modules),
`pytest -m "not (db or gpu)"`.

| Task | Work | Tests (written first, seen failing) |
| --- | --- | --- |
| A1 | config, enums, ORM models, revision `0002` | `db`: fresh upgrade; seeded `0001` upgrade keeps row counts; round trip; `alembic check`; single head (`migration-safety` skill) |
| A2 | schemas, routers, stub services (3.5); `openapi.json`. M1 = A1+A2, merged early | stale-OpenAPI test |
| A3 | protocols, runners, specs; per-process memory fraction | fake-runner units; per-runner `gpu`/`cpu` smoke (shape, range, offline load) |
| A4 | `voice.py`, `/excerpt`, `/measure`, `voice` step | 150 Hz harmonic tone → F0 within 2 Hz; scipy source-filter vowel (F1 700, F2 1200) within 10 %; > 30 s → 413 |
| A5 | `language` step, `plan_chunks`, transcription routing | smoothing, merge, split, single-language hint; `gpu`: English+German boundary within 1 s |
| A6 | `embed` step, windows repository (top-k, ranges), `query` task, both `/search` routes, `/v1/search` | range merge, query plan, timeout → 503 |
| A7 | `quality` step, `/quality`, the clean follow-up, `speech_mos` | window aggregation; clean queues child and parent |
| A8 | `matches.py` (fixture), `fingerprint`/`find_clip` handlers, lock, `rebuild`, `duplicate_count` | coverage classes, both directions, unknown ids dropped |
| A9 | `synthetic` step, speaker score | rows only above the threshold; the hint sentence in summaries |
| A10 | `caption`, `ask_audio` (Voxtral + context), `ask_text` (context only), `recording_questions`, `/ask/engines` | fake OpenAI-compatible server: ok, timeout, 401, unset → 409; budget marker; listen bounds |
| A11 | `/v1` operations, `app/cli/backfill.py` | old ids and fields unchanged |

**Lane B, images, manifest, compose (Sonnet).** Owns `backend/requirements/gpu.*`, `backend/Dockerfile*`,
`docker-compose*.yml`, `.env.example`, `models/**`, `scripts/**` (except `guards/`), `integrations/openwebui/**`
and `tests/shell/**`. Checks: `docker compose config -q`, shellcheck, shfmt, hadolint, `tests/shell/*.sh`, the tool
tests, `model_store.py --verify --quick` on a temporary store.

| Task | Work |
| --- | --- |
| B1 (first) | Add to `gpu.in`: `open_clip_torch==4.3.0`, `timm`, `tiktoken`, `speechbrain==1.1.2`, `distillmos==0.9.1`, `xls-r-sqa==0.1.0`, `audiobox_aesthetics==0.0.4` (+ `submitit`, `rich`), `mistral-common[audio]==1.13.1`. Compile `gpu.lock` and report any conflict at once. If open_clip fails, the coordinator switches 3.2 to `vector(512)` and the fallback before A1 merges |
| B2 | Add an `olaf` stage to `backend/Dockerfile`: the pinned release, sha256-checked (else build v4.1.2 from source per `docs/source/build.md`), installed at `/usr/local/bin/olaf`, with an `olaf_config.json` beside it whose `db_folder` is under `FINGERPRINT_DIR`. Run hadolint and the Trivy gate |
| B3 | Add `celery-query-worker`: `openaudio-gpu` image, `-Q query --pool solo --concurrency 1`, no GPU (torch on CPU), store `:ro`, offline env, healthcheck. It exists so `embed_text` never waits behind a 4 h GPU job. Add the 3.1 env and `extra_hosts`; run `docker compose config -q` for every overlay |
| B4 | Add manifest entries and `models/cards/<id>.md` (each card read at its pin): `speechbrain-lid-voxlingua107`; `clap2-large` (`open_clip_*` files and tokenizer); `audiobox-aesthetics` (`config.json`, `model.safetensors`); `dnsmos-p835` (folder layout, URL at `e14b0109`); `df-arena-1b`; `voxtral-mini-3b` (transformers shards and `tekken.json`, not `consolidated.safetensors`). Fallbacks, `status: fallback`, fetched only with `--only`: `clap2-small`, `deepfake-wav2vec2`, `gemma-4-e2b-it`. Add the new tasks to `TASKS` in `scripts/model_store.py`, with a test |
| B5 | Open WebUI tool: add `describe_audio`, `ask_audio`, `find_clip`, `search_audio`, with fake-server tests. `download-samples.py`: add a licensed synthetic clip and a second-language clip (Q4) |

**Lane C, UI (Sonnet).** Owns `frontend/src/**` and `frontend/e2e/**`; no new npm packages. Checks: `npm run check`,
`npm run lint`, `npm test` (design-rules scan included), `npm run build`.

| Task | Work |
| --- | --- |
| C1 | After M1, run `npm run gen:api`. Add `JOBS` entries to `lib/modelJobs.ts` (they feed About and Models), each icon a Lucide SVG in `iconRegistry.ts`: quality "Quality score" `gauge`; language "Language per segment" `languages`; audio_embedding "Search by description" `search`; captioning "Captions and questions" `message-square-text`; antispoof "Synthetic voice hint" `bot`; fingerprint "Duplicates and clip finding" `fingerprint-pattern`; voice "Voice measurements" `activity`. Add layer tokens `--layer-language`, `--layer-caption`, `--layer-synthetic` to `app.css` and `lanes.ts` |
| C2 | `Spectrogram.svelte`: a second WaveSurfer over `/excerpt` (current view or selection, ≤ 120 s) with `SpectrogramPlugin` (mel/linear `Segmented`, `frequencyMax` 8000, labels, `useWebWorker`). `PitchOverlay.svelte` draws F0 and F1-F3 from `/measure`; `lib/workbench/measure.ts` `hzToY(scale)` is unit-tested. A toggle button, no new hotkey |
| C3 | New tabs `measure`, `ask`, `find`, all fitting at 430 px with no second scrollbar. **Measure:** selection summary and per-speaker table, each value with one plain line of meaning. **Ask:** captions, question box, listen/read `Segmented` (read disabled with its reason), history, answer labels. **Find:** "find this selection", matches with jump links, duplicates |
| C4 | `/search` page (nav: Audio → Search) with a Describe/Clip `Segmented`; a clip upload goes to `find-clip`. Results group by recording; range chips play and link `/r/{id}?t=`. Hint: "Describe it like a caption: 'A dog barks near traffic.'" Workbench selection gets "Find similar" |
| C5 | Clean tab: `QualityCard` (before → after, with deltas). Library cards: MOS badge. Transcript: language chips. Speaker cards: synthetic chip with the hint wording. New lanes in `LabelLanes`. Settings: opt-in steps and read-engine status |
| C6 | e2e `spectrogram`, `search`, `ask`, `quality`, `matches`; extend `scrolling.spec.ts` and `screenshots.spec.ts` to the new tabs and page; skeleton, empty and error states on every list |

## 6. Verification wave (coordinator)

1. **Merge and build.** Merge `--no-ff`: M1 early, then B, A, C. Run `npm run gen:api` (drift goes back to the
   lane), `.venv/bin/pre-commit run --all-files` and the frontend checks. Build the images one at a time, each
   through Trivy.
2. **Database.** Take a `pg_dump -Fc` into `.claude/work/`. Restore it into the scratch database
   `openaudio_migtest` and run upgrade, downgrade, upgrade; per-table row counts must match. Drop the scratch
   database. Then upgrade the live one and run `pytest -m db` (includes the `vchordrq` plans).
3. **GPU.** Book over `relay` (revival 6.3), preferring the 12 GB card; otherwise use an A6000 with
   `GPU_MEMORY_LIMIT_GB=11`. With no grant, stop and report "pending: GPU grant".
4. **Models.** Run `download-models.sh --verify`, fetch the new required ids and regenerate the cards. No log may
   contain a download line.
5. **Run.** `pytest -m "gpu or e2e" --timeout=900` in the GPU worker, the rows below, Playwright at 1440 and 430 px
   on `DISPLAY=:11`, then the backfill, checking its job counts.

| Feature | Acceptance |
| --- | --- |
| Spectrogram, measures | A 5 s selection renders a non-blank canvas with frequency labels, and the F0 overlay sits on the visible harmonic. The tone and vowel checks pass via `/measure`. Both speakers of the two-speaker sample get `voice_stats` |
| Search | In a fixture of dog, car horn, cat and speech, "A dog barks." puts a range overlapping the true dog time in the top 3, and the horn query does the same. `similar` from the dog range ranks other dog audio first, excluding itself. EXPLAIN uses `vchordrq`. p95 under 2 s with the worker warm |
| Quality | Speech with café noise at 5 dB SNR scores a lower MOS than the clean speech. After Clean, the child's MOS beats the parent's by at least 0.3, and the UI shows both with the delta. All four aesthetics axes are in range |
| Ask, captions | Listen: the caption names speech and its topic, and "How many people speak?" on the two-speaker sample answers two. Read with the URL set: the answer uses only the analysis and says when a sound is missing from it. URL unset: the UI gives the reason and `/v1 ask` returns 409 |
| Duplicates, clips | A 128k MP3 re-encode trimmed by 1 s is flagged `duplicate` with the offset within 0.1 s. A 10 s excerpt from minute 3 of a 5 min fixture, at 10 dB SNR, is found within 0.5 s. Unrelated samples give no match |
| Synthetic hint | The licensed synthetic clip scores above every real sample; at least 2 of 3 real samples stay under the threshold; the hint sentence appears everywhere |
| Language | English+German gives 2 spans with the boundary within 1 s. German goes to Parakeet as `de`; Thai (`udhr_th.wav`) goes to Whisper. Single-language WER changes by no more than 1 point |
| VRAM | Each new runner's peak `max_memory_allocated` stays within its `vram_gb`. The full chain plus caption runs on 11 GB with no OOM. The measurements go into the cards |
| Regression | The revival rows for ingest, diarization, transcription, clean, export and `/v1` pass; the old ids are unchanged |

**Close out.** Reds go back to the owning lane. The coordinator updates the README (screenshots), CLAUDE.md
(models, `query` queue, env), the CHANGELOG and the cards from the measured figures. Then: release the GPU,
notify OpenTranscribe, clean up worktrees, branches and `.claude/tmp`, and send the one-line report.

## 7. VRAM plan for a 12 GB card (`GPU_MEMORY_LIMIT_GB=11`)

One GPU worker runs at concurrency 1, and the registry evicts least-recently-used idle models to stay under
budget. The peak is therefore the largest single model plus its activations.

Declared `vram_gb`:

- ≤ 1: LID 0.5, CED 1.0, aesthetics 1.0.
- 2 to 3.5: diarization 2.0, emotion 2.0, CLAP2-L 2.0, DF Arena 3.0 (bf16, which must match fp32 within 0.02),
  Parakeet 3.0, SAM small 3.5.
- 5: Whisper turbo, SAM base.
- 10.5, alone: Voxtral bf16, 9.5 per the card plus about 0.8 GB of KV cache for 600 s (≈ 17.8 audio tokens/s).

Voxtral evicts every other model, so `ASK_MAX_AUDIO_S` is 600, and `caption` runs last and is opt-in. The Gemma
fallback needs about 10.3 GB; if it does not fit, only the read engine is left as a fallback. Distill-MOS, DNSMOS,
Parselmouth, Olaf and the query worker's CLAP2 text tower use no VRAM; the text tower uses about 1.4 GB of RAM.

## 8. Open questions (default taken if no answer)

| # | Question | Default |
| --- | --- | --- |
| 1 | DF Arena (like SAM) is non-commercial | Home, non-commercial use, enabled. The Apache fallback covers anything else |
| 2 | Where Glimmer runs | The owner sets `TEXT_LLM_URL`; the host-gateway alias reaches a vLLM on the host. Off until set |
| 3 | `audio_windows` grows by about 2,900 rows per 4 h recording | Default index options; re-index with `lists`/`probes` after 100k rows |
| 4 | A licensed synthetic-speech sample | B finds a CC-licensed TTS clip. If there is none, only real samples and the wording are checked |
| 5 | Olaf's README cites patents US7627477 and US6990453 | Enabled for personal use; the owner checks before any commercial use |
| 6 | Automatic steps | Fingerprint always. Quality and embed by default. Language when transcribing with no language set. Voice, synthetic and caption opt-in |

## 9. Sources read (2026-12-21; requests carried no personal or project details)

Hugging Face cards and the Hub API at the section 2 pins (CLAP2-L, Voxtral Mini, Gemma 4 E2B, DF Arena README and
LICENSE, the garystafford detector, SpeechBrain VoxLingua107, Audiobox Aesthetics, larger_clap_general). Rejected:
MOSS-Audio-4B (needs its own torch 2.9) and d1-Omni-2B (writes no captions). GitHub: open_clip v4.3.0 `audio/`;
transformers v5.27.1 (`voxtral`, `gemma4`, `clap`, `whisper.detect_language`, no `clap2`); Olaf v4.1.2 (README,
`cli.md`, `configuration.md`, assets); Distill-MOS; DNSMOS; audiobox-aesthetics. PyPI JSON for every pin. Docs:
Debian sources, vchord indexing, the vLLM OpenAI-compatible server, Alembic `autocommit_block`, Celery
`ignore_result`, PyTorch `set_per_process_memory_fraction`.

## Changes made while testing (2026-12-21)

- The garystafford detector was dropped: it scored real speech higher than the synthetic sample. DF Arena has no
  fallback.
- DNSMOS was dropped from the manifest; no runner loads it.
- Same-language spans now join across pauses up to 5 s (planned 0.5 s split real speech at every phrase).
