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
    IMAGE_TAG OPENAUDIO_DIR OPENAUDIO_RAW_BASE GPU_DEVICE_ID ENGINE_IMAGE ENGINE_MODELS_DIR GPU_SHARE_CARD
export GPUS="0, GPU-aaaa, 11000, 300, Card A"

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

run_setup MODEL_STORE_DIR="$tmp/store" GPU_DEVICE_ID=2 TEXT_LLM_URL=http://llm:8000/v1
env_file="$project/.env"
password="$(get_env_value POSTGRES_PASSWORD "$env_file")"
check "a database password is generated" 48 "${#password}"
check "no placeholder is left" "" "$(grep CHANGE_ME "$env_file" || true)"
check "settings from the environment are written" "$tmp/store" "$(get_env_value MODEL_STORE_DIR "$env_file")"
check "the GPU is written" 2 "$(get_env_value GPU_DEVICE_ID "$env_file")"
check "optional settings can be set too" "http://llm:8000/v1" "$(get_env_value TEXT_LLM_URL "$env_file")"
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
check "a known optional setting is not reported" "" "$(grep -F 'TEXT_LLM_URL' "$tmp/err" || true)"
check "and nothing is said of a separate transcription server" "" "$(grep -F 'transcription server' "$tmp/err" || true)"

# A separate transcription server, which an earlier version could use.
lines="$(wc -l < "$env_file")"
printf '%s\n' TRANSCRIPTION_PROVIDER=opentranscribe 'OPENTRANSCRIBE_URL = "http://old:8080"' \
    'export OPENTRANSCRIBE_API_TOKEN=made-up-token' OPENTRANSCRIBE_TIMEOUT_S=60 >> "$env_file"
run_setup
check "an old setting is removed" "" "$(grep -E '^(export )?(TRANSCRIPTION_PROVIDER|OPENTRANSCRIBE_)' "$env_file" || true)"
check "and nothing else is" "$lines" "$(wc -l < "$env_file")"
check_contains "with a notice that names it" \
    "TRANSCRIPTION_PROVIDER OPENTRANSCRIBE_URL OPENTRANSCRIBE_API_TOKEN OPENTRANSCRIBE_TIMEOUT_S" "$(cat "$tmp/err")"
check_contains "and says what transcribes now" "audio engine transcribes" "$(cat "$tmp/err")"
check "without a value" "" "$(grep -E 'made-up-token|old:8080' "$tmp/err" || true)"
check "and no copy of the old file is left beside it" "" "$(find "$project" -maxdepth 1 -name '.env.*' ! -name .env.example)"
run_setup
check "and once" "" "$(grep -F 'transcription server' "$tmp/err" || true)"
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

# The card. `with_cards CARDS [VAR=VALUE...]`: setup on a new .env with those cards.
with_cards() {
    local cards="$1"
    shift
    rm -f "$env_file"
    setup GPUS="$cards" "$@" -- --env-only
    card="$(get_env_value GPU_DEVICE_ID "$env_file")"
}
idle="0, GPU-aaaa, 11000, 300, Card A"
other="1, GPU-bbbb, 47000, 20, Card B"
with_cards "$idle"
check "the only card is taken when it is idle" 0 "$card"
with_cards "$idle" GPU_APPS="GPU-aaaa"
check "not when a program computes on it" "" "$card"
check_contains "it says so" "Card A, 11000 MiB free, in use" "$output"
check_contains "and how to choose" "GPU_DEVICE_ID=<number> ./setup-openaudio.sh" "$output"
with_cards "0, GPU-aaaa, 2000, 9300, Card A"
check "nor when its memory is in use" "" "$card"
with_cards "$idle"$'\n'"$other"
check "between two cards nobody guesses" "" "$card"
check_contains "both are listed" "1  Card B, 47000 MiB free, idle" "$output"
with_cards "$idle"$'\n'"$other" GPU_DEVICE_ID=1
check "a card given in the environment is written" 1 "$card"
setup GPUS="$idle" -- --env-only
check "and kept by the next run" 1 "$(get_env_value GPU_DEVICE_ID "$env_file")"
bare="$(without_nvidia "$tmp/bare" "$tmp/bin")"
with_cards "" PATH="$bare" NO_RUNTIME=1
check "a machine without NVIDIA says none" none "$card"
no_card_written() {
    check "$1: setup stops" 1 "$status"
    check "$1: no card is written" "" "$card"
    check_contains "$1: it says how to go on without one" "GPU_DEVICE_ID=none ./setup-openaudio.sh" "$output"
}
with_cards "$idle" GPU_FAULT=1
no_card_written "nvidia-smi that fails"
with_cards "" PATH="$bare"
no_card_written "a runtime without nvidia-smi"
with_cards "$idle" DOCKER_DOWN=1
check "a Docker that is down does not make it a machine without a card" 0 "$card"

