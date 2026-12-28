#!/bin/bash
# The engine of an OpenTranscribe stack instead of our own: what setup takes from it and refuses, the way back, and
# what start, stop, update, engine-models and purge make of it. Every secret here is made up.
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
    GPU_SHARE_CARD ENGINE_GPU_DEVICE_ID LISTEN_GPU_DEVICE_ID LISTEN_LAYOUT ENGINE_SOUND_GPU_DEVICE_ID ENGINE_SHARED_FROM \
    ENGINE_SHARED_NETWORK
export DOCKER_IMAGES="repo/a:1"
export GPUS="0, GPU-aaaa, 12000, 288, Card A
1, GPU-bbbb, 24544, 20, Card B"
base="docker-compose.yml:docker-compose.prod.yml"
overlay="docker-compose.engine-shared.yml"
own_secret="$project/secrets/ot_engine_client_openaudio"
copy="${own_secret}_shared"

# The folder of OpenTranscribe, with a space in its name.
theirs="$tmp/open transcribe"
their_secret="$theirs/secrets/ot_engine_client_openaudio"
mkdir -p "$theirs/secrets"
new_secret() {
    printf '%s\n' "$1" > "$their_secret"
    chmod 644 "$their_secret"
}

setup() {
    local vars=()
    while [[ "${1:-}" == [A-Z]*=* ]]; do
        vars+=("$1")
        shift
    done
    : > "$DOCKER_LOG"
    status=0
    output="$(cd "$tmp" && env "${vars[@]}" bash "$project/setup-openaudio.sh" --yes --env-only "$@" 2>&1 < /dev/null)" || status=$?
    files="$(get_env_value COMPOSE_FILE "$env_file")"
}
run() {
    : > "$DOCKER_LOG"
    status=0
    output="$(ASSUME_YES=true "$project/openaudio.sh" "$@" 2>&1 < /dev/null)" || status=$?
    ups="$(grep -c '^compose up' "$DOCKER_LOG" || true)"
}
value() { get_env_value "$1" "$env_file"; }
exists() { if [[ -e "$1" ]]; then echo yes; else echo no; fi; }

# --- an install with an engine of its own ---
setup GPU_DEVICE_ID=0
check "an engine of our own is the default" "0 $base no" "$status $files $(exists "$copy")"
own_before="$(cat "$own_secret")"
cp "$env_file" "$tmp/own.env"

# refused NAME NEEDLE ARGS...: setup stops, says what to do and changes nothing.
refused() {
    local name="$1" needle="$2"
    shift 2
    setup "$@"
    check "$name is refused" 1 "$status"
    check_contains "$name: what to do" "$needle" "$output"
    check "$name: nothing is written" "" "$(diff "$tmp/own.env" "$env_file")$([[ ! -e "$copy" ]] || echo copy)"
}
refused "no folder" "--engine shared --opentranscribe <folder>" --engine shared
refused "a folder that is not there" "there is no $tmp/nowhere" --engine shared --opentranscribe "$tmp/nowhere"
refused "an engine that is not shared yet" "./opentr.sh start prod --with-engine-share openaudio" --opentranscribe "$theirs"
check_contains "with the command to go on" "--opentranscribe $(printf %q "$theirs")" "$output"
refused "our own folder" "OpenAudio's own folder" --opentranscribe "$project"
printf 'made-up-one\nmade-up-two\n' > "$their_secret"
refused "a file that is no secret" "not one line of visible characters" --opentranscribe "$theirs"
check "and its contents are not shown" "" "$(grep made-up <<< "$output" || true)"
new_secret made-up-secret-1
refused "no network" "there is no Docker network ot-engine-shared" DOCKER_ABSENT=ot-engine-shared --opentranscribe "$theirs"
refused "an unknown engine" "own or shared" --engine other

# --- to the shared one ---
setup DOCKER_ABSENT=openaudio_media --engine shared --opentranscribe "$theirs"
check "the shared engine adds its file" "0 $base:$overlay" "$status $files"
check "with a copy of the secret for its owner only" "made-up-secret-1 600" "$(cat "$copy") $(stat -c %a "$copy")"
check "that no command and no message has" "" "$(grep -F made-up-secret-1 <<< "$output$(cat "$DOCKER_LOG" "$env_file")" || true)"
check "the engine's own secret stays" "$own_before" "$(cat "$own_secret")"
check "the volume for the recordings is made as compose would" \
    "volume create --label com.docker.compose.project=openaudio --label com.docker.compose.volume=media openaudio_media" \
    "$(grep '^volume create' "$DOCKER_LOG" || true)"
