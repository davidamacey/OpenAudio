#!/bin/bash
# openaudio.sh against a fake docker: what it removes, and what counts as healthy.
set -euo pipefail
# shellcheck source=tests/shell/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export DOCKER_LOG="$tmp/docker.log"
fake_docker "$tmp/bin"
project="$tmp/project"
project_copy "$project"
cp "$project/.env.example" "$project/.env"

run() {
    : > "$DOCKER_LOG"
    status=0
    output="$(ASSUME_YES=true "$project/openaudio.sh" "$@" 2>&1 < /dev/null)" || status=$?
}

run clean
check "clean removes only this project's containers and images" 2 \
    "$(grep -c 'prune -f --filter label=com.docker.compose.project=openaudio' "$DOCKER_LOG")"
check "clean prunes nothing else" 2 "$(grep -c prune "$DOCKER_LOG")"

run purge
check "purge removes exactly the named volumes" \
    "openaudio_pg18_data openaudio_media openaudio_redis8_data" \
    "$(awk '$1 == "volume" && $2 == "rm" { print $3 }' "$DOCKER_LOG" | paste -sd' ')"

export DOCKER_PS="postgres running healthy
redis running healthy
backend running healthy
celery-cpu-worker running healthy
celery-gpu-worker running healthy
celery-query-worker running healthy
celery-beat running healthy
flower running healthy
frontend running healthy"
run health
check "health succeeds when every service is healthy" 0 "$status"

export DOCKER_PS="${DOCKER_PS/redis running healthy/redis running unhealthy}"
run health
check "health fails on an unhealthy service" 1 "$status"
check_contains "and names it" "redis: running unhealthy" "$output"

export DOCKER_PS="${DOCKER_PS/redis running unhealthy/redis running healthy}"
export DOCKER_PS="${DOCKER_PS/celery-query-worker running healthy/}"
run health
check "health fails without the query worker" 1 "$status"
check_contains "and names it" "celery-query-worker: not created" "$output"

export DOCKER_PS="postgres running healthy"
run health
check "health fails on a service that does not exist" 1 "$status"

run no-such-command
check "an unknown command fails" 1 "$status"
finish
