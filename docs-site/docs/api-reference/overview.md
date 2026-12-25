---
sidebar_position: 1
---

# API overview

OpenAudio has two HTTP APIs on the same server:

| Prefix | For | Authentication |
| --- | --- | --- |
| `/api/v1` | The web app | None |
| `/v1` | Chat tools and scripts | Bearer token when `API_TOKEN` is set |

The API is on port 5474. The web app on port 5473 forwards `/api`, `/v1` and `/health` to it. A running server
has interactive documentation at `http://localhost:5474/docs`. The contract is committed as
[`backend/openapi.json`](https://github.com/davidamacey/OpenAudio/blob/main/backend/openapi.json).

[Route table](./routes.md) lists every route.

`/api/v1` has no accounts. Anyone who can reach it can read and delete everything. See
[Security](../installation/security.md).

## Errors

An error is a JSON object with `detail` and `code`.

| Status | Codes | Meaning |
| --- | --- | --- |
| 400 | `invalid`, `bad_request`, `bad_cursor` | The request is wrong. |
| 401 | `unauthorized` | `/v1` needs a valid token. |
| 404 | `not_found` | No such object. |
| 409 | `conflict`, `not_ready` | The object or a model is not ready. |
| 413 | `too_large` | Over `MAX_UPLOAD_MB`. |
| 422 | `validation_error` | A field failed validation. Unknown fields are refused. |
| 503 | `busy`, `unavailable`, `query_unavailable` | Try again. `busy` sends `Retry-After`. |

## Paging

Lists answer `{"items": [...], "next_cursor": ...}`. Pass `next_cursor` back as `cursor` for the next page. A
cursor is opaque: do not parse or build it. `limit` is 1 to 200. If the row a cursor points at was deleted, the
API answers `bad_cursor`: start again from the first page.

## Long work: jobs

Work such as analysis, cleaning and export answers `202` with a job. Poll
`GET /api/v1/jobs/{job_id}` until its status is `succeeded`, `failed` or `cancelled`. See
[Jobs and batches](../user-guide/jobs.md).

## The tool API

`/v1` does one operation on one file in one call.

| Route | What it does |
| --- | --- |
| `GET /v1/operations` | The operations, their parameters and whether each is ready. |
| `POST /v1/jobs` | Start an operation. |
| `GET /v1/jobs/{job_id}` | Status, summary and outputs. |
| `GET /v1/outputs/{output_id}` | Download a result file. |
| `GET /v1/search` | Search by description. `q` and `limit` (1 to 50, default 10). |
| `GET /v1/status` | Load state of every model. |

Operations: `clean`, `separate`, `diarize`, `transcribe`, `tag`, `emotion`, `label`, `trim`, `split`, `redact`,
`export`, `describe`, `ask`, `quality`, `sound_quality`, `languages`, `voice` and `find`.

`POST /v1/jobs` takes either:

- JSON with `operation`, `params`, `wait_s` and exactly one of `source_url` or `recording_id`; or
- a multipart form with `file`, `operation`, `params` (a JSON string) and `wait_s`.

It answers `202` with a `job_id` and a `poll` address. With `wait_s`, up to `TOOL_MAX_WAIT_S`, it answers `200`
with the finished job when it is done in time.

Clean a file and wait for the result:

```bash
curl -X POST http://localhost:5474/v1/jobs \
  -H "Authorization: Bearer $API_TOKEN" \
  -F operation=clean \
  -F wait_s=60 \
  -F file=@recording.wav
```

Setup generates `API_TOKEN`; it is in `.env`. Leave out the header only when `API_TOKEN` is empty.

A finished job has a `summary` in plain sentences, the recording with a link built from `PUBLIC_BASE_URL`, and
`outputs` with a download address each.

| Status | Code | When |
| --- | --- | --- |
| 404 | `unknown_operation` | The operation does not exist. |
| 409 | `not_ready` | A model is missing, or the file is still being ingested. |
| 400 | `bad_params` | The parameters are wrong. |
| 415 | `unsupported_media_type` | The body is neither `application/json` nor `multipart/form-data`. |

A `source_url` must be a public address.
