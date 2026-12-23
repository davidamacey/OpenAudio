#!/bin/bash
# setup-openaudio.sh on a copy of the project, and as the one-liner from a file:// base: a fake docker, no
# network, no prompts.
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
# This machine's names, as setup reads them for ALLOWED_HOSTS.
cat > "$tmp/bin/hostname" << 'FAKE'
#!/bin/bash
if [[ "${1:-}" == -f ]]; then echo box.lan; else echo box; fi
FAKE
chmod +x "$tmp/bin/hostname"

# Nothing of the developer's own settings reaches the runs.
unset MODEL_STORE_DIR HF_TOKEN COMPOSE_FILE COMPOSE_PROJECT_NAME POSTGRES_PASSWORD REDIS_PASSWORD \
    IMAGE_TAG OPENAUDIO_DIR OPENAUDIO_RAW_BASE

run_setup() {
    env "$@" bash "$project/setup-openaudio.sh" --yes --env-only 2> "$tmp/err" < /dev/null
}

# setup [VAR=VALUE...] -- [OPTIONS...]: a run in the clone; sets $status and $output.
setup() {
    local vars=()
    while [[ "$1" != -- ]]; do
        vars+=("$1")
        shift
    done
    shift
    : > "$DOCKER_LOG"
    status=0
    output="$(env "${vars[@]}" bash "$project/setup-openaudio.sh" --yes "$@" 2>&1 < /dev/null)" || status=$?
}

compose_files() {
    get_env_value COMPOSE_FILE "${1:-$env_file}"
}

prod="docker-compose.yml:docker-compose.prod.yml"
dev="docker-compose.yml:docker-compose.override.yml"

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
check "a clone uses the published images" "$prod" "$(compose_files)"
version="$(< "$ROOT/VERSION")"
check "the installer's version is VERSION" "OPENAUDIO_VERSION=$version" \
    "$(grep -m1 '^OPENAUDIO_VERSION=' "$ROOT/setup-openaudio.sh" | tr -d '"')"
check "a new .env uses the images of that version" "$version" "$(get_env_value IMAGE_TAG "$env_file")"
token="$(get_env_value API_TOKEN "$env_file")"
check "an API token is generated" 48 "${#token}"
check_contains "and setup says where it goes in Open WebUI" "api_key" "$(cat "$tmp/err")"
check "the token itself is not printed" "" "$(grep -F "$token" "$tmp/err" || true)"
check "the machine's names are allowed hosts" "box,box.lan" "$(get_env_value ALLOWED_HOSTS "$env_file")"

echo "RETIRED_SETTING=old-value" >> "$env_file"
run_setup
check "a second run keeps the password" "$password" "$(get_env_value POSTGRES_PASSWORD "$env_file")"
check "a second run keeps the model store" "$tmp/store" "$(get_env_value MODEL_STORE_DIR "$env_file")"
check_contains "a variable nothing reads is reported" "RETIRED_SETTING" "$(cat "$tmp/err")"
check "its value is not printed" "" "$(grep -F 'old-value' "$tmp/err" || true)"
check "a known optional setting is not reported" "" "$(grep -F 'OPENTRANSCRIBE_URL' "$tmp/err" || true)"
check "a second run keeps the API token" "$token" "$(get_env_value API_TOKEN "$env_file")"
set_env_value IMAGE_TAG latest "$env_file"
run_setup
check "a run moves IMAGE_TAG to the version of these files" "$version" "$(get_env_value IMAGE_TAG "$env_file")"
check_contains "and says so" "IMAGE_TAG" "$(cat "$tmp/err")"
run_setup IMAGE_TAG=9.9.9
check "an IMAGE_TAG given in the environment wins" "9.9.9" "$(get_env_value IMAGE_TAG "$env_file")"
run_setup
check "until the next run" "$version" "$(get_env_value IMAGE_TAG "$env_file")"
set_env_value ALLOWED_HOSTS "audio.example.org" "$env_file"
set_env_value API_TOKEN "" "$env_file"
run_setup
check "a chosen ALLOWED_HOSTS is kept" "audio.example.org" "$(get_env_value ALLOWED_HOSTS "$env_file")"
check "an empty API token is filled" 48 "$(get_env_value API_TOKEN "$env_file" | tr -d '\n' | wc -c)"
set_env_value ALLOWED_HOSTS "" "$env_file"
run_setup
check "an empty ALLOWED_HOSTS is filled" "box,box.lan" "$(get_env_value ALLOWED_HOSTS "$env_file")"

# The modes.
setup -- --env-only --dev
check "--dev chooses the development overlay" "$dev" "$(compose_files)"
setup -- --env-only
check "a run without a mode keeps the chosen one" "$dev" "$(compose_files)"
setup -- --env-only --build
check "--build builds from the checkout" "docker-compose.yml" "$(compose_files)"
set_env_value COMPOSE_FILE "$dev:docker-compose.openwebui.yml" "$env_file"
setup -- --env-only --build
check "a mode change keeps the Open WebUI overlay" "docker-compose.yml:docker-compose.openwebui.yml" \
    "$(compose_files)"
setup -- --env-only --dev --build
check "--dev and --build together are refused" 1 "$status"
rm -f "$env_file"
setup -- --env-only --build
check "--build on a new .env" "docker-compose.yml" "$(compose_files)"
rm -f "$env_file"
setup -- --env-only --dev
check "--dev on a new .env" "$dev" "$(compose_files)"

