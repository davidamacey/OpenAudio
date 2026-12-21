#!/bin/bash
# setup-openaudio.sh --env-only on a copy of the project: no Docker daemon, no network, no prompts.
set -euo pipefail
# shellcheck source=tests/shell/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
# shellcheck source=scripts/common.sh
source "$ROOT/scripts/common.sh"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export DOCKER_LOG="$tmp/docker.log"
fake_docker "$tmp/bin"
project="$tmp/project"
project_copy "$project"

run_setup() {
    env -u MODEL_STORE_DIR -u HF_TOKEN -u COMPOSE_FILE -u POSTGRES_PASSWORD -u REDIS_PASSWORD "$@" \
        bash "$project/setup-openaudio.sh" --yes --env-only 2> "$tmp/err" < /dev/null
}

run_setup MODEL_STORE_DIR="$tmp/store" GPU_DEVICE_ID=2 OPENTRANSCRIBE_URL=http://transcribe:8080
env_file="$project/.env"
password="$(get_env_value POSTGRES_PASSWORD "$env_file")"
check "a database password is generated" 48 "${#password}"
check "no placeholder is left" "" "$(grep CHANGE_ME "$env_file" || true)"
check "settings from the environment are written" "$tmp/store" "$(get_env_value MODEL_STORE_DIR "$env_file")"
check "the GPU is written" 2 "$(get_env_value GPU_DEVICE_ID "$env_file")"
check "optional settings can be set too" "http://transcribe:8080" \
    "$(get_env_value OPENTRANSCRIBE_URL "$env_file")"
check "the model store is created" yes "$([[ -d "$tmp/store" ]] && echo yes)"
check "a clone keeps the development compose files" "docker-compose.yml:docker-compose.override.yml" \
    "$(get_env_value COMPOSE_FILE "$env_file")"

echo "MINIO_ROOT_PASSWORD=old-value" >> "$env_file"
run_setup
check "a second run keeps the password" "$password" "$(get_env_value POSTGRES_PASSWORD "$env_file")"
check "a second run keeps the model store" "$tmp/store" "$(get_env_value MODEL_STORE_DIR "$env_file")"
check_contains "a variable nothing reads is reported" "MINIO_ROOT_PASSWORD" "$(cat "$tmp/err")"
check "its value is not printed" "" "$(grep -F 'old-value' "$tmp/err" || true)"
check "a known optional setting is not reported" "" "$(grep -F 'OPENTRANSCRIBE_URL' "$tmp/err" || true)"
finish