# An .env from before the audio engine has the 0 that .env.example had: nobody chose it.
upgrade() {
    rm -f "$env_file"
    setup GPU_DEVICE_ID=0 -- --env-only
    sed -i -e '/^ENGINE_/d' -e '/^GPU_SHARE_CARD/d' "$env_file"
    setup "$@" -- --env-only
    card="$(get_env_value GPU_DEVICE_ID "$env_file")"
}
upgrade GPUS="$idle"$'\n'"$other"
check "an upgrade does not take card 0 over" 1 "$status"
check_contains "it shows the cards" "1  Card B, 47000 MiB free, idle" "$output"
check_contains "and the line that answers" "GPU_DEVICE_ID=<number> ./setup-openaudio.sh" "$output"
setup GPUS="$idle"$'\n'"$other" ENGINE_IMAGE=example/engine:1 -- --env-only
check "asking again does not make it chosen" 1 "$status"
setup GPUS="$idle"$'\n'"$other" GPU_DEVICE_ID=1 -- --env-only
check "an answer is written" "0 1" "$status $(get_env_value GPU_DEVICE_ID "$env_file")"
setup GPUS="$idle"$'\n'"$other" -- --env-only
check "and it is asked once" "0 1" "$status $(get_env_value GPU_DEVICE_ID "$env_file")"
upgrade GPUS="$idle"
check "an upgrade takes the only card when it is idle" "0 0" "$status $card"
upgrade GPUS="$idle" GPU_APPS=GPU-aaaa
check "not when it is in use" 1 "$status"
upgrade GPUS="$idle" GPU_FAULT=1
check "nor when it cannot be seen" 1 "$status"

rm -f "$env_file"
setup GPUS="$idle"$'\n'"$other" -- --no-models
check "without a card chosen setup stops" 1 "$status"
check "before it pulls anything" 0 "$(grep -c '^pull ' "$DOCKER_LOG" || true)"

# The audio engine's secret, image and folder.
secret="$project/secrets/ot_engine_client_openaudio"
rm -f "$secret" "$env_file"
setup -- --env-only
check "the engine's secret is made" 64 "$(tr -dc '0-9a-f' < "$secret" | wc -c)"
check "only its owner reads it" "600 700" "$(stat -c %a "$secret" "$project/secrets" | paste -sd' ')"
check "it is not printed" "" "$(grep -F "$(< "$secret")" <<< "$output" || true)"
before="$(sha256sum "$secret")"
setup -- --env-only --new-passwords
check "another run keeps it" "$before" "$(sha256sum "$secret")"
check "the engine's model folder is made" yes "$([[ -d "$project/engine_models" ]] && echo yes)"
check "the engine's image is the build on this machine" opentranscribe-engine:dev \
    "$(get_env_value ENGINE_IMAGE "$env_file")"
rm -f "$env_file"
setup DOCKER_MISSING=opentranscribe-engine:dev -- --no-models
check "without an image setup stops" 1 "$status"
check_contains "and says what to do" "ENGINE_IMAGE=<its name> ./setup-openaudio.sh" "$output"
check "before it pulls anything" 0 "$(grep -c '^pull ' "$DOCKER_LOG" || true)"
rm -f "$env_file"
setup GPU_DEVICE_ID=none DOCKER_MISSING="opentranscribe-engine:dev repo/a:1 not-set.invalid/run-setup-openaudio" \
    DOCKER_IMAGES="repo/a:1 not-set.invalid/run-setup-openaudio" -- --no-models
check "without a card no engine image is needed" 0 "$status"
check "nor pulled" "pull repo/a:1" "$(grep '^pull ' "$DOCKER_LOG" || true)"
check "compose has the same name for no image" 1 \
    "$(grep -cF "{ENGINE_IMAGE:-$NO_ENGINE_IMAGE}" "$ROOT/docker-compose.yml" || true)"
rm -f "$env_file"
setup ENGINE_MODELS_DIR="$TILDE/engine" MODEL_STORE_DIR="$TILDE/models" HOME="$tmp/home" -- --env-only
check "folders under ~ are made in the home folder" "yes yes no" \
    "$([[ -d "$tmp/home/engine" ]] && echo yes) $([[ -d "$tmp/home/models" ]] && echo yes) $([[ -e "$project/~" ]] && echo yes || echo no)"
rm -f "$env_file"
setup GPU_DEVICE_ID=0 GPU_FAULT=1 -- --no-models
check "a card that fails later stops setup before the downloads" "1 0" \
    "$status $(grep -c '^pull ' "$DOCKER_LOG" || true)"
setup FAKE_UID=1001 -- --env-only
check "a secret the containers cannot read stops setup" 1 "$status"
check_contains "with the fix" "sudo chown 1000 secrets/ot_engine_client_openaudio" "$output"
rm -f "$env_file"
setup ENGINE_IMAGE=example/engine:1 -- --env-only
check "an image given in the environment is written" example/engine:1 "$(get_env_value ENGINE_IMAGE "$env_file")"
setup -- --env-only
check "and kept while no release names one" example/engine:1 "$(get_env_value ENGINE_IMAGE "$env_file")"
set_env_value ENGINE_IMAGE example/engine@sha256:abc "$project/.env.example"
setup -- --env-only
check "a release's image replaces it" example/engine@sha256:abc "$(get_env_value ENGINE_IMAGE "$env_file")"
cp "$ROOT/.env.example" "$project/.env.example"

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