check "the card stays the GPU worker's" 0 "$(value GPU_DEVICE_ID)"
cp "$env_file" "$tmp/shared.env"
before="$(cat "$env_file")"
setup
check "another run changes nothing" "0 $before" "$status $(cat "$env_file")"
check "and makes no volume again" "" "$(grep '^volume create' "$DOCKER_LOG" || true)"
setup --engine shared
check "nor does the option without the folder, which is remembered" "0 $before" "$status $(cat "$env_file")"
setup --dev
check "another mode keeps it, once" "docker-compose.yml:docker-compose.override.yml:$overlay" "$files"
cp "$tmp/shared.env" "$env_file"

new_secret made-up-secret-2
setup
check "a new secret is copied by another run" "0 made-up-secret-2 600" "$status $(cat "$copy") $(stat -c %a "$copy")"
setup DOCKER_ABSENT=ot-engine-shared
check "OpenTranscribe at rest does not end the sharing" "0 $base:$overlay made-up-secret-2" "$status $files $(cat "$copy")"
check_contains "but setup says so" "no Docker network ot-engine-shared" "$output"
(cd "$tmp" && setup --opentranscribe "open transcribe/secrets/ot_engine_client_openaudio" && printf '%s' "$status $(value ENGINE_SHARED_FROM)") > "$tmp/relative"
check "the file itself will do, from where the person is" "0 $their_secret" "$(cat "$tmp/relative")"
cp "$tmp/shared.env" "$env_file"
setup ENGINE_SOUND_GPU_DEVICE_ID=1
check "a second engine does not go with it" "0 $base:$overlay " "$status $files $(value ENGINE_SOUND_GPU_DEVICE_ID)"
check_contains "and setup says so" "no effect with a shared engine" "$output"
setup COMPOSE_PROJECT_NAME=second
check_contains "another instance is told the setting of its volume" "ENGINE_SHARE_LIBRARY_VOLUME=second_media" "$output"
cp "$tmp/shared.env" "$env_file"

# --- the card for audio questions ---
layout() {
    cp "$tmp/shared.env" "$env_file"
    setup "$@"
    check "$name" "$expected" "$(value LISTEN_LAYOUT)|$(value GPU_MEMORY_LIMIT_GB)|$(value ENGINE_RESERVED_EXTERNAL_MB)"
}
name="audio questions have another card than the shared engine" expected="own||"
layout GPU_DEVICE_ID=1 DOCKER_SHARED=5afe DOCKER_SHARED_CARDS=0
name="not the same one" expected="off_shared_engine||"
layout GPU_DEVICE_ID=1 DOCKER_SHARED=5afe DOCKER_SHARED_CARDS=GPU-bbbb
name="nor any when it has them all" expected="off_shared_engine||"
layout GPU_DEVICE_ID=1 DOCKER_SHARED=5afe DOCKER_SHARED_CARDS=all
name="nor one while its card is not known" expected="off_shared_engine||"
layout GPU_DEVICE_ID=1
name="nor a card that is too small" expected="off_no_room||"
layout GPUS="0, GPU-aaaa, 8000, 100, Card A"$'\n'"1, GPU-bbbb, 24544, 20, Card B" GPU_DEVICE_ID=0 DOCKER_SHARED=5afe DOCKER_SHARED_CARDS=1

