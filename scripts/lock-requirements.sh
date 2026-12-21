#!/bin/bash
# Regenerate backend/requirements/*.lock from the matching .in files (resolve only, installs nothing).
# The images install the locks with `--no-deps`, so a lock is the whole environment.
# Releases newer than CUTOFF are ignored; versions already in a lock are kept unless --upgrade is given.
# Usage: scripts/lock-requirements.sh [--upgrade]
# Docs: https://docs.astral.sh/uv/pip/compile/ and https://docs.astral.sh/uv/guides/integration/pytorch/
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../backend/requirements"

CUTOFF=2026-12-21
# The PyTorch index the GPU image installs from; must match Dockerfile.gpu.
TORCH_BACKEND=cu130

upgrade=()
[[ "${1:-}" != "--upgrade" ]] || upgrade=(--upgrade)

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

common=(
    --python-version 3.13
    --python-platform x86_64-manylinux_2_39
    --exclude-newer "$CUTOFF"
    --custom-compile-command scripts/lock-requirements.sh
    --no-annotate
    --quiet
    "${upgrade[@]}"
)

# GPU overrides: the pinned git URLs replace the unpinned ones sam-audio declares; laion-clap declares
# numpy<2 and descript-audiotools protobuf<3.20, both older than what the rest of the stack needs.
# setuptools 81 dropped pkg_resources, which older audio packages still import.
grep ' @ git+' gpu.in > "$tmp/overrides"
printf 'numpy>=2.5,<2.6\nprotobuf>=6.33\nsetuptools<81\n' >> "$tmp/overrides"
# Training and evaluation tools of perception_models that inference never imports, xformers (not used,
# plan 3.6), and audiobox_aesthetics (declared by sam-audio, imported nowhere in it).
printf '%s\n' audiobox-aesthetics datatrove decord lm-eval opencv-python pycocoevalcap rouge-score \
    viztracer xformers > "$tmp/excludes"

for name in api dev; do
    echo "== $name"
    uv pip compile "$name.in" "${common[@]}" --output-file "$name.lock"
done

for name in gpu gpu-dev; do
    echo "== $name"
    uv pip compile "$name.in" "${common[@]}" --torch-backend "$TORCH_BACKEND" \
        --overrides "$tmp/overrides" --excludes "$tmp/excludes" --output-file "$name.lock"
done
