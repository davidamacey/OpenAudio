#!/bin/bash
# Fill and check the model store (MODEL_STORE_DIR) from models/manifest.yaml. It is the only writer of the
# store. The work is done by scripts/model_store.py in a container of the GPU image (without a GPU).
#
# Usage: ./scripts/download-models.sh [options]
#   (none)          download what is missing or damaged, then write the model cards. Entries marked
#                   on_demand (large fallbacks) are fetched and verified only when named with --only
#   --only ID       limit to one manifest entry (repeatable)
#   --verify        check the store against the manifest, offline; changes nothing
#   --quick         with --verify: compare sizes only, skip the checksums
#   --cards         only rewrite cards/ and MODEL_CARD.md in the store, offline
#   --list-extra    list files of the store that the manifest does not name; deletes nothing
#
# Gated models need HF_TOKEN in .env (or the environment) and their licences accepted on huggingface.co.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
# shellcheck source=scripts/common.sh
source scripts/common.sh

if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
    sed -n '2,15p' scripts/download-models.sh
    exit 0
fi

require_docker
[[ -f .env ]] || die "no .env here; run ./setup-openaudio.sh first"

# Which compose files apply (dev build or published images) is COMPOSE_FILE in .env; compose reads it.
image="$(docker compose --profile tools config --images model-downloader)"
if ! docker image inspect "$image" > /dev/null 2>&1; then
    log_info "Getting the GPU image $image"
    docker compose build celery-gpu-worker
    docker image inspect "$image" > /dev/null 2>&1 || docker compose pull celery-gpu-worker
fi

# HF_TOKEN reaches the container through the compose file, never on a command line.
exec docker compose --profile tools run --rm --no-deps model-downloader "$@"
