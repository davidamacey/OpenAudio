/**
 * Copy ffmpeg-core WASM files from node_modules to static/ffmpeg/.
 *
 * Runs as a postinstall hook so the static files always match the
 * installed @ffmpeg/core package version.
 */

import { copyFileSync, mkdirSync, existsSync } from "fs";
import { join, dirname } from "path";
import { fileURLToPath } from "url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = join(__dirname, "..");

const src = join(root, "node_modules", "@ffmpeg", "core", "dist", "esm");
const dest = join(root, "static", "ffmpeg");

const files = ["ffmpeg-core.js", "ffmpeg-core.wasm"];

mkdirSync(dest, { recursive: true });

for (const file of files) {
  const from = join(src, file);
  const to = join(dest, file);

  if (!existsSync(from)) {
    console.warn(`[copy-ffmpeg] Warning: ${from} not found, skipping`);
    continue;
  }

  copyFileSync(from, to);
  console.log(`[copy-ffmpeg] ${file} copied to static/ffmpeg/`);
}
