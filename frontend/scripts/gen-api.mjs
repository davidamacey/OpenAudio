// Types only, from the contract the backend generates: `npm run gen:api`.
// `OPENAPI_FILE` points at another copy. https://heyapi.dev/openapi-ts/plugins/typescript
import { createClient } from '@hey-api/openapi-ts';
import { mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { format, resolveConfig } from 'prettier';

const input = resolve(process.env.OPENAPI_FILE ?? '../backend/openapi.json');
const target = resolve('src/lib/api/types.ts');
const out = await mkdtemp(join(tmpdir(), 'openaudio-api-'));
try {
  await createClient({
    input,
    output: { path: out, tsConfigPath: null },
    plugins: ['@hey-api/typescript'],
    // The app calls the API through its own modules, so only the schemas are wanted.
    // https://heyapi.dev/openapi-ts/configuration/parser#filters
    parser: { filters: { operations: { exclude: ['/.*/'] }, orphans: true } },
  });
  // The doc comments repeat the field names and triple the file.
  const source = await readFile(join(out, 'types.gen.ts'), 'utf8');
  const bare = source.replace(/^[ \t]*\/\*\*[\s\S]*?\*\/\n/gm, '');
  const config = await resolveConfig(target);
  await writeFile(target, await format(bare, { ...config, filepath: target }));
} finally {
  await rm(out, { recursive: true, force: true });
}
