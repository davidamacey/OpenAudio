---
sidebar_position: 1
---

# Development setup

From a clone, this builds the development images (with the test tools), mounts the sources and reloads on change:

```bash
./setup-openaudio.sh --dev
./openaudio.sh start
```

On an existing installation `--dev` and `--build` change the mode in `.env`. For the published images again, set
`COMPOSE_FILE` as `.env.example` has it.

In development mode the API reloads on change and the web app runs the Vite dev server, on the port of
`FRONTEND_PORT`.

## Host tools

Unit tests and hooks run from a virtual environment at `.venv` in the repository root. Install the locked
development requirements, as CI does:

```bash
uv venv .venv
uv pip install --python .venv/bin/python --no-deps -r backend/requirements/dev.lock
```

The frontend uses `npm`:

```bash
cd frontend
npm ci
```

## Dependencies

Edit the `.in` files in `backend/requirements/`, then lock:

```bash
scripts/lock-requirements.sh
```

The images install the lock files with `--no-deps`, so a lock is the whole environment.

## Layout and rules

[`CLAUDE.md`](https://github.com/davidamacey/OpenAudio/blob/main/CLAUDE.md) has the commands and the layout.
The [architecture page](../architecture/overview.md) explains the parts.

## This documentation site

The site is in `docs-site/` (Docusaurus).

```bash
cd docs-site
npm ci
npm start
```

`npm run build` fails on a broken link or anchor.
