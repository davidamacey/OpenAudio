#!/bin/bash
# build-push.sh against a fake docker and a fake trivy: nothing is pushed unless every image passes.
set -euo pipefail
# shellcheck source=tests/shell/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export DOCKER_LOG="$tmp/docker.log"
fake_docker "$tmp/bin"
cat > "$tmp/bin/trivy" << 'FAKE'
#!/bin/bash
[[ -z "${TRIVY_FAIL_ON:-}" || "$*" != *"$TRIVY_FAIL_ON"* ]]
FAKE
chmod +x "$tmp/bin/trivy"

run() {
    : > "$DOCKER_LOG"
    status=0
    "$ROOT/scripts/build-push.sh" --version=9.9 "$@" > "$tmp/out" 2>&1 || status=$?
}

run
check "a clean run succeeds" 0 "$status"
check "four images are built" 4 "$(grep -c '^build ' "$DOCKER_LOG")"
check "version and latest of each are pushed" 8 "$(grep -c '^push ' "$DOCKER_LOG")"

TRIVY_FAIL_ON=openaudio-frontend run
check "a failed scan fails the run" 1 "$status"
check "and nothing is pushed" 0 "$(grep -c '^push ' "$DOCKER_LOG" || true)"

run --no-push --only postgres
check "--only builds one image" 1 "$(grep -c '^build ' "$DOCKER_LOG")"
check "--no-push pushes nothing" 0 "$(grep -c '^push ' "$DOCKER_LOG" || true)"
check "and moves no latest, which an instance here may run" "" "$(grep ':latest' "$DOCKER_LOG" || true)"

run --only nope
check "an unknown image is refused" 1 "$status"
check "before anything is built" 0 "$(grep -c '^build ' "$DOCKER_LOG" || true)"
finish
