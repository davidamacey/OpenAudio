#!/bin/bash
# openaudio.sh against a fake docker: what it removes, what counts as healthy, and the instance name.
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
cp "$project/.env.example" "$project/.env"
unset COMPOSE_PROJECT_NAME COMPOSE_FILE ENGINE_MODELS_DIR GPU_DEVICE_ID ENGINE_IMAGE GPU_SHARE_CARD
set_env_value GPU_DEVICE_ID 1 "$project/.env"
set_env_value ENGINE_IMAGE example/engine:1 "$project/.env"
export GPUS="0, GPU-aaaa, 11000, 9000, Card A
1, GPU-bbbb, 47000, 20, Card B"
mkdir "$project/engine_models"
echo '{}' > "$project/engine_models/engine-provision.json"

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
    "openaudio_pg18_data openaudio_media openaudio_redis8_data openaudio_engine_spool openaudio_engine_sound_spool" \
    "$(awk '$1 == "volume" && $2 == "rm" { print $3 }' "$DOCKER_LOG" | paste -sd' ')"

export DOCKER_PS="postgres running healthy
redis running healthy
backend running healthy
celery-cpu-worker running healthy
celery-engine-worker running healthy
ot-engine running healthy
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

run restart
# `compose restart` restarts every container at once, ignoring depends_on, so the API could migrate while
# PostgreSQL was still restarting (release round, 2026-12-23). Stop, then start in dependency order.
check_contains "restart stops the services" "compose stop" "$(cat "$DOCKER_LOG")"
check_contains "and starts them in order, waiting until healthy" "up -d --wait" "$(cat "$DOCKER_LOG")"
check "and never restarts them all at once" "" "$(grep -F "compose restart" "$DOCKER_LOG" || true)"
check "stop comes before start" "stop up" \
    "$(grep -oE "compose (stop|up)" "$DOCKER_LOG" | awk '{print $2}' | paste -sd' ' -)"
GPU_FAULT=1 run restart
check "restart with a card that does not answer fails" 1 "$status"
check "and stops nothing that runs" "" "$(grep -E 'compose (stop|up|rm)' "$DOCKER_LOG" || true)"

run no-such-command
check "an unknown command fails" 1 "$status"

# GPU_DEVICE_ID=none: `start` scales the GPU worker to 0 and `health` does not count it as a failure.
export DOCKER_PS="postgres running healthy
redis running healthy
backend running healthy
celery-cpu-worker running healthy
celery-engine-worker running healthy
celery-query-worker running healthy
celery-beat running healthy
flower running healthy
frontend running healthy"
GPU_DEVICE_ID=none GPU_FAULT=1 run start
check "start without a card asks no card" 0 "$status"
up="$(grep '^compose up' "$DOCKER_LOG" || true)"
check_contains "it runs no GPU worker" "--scale celery-gpu-worker=0" "$up"
check "and does not name the engine, whose image may not exist" "" "$(grep ot-engine <<< "$up" || true)"
check_contains "but everything else" "celery-cpu-worker celery-engine-worker celery-gpu-worker celery-query-worker" "$up"
check "an engine from before is taken away" 1 "$(grep -c '^compose rm --stop --force ot-engine$' "$DOCKER_LOG" || true)"
GPU_DEVICE_ID=none run health
check "health succeeds without a GPU" 0 "$status"
check_contains "and says why the worker is absent" "celery-gpu-worker: not started (GPU_DEVICE_ID=none)" "$output"
check_contains "and why the engine is" "ot-engine: not started (GPU_DEVICE_ID=none)" "$output"
GPU_FAULT=1 run health
check "a card that does not answer explains no missing worker" 1 "$status"
DOCKER_PS="$DOCKER_PS
celery-gpu-worker exited " GPU_DEVICE_ID=none run health
check "a GPU worker that exists and is down is a failure" 1 "$status"

# The audio engine: what start needs for it.
secret="$project/secrets/ot_engine_client_openaudio"
check "start makes the engine's secret" 64 "$(tr -dc '0-9a-f' < "$secret" | wc -c)"
check "which only its owner can read" 600 "$(stat -c %a "$secret")"
before="$(sha256sum "$secret")"
run start
check "a second start keeps it" "$before" "$(sha256sum "$secret")"
check "it is never printed" "" "$(grep -F "$(< "$secret")" <<< "$output$(cat "$DOCKER_LOG")" || true)"
check "with a GPU everything is started" "compose up -d --wait --wait-timeout 900" \
    "$(grep '^compose up' "$DOCKER_LOG" || true)"