# --- a start ---
cp "$tmp/shared.env" "$env_file"
set_env_value ENGINE_IMAGE "" "$env_file"
set_env_value GPU_DEVICE_ID 1 "$env_file"
set_env_value LISTEN_LAYOUT own "$env_file"
# Left from an engine of our own.
set_env_value ENGINE_GPU_DEVICE_ID 0 "$env_file"
cp "$env_file" "$tmp/start.env"
DOCKER_OLD_ENGINE=01de run start
check "it starts without an image, models or a provision file of ours" "0 1" "$status $ups"
check "our own engine is taken away first" "stop --time 30 01de|rm 01de" "$(grep -E '^(stop|rm) ' "$DOCKER_LOG" | paste -sd'|')"
check "of this instance only" 1 "$(grep '^ps ' "$DOCKER_LOG" | grep 'service=ot-engine$' | grep -c 'project=openaudio ')"
GPU_APPS="GPU-aaaa, 4242, ot-engine, 9000 MiB" run start
check "the shared engine's own card is not ours to ask for" "0 1" "$status $ups"
GPU_APPS="GPU-bbbb, 4242, ot-engine, 9000 MiB" run start
check "but the GPU worker's card must be free" "1 0" "$status $ups"
DOCKER_ABSENT=ot-engine-shared run start
check "no network, no start" "1 0" "$status $ups"
check_contains "with both ways out" "start OpenTranscribe first" "$output"
check_contains "the other one" "--engine own" "$output"
set_env_value GPU_DEVICE_ID none "$env_file"
run start
check "it starts without a card" "0 1" "$status $ups"
check_contains "and says what still works" "The shared engine does its part all the same" "$output"
check "without a word about a service that is not there" "" "$(grep -w ot-engine "$DOCKER_LOG" | grep '^compose' || true)"
cp "$tmp/start.env" "$env_file"
mv "$copy" "$tmp/copy"
run start
check "a lost copy is no reason to make a secret up" "1 0 no" "$status $ups $(exists "$copy")"
mv "$tmp/copy" "$copy"

# --- the other commands ---
DOCKER_PS="backend running healthy" run health
check "health asks for no engine of ours" "" "$(grep 'ot-engine:' <<< "$output" || true)"
run update
check "update fetches none" "" "$(grep '^compose pull.*ot-engine' "$DOCKER_LOG" || true)"
for option in --choose --list; do
    run engine-models "$option"
    check "engine-models $option is refused" 1 "$status"
    check_contains "with where the models are" "OpenTranscribe's model library" "$output"
done
check "without running anything" "" "$(grep ' run ' "$DOCKER_LOG" || true)"
DOCKER_BORROWERS="openaudio openaudio-backend-1
opentranscribe ot-engine-1" run purge
check "purge does not begin while the shared engine has the recordings" "1 0" \
    "$status $(grep -cE '^(compose down|volume rm)' "$DOCKER_LOG" || true)"
check_contains "and names who has them" "still used by ot-engine-1." "$output"
DOCKER_BORROWERS="openaudio openaudio-backend-1" run purge
check "our own containers are no reason" "0 1" "$status $(grep -c '^compose down' "$DOCKER_LOG" || true)"

# --- and back ---
cp "$tmp/shared.env" "$env_file"
setup --engine own
check "own takes the file away, and the copy" "0 $base no" "$status $files $(exists "$copy")"
check "every other setting is as before" "ENGINE_SHARED_FROM=$theirs" \
    "$(diff "$tmp/own.env" "$env_file" | sed -n 's/^> //p' | tr -d "\"'")"
check "so is its secret" "$own_before" "$(cat "$own_secret")"
check "nothing of docker's is removed" "" "$(grep -E '(^| )(rm|down|prune)( |$)' "$DOCKER_LOG" || true)"
setup --engine shared
check "and there again without the folder" "0 $base:$overlay" "$status $files"

# --- a new install on a machine where nobody named a card ---
rm "$env_file" "$copy"
setup --opentranscribe "$theirs"
check "a new install needs no card and no engine image for it" "0 $base:$overlay none " \
    "$status $files $(value GPU_DEVICE_ID) $(value ENGINE_IMAGE)"
check_contains "and is told what a card would add" "audio questions" "$output"
check "it has the current secret" "$(cat "$their_secret")" "$(cat "$copy")"
: > "$DOCKER_LOG"
output="$(bash "$project/setup-openaudio.sh" --yes 2>&1 < /dev/null)" || true
check_contains "the whole setup says who installs the models" "installed in OpenTranscribe's model library" "$output"
check "and runs no engine for them" "" "$(grep -E 'engine-(models|config)' "$DOCKER_LOG" || true)"
setup --engine own
check "a card is asked for on the way back" "0 $base " "$status $files $(value GPU_DEVICE_ID)"
check_contains "since our own engine needs one" "No card chosen" "$output"
finish
