---
sidebar_position: 3
---

# API contract and types

The API contract is generated from the code and committed as `backend/openapi.json`. The module
`app/cli/export_openapi.py` exports it.

The web app's types are generated from that file:

```bash
cd frontend
npm run gen:api
```

The output is `frontend/src/lib/api/types.ts`. CI fails when it differs from the contract.

The [route table](../api-reference/routes.md) of this site is generated from the same file. From the repository
root:

```bash
.venv/bin/python scripts/docs_reference.py
```

The same command writes the [model table](../models/overview.md) from `models/manifest.yaml`. Commit the result.
The `docs-reference-current` commit hook, which CI also runs, fails when a committed page is out of date.
