#!/bin/bash
# The second audio engine: when setup adds and removes its compose file, what is refused, and what start, health,
# stop and update make of it.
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
env_file="$project/.env"
unset MODEL_STORE_DIR HF_TOKEN COMPOSE_FILE COMPOSE_PROJECT_NAME IMAGE_TAG GPU_DEVICE_ID ENGINE_IMAGE ENGINE_MODELS_DIR \
    GPU_SHARE_CARD ENGINE_GPU_DEVICE_ID LISTEN_GPU_DEVICE_ID LISTEN_LAYOUT ENGINE_SOUND_GPU_DEVICE_ID
export DOCKER_IMAGES="repo/a:1"
export GPUS="0, GPU-aaaa, 12000, 288, Card A
1, GPU-bbbb, 24544, 20, Card B
2, GPU-cccc, 24544, 20, Card C"
base="docker-compose.yml:docker-compose.prod.yml"
overlay="docker-compose.engine-sound.yml"
sound_secret="$project/secrets/ot_engine_client_openaudio_sound"

setup() {
    status=0
    output="$(env "$@" bash "$project/setup-openaudio.sh" --yes --env-only ${MODE:+"$MODE"} 2>&1 < /dev/null)" || status=$?
    files="$(get_env_value COMPOSE_FILE "$env_file")"
}
run() {
    : > "$DOCKER_LOG"
    status=0
    output="$(ASSUME_YES=true "$project/openaudio.sh" "$@" 2>&1 < /dev/null)" || status=$?
    ups="$(grep -c '^compose up' "$DOCKER_LOG" || true)"
}

# --- setup ---
setup GPU_DEVICE_ID=0
check "one engine is the default" "0 $base" "$status $files"
check "and it has no second secret" no "$([[ -e "$sound_secret" ]] && echo yes || echo no)"
for same in 0 GPU-aaaa; do
    before="$(cat "$env_file")"
    setup ENGINE_SOUND_GPU_DEVICE_ID="$same"
    check "the engine's own card ($same) is refused" 1 "$status"
    check_contains "with what works instead" "one engine then does everything" "$output"
    check "and nothing is written" "$before" "$(cat "$env_file")"
done
setup ENGINE_SOUND_GPU_DEVICE_ID=1 GPU_FAULT=1
check "cards that cannot be told apart are refused" "1 $base" "$status $files"
setup ENGINE_SOUND_GPU_DEVICE_ID=9
check "so is a card that is not there" "1 $base" "$status $files"

setup ENGINE_SOUND_GPU_DEVICE_ID=1
check "another card adds the second engine" "0 $base:$overlay" "$status $files"
check "with a secret of its own" "64 600 different" \
    "$(tr -dc '0-9a-f' < "$sound_secret" | wc -c) $(stat -c %a "$sound_secret") $(cmp -s "$sound_secret" "$project/secrets/ot_engine_client_openaudio" || echo different)"
check "that is not printed" "" "$(grep -F "$(< "$sound_secret")" <<< "$output" || true)"
setup
check "another run keeps it, once" "0 $base:$overlay" "$status $files"
MODE=--dev setup
check "so does another mode" "docker-compose.yml:docker-compose.override.yml:$overlay" "$files"
setup COMPOSE_FILE="$base"
setup GPU_DEVICE_ID=1
check "moving the first engine to that card is refused too" 1 "$status"
check "and not written" 0 "$(get_env_value GPU_DEVICE_ID "$env_file")"
cp "$env_file" "$tmp/two.env"
setup ENGINE_SOUND_GPU_DEVICE_ID=none
check "none takes it away" "0 $base " "$status $files $(get_env_value ENGINE_SOUND_GPU_DEVICE_ID "$env_file")"
cp "$tmp/two.env" "$env_file"
setup GPU_DEVICE_ID=none
check "an install without a card has none" "0 $base " "$status $files $(get_env_value ENGINE_SOUND_GPU_DEVICE_ID "$env_file")"

# --- a start ---
cp "$tmp/two.env" "$env_file"
set_env_value ENGINE_IMAGE example/engine:1 "$env_file"
set_env_value LISTEN_LAYOUT off "$env_file"
cp "$env_file" "$tmp/two.env"
echo '{}' > "$project/engine_models/engine-provision.json"
rm "$sound_secret"
run start
check "two engines start" "0 1" "$status $ups"
check "a lost secret is made again" 64 "$(tr -dc '0-9a-f' < "$sound_secret" | wc -c)"
check "and no secret is in a command or a message" "" "$(grep -F "$(< "$sound_secret")" <<< "$output$(cat "$DOCKER_LOG")" || true)"
check "nothing is removed" 0 "$(grep -cE '^(stop|rm) ' "$DOCKER_LOG" || true)"
GPU_APPS="GPU-bbbb, 4242, python train.py, 9000 MiB" run start
check "a program on the second engine's card stops the start" "1 0" "$status $ups"
check_contains "it is named" "python train.py" "$output"
check_contains "with the setting of that card" "ENGINE_SOUND_GPU_DEVICE_ID=<number>" "$output"
GPU_APPS="GPU-bbbb, 4242, ot-engine, 9000 MiB" DOCKER_SOUND=c0ffee DOCKER_OWN_CARDS=1 run start
check "unless it is the second engine itself" "0 1" "$status $ups"

refused() {
    run start
    check "$1" "1 0" "$status $ups"
    check_contains "$1: what to do" "$2" "$output"
    cp "$tmp/two.env" "$env_file"
}
set_env_value ENGINE_SOUND_GPU_DEVICE_ID GPU-aaaa "$env_file"
refused "one card for both, by a hand in .env" "one engine then does everything"
set_env_value ENGINE_SOUND_GPU_DEVICE_ID "" "$env_file"
refused "the file without a card" "run ./setup-openaudio.sh"
set_env_value COMPOSE_FILE "$base" "$env_file"
refused "a card without the file" "run ./setup-openaudio.sh"
set_env_value GPU_DEVICE_ID none "$env_file"
refused "the file on an install without a card" "run ./setup-openaudio.sh"
set_env_value LISTEN_LAYOUT own "$env_file"
set_env_value LISTEN_GPU_DEVICE_ID GPU-bbbb "$env_file"
refused "Voxtral on the second engine's card" "run ./setup-openaudio.sh"

# --- the other commands ---
DOCKER_PS="ot-engine running healthy" run health
check_contains "health asks for the second engine" "ot-engine-sound: not created" "$output"
run update
check "its image is not fetched as the app's are" "compose pull --policy missing ot-engine" \
    "$(grep '^compose pull.*ot-engine' "$DOCKER_LOG" || true)"
DOCKER_UP_FAIL=1 run start
check_contains "a second engine that fails is not the end" "Without ot-engine-sound noise removal and extraction wait" "$output"

set_env_value COMPOSE_FILE "$base" "$env_file"
set_env_value ENGINE_SOUND_GPU_DEVICE_ID "" "$env_file"
for command in start stop; do
    DOCKER_SOUND="c0ffee" run "$command"
    check "$command takes away an engine that is no longer used" "stop --time 30 c0ffee|rm c0ffee" \
        "$(grep -E '^(stop|rm) ' "$DOCKER_LOG" | paste -sd'|')"
done
check_contains "it looks only at this instance" "label=com.docker.compose.project=openaudio " "$(grep '^ps ' "$DOCKER_LOG")"
DOCKER_PS="ot-engine running healthy" run health
check "health does not ask for it" "" "$(grep ot-engine-sound <<< "$output" || true)"
finish
