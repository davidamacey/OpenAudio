# OpenAudio documentation site

[Docusaurus](https://docusaurus.io/) site, published to <https://davidamacey.github.io/OpenAudio/>.

```bash
npm ci
npm start        # local preview
npm run build    # fails on a broken link or anchor
npm run typecheck
```

`site.config.ts` holds the site identity, `src/data/` the landing page content, `docs/` the pages and
`static/img/` the images. The rest is the framework shared with the sibling projects.

`docs/api-reference/routes.md` and `docs/models/overview.md` are written by `scripts/gen-reference.mjs` from
`backend/openapi.json` and `models/manifest.yaml`. The script runs before `npm start` and `npm run build`; commit
its output.

Screenshots must come from an instance that holds test samples only.