check "a start says nothing of settings that are not there" "" "$(grep -F 'without any effect' <<< "$output" || true)"
echo "export OPENTRANSCRIBE_API_TOKEN=made-up-token" >> "$project/.env"
run start
check "a start with a setting of the old transcription server works" 0 "$status"
check_contains "and warns that it does nothing" "without any effect: OPENTRANSCRIBE_API_TOKEN" "$output"
check "without its value" "" "$(grep -F made-up-token <<< "$output" || true)"
remove_env_value OPENTRANSCRIBE_API_TOKEN "$project/.env"
mv "$project/engine_models/engine-provision.json" "$tmp/marker"
run start
check "start refuses an engine without any model" 1 "$status"
check_contains "with the command to run" "./openaudio.sh engine-models" "$output"
check "and starts nothing" "" "$(grep 'compose up' "$DOCKER_LOG" || true)"
GPU_DEVICE_ID=none run start
check "without a GPU the engine's models are not needed" 0 "$status"
mv "$tmp/marker" "$project/engine_models/engine-provision.json"
mkdir -p "$tmp/home/store"
echo '{}' > "$tmp/home/store/engine-provision.json"
HOME="$tmp/home" ENGINE_MODELS_DIR="$TILDE/store" run start
check "a store under ~ is found, as compose does" 0 "$status"