# A second instance.
rm -f "$env_file"
setup COMPOSE_PROJECT_NAME=second -- --env-only
check "the instance name is written" second "$(get_env_value COMPOSE_PROJECT_NAME "$env_file")"

# Images: only the missing ones are pulled, so an image that is present is never replaced.
rm -f "$env_file"
export MODEL_STORE_DIR="$tmp/store"
export DOCKER_IMAGES="repo/backend:latest repo/gpu:latest repo/backend:latest repo/redis:8"
setup DOCKER_MISSING="repo/gpu:latest repo/redis:8" -- --no-models
check "setup succeeds" 0 "$status"
check "only missing images are pulled" "pull repo/gpu:latest|pull repo/redis:8" \
    "$(grep '^pull ' "$DOCKER_LOG" | sort | paste -sd'|')"
check "compose pull is not used (it refreshes present latest tags)" 0 "$(grep -c '^compose pull' "$DOCKER_LOG" || true)"
check "--no-models downloads nothing" 0 "$(grep -c 'model-downloader' "$DOCKER_LOG" || true)"

setup DOCKER_MISSING="repo/gpu:latest repo/redis:8" DOCKER_PULL_FAIL="repo/gpu:latest" -- --no-models
check "a failed pull fails setup" 1 "$status"
check_contains "it names the image" "repo/gpu:latest" "$output"
check_contains "and offers --build" "./setup-openaudio.sh --build" "$output"
check "the other images are still pulled" 1 "$(grep -c '^pull repo/redis:8' "$DOCKER_LOG" || true)"

setup DOCKER_RUN_FAIL=1 --
check "a failed model download does not stop setup" 0 "$status"
check_contains "and says how to retry" "./openaudio.sh models" "$output"
check_contains "and ends with the next step" "./openaudio.sh start" "$output"

setup -- --build --no-models
check "--build builds" 1 "$(grep -c '^compose build' "$DOCKER_LOG" || true)"
check "and pulls nothing by hand" 0 "$(grep -c '^pull ' "$DOCKER_LOG" || true)"
unset MODEL_STORE_DIR DOCKER_IMAGES

# The one-liner: the script arrives on stdin and fetches the files from OPENAUDIO_RAW_BASE. It runs from
# inside another clone, which it must leave alone, and with a HOME of its own.
# piped [ARGS...]: bash reads the installer from stdin; sets $status and $output.
piped() {
    status=0
    output="$(cd "$project" && HOME="$tmp/home" OPENAUDIO_RAW_BASE="file://$ROOT" OPENAUDIO_DIR="$tmp/install" \
        bash -s -- "$@" 2>&1 < "$ROOT/setup-openaudio.sh")" || status=$?
}
one_liner() {
    piped --yes --env-only "$@"
}
rm -f "$env_file"

one_liner --dev
check "the one-liner refuses --dev: it has no source" 1 "$status"
check "before anything is downloaded" no "$([[ -e "$tmp/install/docker-compose.yml" ]] && echo yes || echo no)"
one_liner --build
check "the one-liner refuses --build" 1 "$status"
one_liner
check "the one-liner succeeds from a file:// base" 0 "$status"
check "it leaves the folder it was run from alone" no "$([[ -e "$env_file" ]] && echo yes || echo no)"
check "it uses the published images" "$prod" "$(compose_files "$tmp/install/.env")"
check "it fetches the management script" yes "$([[ -x "$tmp/install/openaudio.sh" ]] && echo yes)"
check "and the setup script, to change settings later" yes \
    "$([[ -x "$tmp/install/setup-openaudio.sh" ]] && echo yes)"
check "and every model card" "$(grep -c '^  - id:' "$ROOT/models/manifest.yaml")" \
    "$(find "$tmp/install/models/cards" -name '*.md' | wc -l)"
status=0
output="$(bash "$tmp/install/setup-openaudio.sh" --yes --env-only --build 2>&1 < /dev/null)" || status=$?
check "the installed copy refuses --build too" 1 "$status"

check "the one-liner pins the images of its version" "$version" "$(get_env_value IMAGE_TAG "$tmp/install/.env")"

# Without OPENAUDIO_RAW_BASE the files come from the release tag, never from a branch.
mkdir -p "$tmp/offline"
cat > "$tmp/offline/curl" << 'FAKE'
#!/bin/bash
printf '%s\n' "${@: -1}" >> "$CURL_LOG"
exit 22
FAKE
chmod +x "$tmp/offline/curl"
status=0
(cd "$project" && CURL_LOG="$tmp/curl.log" PATH="$tmp/offline:$PATH" HOME="$tmp/home" \
    OPENAUDIO_DIR="$tmp/install2" bash -s -- --yes --env-only < "$ROOT/setup-openaudio.sh" > /dev/null 2>&1) \
    || status=$?
check "an offline install fails" 1 "$status"
check "the files are fetched from the tag" \
    "https://raw.githubusercontent.com/davidamacey/OpenAudio/v$version/scripts/common.sh" "$(head -n 1 "$tmp/curl.log")"

# Every documented one-liner names the same tag.
urls="$(cd "$ROOT" && grep -rhoE 'raw\.githubusercontent\.com/davidamacey/OpenAudio/[^/ ]+/' README.md docs-site/docs | sort -u)"
check "the documented installer URLs name the tag" \
    "raw.githubusercontent.com/davidamacey/OpenAudio/v$version/" "$urls"

piped --help
check "--help works from the one-liner" 0 "$status"
check_contains "and describes --build" "--build" "$output"
finish
