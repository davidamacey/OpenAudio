---
sidebar_position: 2
---

# Testing

Tests are grouped in tiers. [`scripts/guards/tiers.toml`](https://github.com/davidamacey/OpenAudio/blob/main/scripts/guards/tiers.toml)
lists every tier, its command and its files.

## Without a running stack

Unit tests, as CI runs them, from the repository root:

```bash
.venv/bin/pytest -m 'not (db or gpu or e2e)' backend/tests tests/scripts integrations/openwebui/tests
```

Shell tests:

```bash
for t in tests/shell/test_*.sh; do timeout 300 "$t"; done
```

Frontend:

```bash
cd frontend
npm run check
npm run lint
npm test
npm run build
```

## With a stack

These run in a one-off development container beside the running stack, whatever mode it is in:

```bash
export COMPOSE_FILE=docker-compose.yml:docker-compose.override.yml
docker compose run --rm --no-deps backend pytest -m db --timeout=300
docker compose run --rm --no-deps -e OPENAUDIO_E2E_URL=http://backend:8080 backend pytest -m e2e --timeout=900
docker compose run --rm --no-deps celery-gpu-worker pytest -m gpu --timeout=900
```

| Tier | Needs |
| --- | --- |
| Database (`db`) | PostgreSQL. It uses the `openaudio_test` database and refuses any other name. |
| End to end (`e2e`) | A running stack |
| GPU (`gpu`) | A free GPU |

Browser tests run against a running app:

```bash
cd frontend
BASE_URL=http://localhost:5473 npm run test:e2e
```

## Hooks

```bash
.venv/bin/pre-commit run --all-files
.venv/bin/pre-commit run --all-files --hook-stage pre-push
```

Run both before a merge. They format, lint and type check, scan for secrets and run the repository's guards,
including a check that the Markdown names only links and routes that exist.