# An engine that does not know a setting ends at its start, again and again, and the app could only say "not reachable".
ENGINE_ASK_FAIL="invalid configuration:
stack: unknown field: found \`stack\`, expected one of \`gpu\` [from environment OT_ENGINE__STACK]" run start
check "start refuses an engine too old for the app" 1 "$status"
check_contains "and says so" "example/engine:1 is too old for this OpenAudio" "$output"
check_contains "with the contract it needs" "contract $(sed -n 's/^contract=//p' "$ROOT/engine-contract/VERSION")" "$output"
check_contains "and the setting" "stack" "$output"
check "and starts nothing" "" "$(grep 'compose up' "$DOCKER_LOG" || true)"
ENGINE_ASK_FAIL="another fault" run start
check "another fault of the question stops no start" 0 "$status"

# A fault of the card or of Docker stops a start and changes nothing.
nothing_done() {
    check "$1: it fails" 1 "$status"
    check "$1: nothing is started, stopped or scaled" "" \
        "$(grep -E '^compose (up|stop|rm|down)|^volume rm' "$DOCKER_LOG" || true)"
}
GPU_FAULT=1 run start
nothing_done "nvidia-smi fails"
check_contains "it says what" "nvidia-smi fails" "$output"
check_contains "and how to go on without" "GPU_DEVICE_ID=none ./setup-openaudio.sh" "$output"
NO_RUNTIME=1 run start
nothing_done "Docker without the NVIDIA runtime"
check_contains "it says what" "NVIDIA Container Toolkit" "$output"
GPU_FAULT=1 run db reset
nothing_done "db reset with a card that does not answer"
GPU_FAULT=1 run update
nothing_done "update with a card that does not answer"
FAKE_UID=1001 run start
nothing_done "a secret the containers cannot read"
check_contains "it says how to fix it" "sudo chown 1000 secrets/ot_engine_client_openaudio" "$output"
check "without the secret itself" "" "$(grep -F "$(< "$secret")" <<< "$output" || true)"

# The card is looked at again: it was chosen long ago.
export GPU_APPS="GPU-bbbb, 4242, python train.py, 40000 MiB"
run start
nothing_done "another program on the card"
check_contains "it says which" "process 4242  python train.py  40000 MiB" "$output"
GPU_DEVICE_ID=GPU-bbbb run start
nothing_done "the same card by its UUID"
DOCKER_OWN="c1" DOCKER_OWN_CARDS=1 run start
check "a card this instance works on already is no obstacle" 0 "$status"
DOCKER_OWN="c1" DOCKER_OWN_CARDS=0 run start
nothing_done "this instance on another card"
GPU_SHARE_CARD=true run start
check "nor one the operator shares" 0 "$status"
unset GPU_APPS
GPU_DEVICE_ID=5 run start
nothing_done "a card that is not there"

# An .env from before the audio engine, with the card 0 of its .env.example.
cp "$project/.env" "$tmp/env"
sed -i -e '/^ENGINE_/d' -e 's/^GPU_DEVICE_ID=.*/GPU_DEVICE_ID=0/' "$project/.env"
run start
nothing_done "an old .env"
check_contains "it names setup" "./setup-openaudio.sh once, to choose its card" "$output"
for command in stop status logs "db backup"; do
    read -ra words <<< "$command"
    run "${words[@]}"
    check "with an old .env '$command' works" 0 "$status"
done
rm -rf "$project/backups"
cp "$tmp/env" "$project/.env"
set_env_value ENGINE_IMAGE "" "$project/.env"
run start
nothing_done "no engine image"
check_contains "it says so plainly" "no image of the audio engine is published for this version" "$output"
cp "$tmp/env" "$project/.env"
DOCKER_CONFIG_FAIL=1 run start
check "a missing setting stops start" 1 "$status"
check_contains "and names setup" "./setup-openaudio.sh" "$output"
DOCKER_UP_FAIL=1 run start
check "start fails when a service does not become healthy" 1 "$status"
check_contains "and names it" "ot-engine: not created" "$output"
check_contains "and says what works without the engine" "Without ot-engine alone the app works" "$output"

# The update follows the mode: published images are pulled, a checkout is built.
run update
check "update pulls published images" 1 "$(grep -c '^compose pull postgres .* frontend$' "$DOCKER_LOG" || true)"
check "the engine's image only when it is missing" "compose pull --policy missing ot-engine" \
    "$(grep '^compose pull.*ot-engine' "$DOCKER_LOG" || true)"
check_contains "it names the release it pulls" "release latest" "$output"
check_contains "and how to move to a newer one" "installer of the newer release" "$output"
GPU_DEVICE_ID=none run update
check "without a card the engine's image is not asked for" "" "$(grep 'pull.*ot-engine' "$DOCKER_LOG" || true)"
sed -i 's/^COMPOSE_FILE=.*/COMPOSE_FILE=docker-compose.yml/' "$project/.env"
run update
check "update of a build does not pull over it" 0 "$(grep -c '^compose pull' "$DOCKER_LOG" || true)"
check "it builds" 1 "$(grep -c '^compose build --pull' "$DOCKER_LOG" || true)"

# A second instance has its own name, and only its own containers and data are touched.
volumes_removed() {
    awk '$1 == "volume" && $2 == "rm" { print $3 }' "$DOCKER_LOG" | paste -sd' '
}
echo "COMPOSE_PROJECT_NAME=second" >> "$project/.env"
run clean
check "clean filters on the instance" 2 \
    "$(grep -c 'prune -f --filter label=com.docker.compose.project=second$' "$DOCKER_LOG" || true)"
run purge
check "purge removes the instance's volumes" "second_pg18_data second_media second_redis8_data second_engine_spool second_engine_sound_spool" \
    "$(volumes_removed)"
run db reset
check "db reset removes the instance's database" "second_pg18_data" "$(volumes_removed)"
COMPOSE_PROJECT_NAME=third run purge
check "the shell's name wins over .env, as in compose" "third_pg18_data third_media third_redis8_data third_engine_spool third_engine_sound_spool" \
    "$(volumes_removed)"

# The compose files name everything of an instance after it.
name='${COMPOSE_PROJECT_NAME:-openaudio}'
check "every container name follows the instance" "" \
    "$(grep 'container_name:' "$ROOT/docker-compose.yml" | grep -vF "container_name: $name-" || true)"
check "every volume name follows the instance" "" \
    "$(sed -n '/^volumes:/,$p' "$ROOT/docker-compose.yml" | grep ' name:' | grep -vF "name: ${name}_" || true)"
check "the Open WebUI alias follows the instance" 1 \
    "$(grep -cF -- "- $name-api" "$ROOT/docker-compose.openwebui.yml" || true)"
finish
