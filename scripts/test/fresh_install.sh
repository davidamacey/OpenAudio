#!/bin/bash
# A fresh install as a new user makes it, from this checkout, beside any running instance: the one-line
# installer (setup-openaudio.sh fed on stdin, files from file://), first start, health, the web page, an
# upload, a clean, an analysis on the audio engine (with the GPU), the README's backup and restore, and purge.
# Once with the GPU, once without (GPU_DEVICE_ID=none, and a failing nvidia-smi first on PATH). It uses the images already on this machine (scripts/build-push.sh --no-push
# builds them), the audio engine's ENGINE_IMAGE, and existing stores of both kinds of models, which it never
# writes to.
#
# usage: MODEL_STORE_DIR=/path/to/models ENGINE_MODELS_DIR=/path/to/engine/models GPU_DEVICE_ID=N \
#            [ENGINE_IMAGE=name] [FRESH_MODES="gpu nogpu"] [FRESH_KEEP=1] scripts/test/fresh_install.sh
# FRESH_KEEP=1 keeps a failed instance running for inspection instead of purging it.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
: "${MODEL_STORE_DIR:?set MODEL_STORE_DIR to an existing model store; this test never downloads models}"
[[ -d "$MODEL_STORE_DIR" ]] || {
    echo "no model store at $MODEL_STORE_DIR" >&2
    exit 2
}
: "${ENGINE_MODELS_DIR:?set ENGINE_MODELS_DIR to an existing store of the engine (scripts/engine-models.sh)}"
export ENGINE_MODELS_DIR
ROOT="${FRESH_DIR:-$REPO/.claude/tmp/fresh}"
MODES="${FRESH_MODES:-gpu nogpu}"
[[ " $MODES " != *" gpu "* ]] || : "${GPU_DEVICE_ID:?set GPU_DEVICE_ID to a free card}"
WEB_PORT=6473 API_PORT=6474
API="http://localhost:$API_PORT"

current=""
cleanup() {
    local status=$?
    if [[ "$status" != 0 && -n "$current" && -f "$current/.env" ]]; then
        # Purge removes the containers, so their logs are kept beside the instance first.
        (cd "$current" && docker compose ps -a && docker compose logs --no-color --timestamps) \
            > "$current.compose.log" 2>&1 || true
        echo "container logs: $current.compose.log" >&2
        if [[ "${FRESH_KEEP:-}" == 1 ]]; then
            echo "FRESH_KEEP=1: $current and its containers are kept; purge them with openaudio.sh purge" >&2
            return
        fi
    fi
    if [[ -n "$current" && -f "$current/.env" ]]; then
        (cd "$current" && ASSUME_YES=true ./openaudio.sh purge) || true
    fi
    [[ -z "$current" ]] || rm -rf "$current"
}
trap cleanup EXIT

step() { printf '\n== %s\n' "$*"; }
fail() {
    echo "FAIL: $*" >&2
    exit 1
}
json() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }

wait_job() {
    local id="$1" status
    for _ in $(seq 1 600); do
        status="$(curl -sf "$API/api/v1/jobs/$id" | json 'd["status"]')"
        case "$status" in
            succeeded) return 0 ;;
            failed | cancelled | skipped) fail "job $id ended $status" ;;
        esac
        sleep 1
    done
    fail "job $id did not finish in 10 minutes"
}

# sample_wav FILE SEED: another seed is another recording; the app refuses the same one twice.
sample_wav() {
    python3 - "$1" "$2" << 'EOF'
import math, random, struct, sys, wave
random.seed(int(sys.argv[2]))
rate = 16000
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    frames = (
        0.3 * math.sin(2 * math.pi * 220 * i / rate) * (i > rate) + random.gauss(0, 0.05)
        for i in range(3 * rate)
    )
    w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, x)) * 32767)) for x in frames))
EOF
}

# An upload that is analysed, by a step only the engine does and for which it needs no model: the job goes
# through the queue, the worker, the secret, the shared volume and back into the database.
analyse_on_the_engine() {
    local wav="$1/analysed.wav" body rec job
    sample_wav "$wav" 8
    curl -sf -X PUT -H 'Content-Type: application/json' -d '{"steps": ["vad", "noise"]}' \
        "$API/api/v1/settings" > /dev/null || fail "the analysis steps cannot be set"
    body="$(curl -sf -F "file=@$wav" -F analyze=true "$API/api/v1/recordings")"
    rec="$(json 'd["recording"]["id"]' <<< "$body")"
    wait_job "$(json 'd["job"]["id"]' <<< "$body")"
    # The ingest has queued the analysis when it ends.
    job="$(curl -sf "$API/api/v1/jobs?recording=$rec&kind=understand" \
        | json 'd["items"][0]["id"] if d["items"] else ""')"
    [[ -n "$job" ]] || fail "the analysis has no job for the audio engine"
    wait_job "$job"
    [[ "$(curl -sf "$API/api/v1/jobs/$job" | json 'd["result"]["steps"]["noise"]["state"]')" == "done" ]] \
        || fail "the audio engine's job has no result"
}

run_mode() {
    local mode="$1" dir="$ROOT/$1" project="openaudio-fresh-$1" path="$PATH" gpu="${GPU_DEVICE_ID:-}"
    [[ ! -e "$dir" ]] || fail "$dir exists; remove it (and purge its instance) first"
    if [[ "$mode" == nogpu ]]; then
        mkdir -p "$ROOT/fakebin"
        printf '#!/bin/sh\necho "NVIDIA-SMI has failed" >&2\nexit 9\n' > "$ROOT/fakebin/nvidia-smi"
        chmod +x "$ROOT/fakebin/nvidia-smi"
        path="$ROOT/fakebin:$PATH" gpu=none
    fi
    current="$dir"

    step "$mode: install with the one-line installer"
    PATH="$path" OPENAUDIO_RAW_BASE="file://$REPO" OPENAUDIO_DIR="$dir" COMPOSE_PROJECT_NAME="$project" \
        MODEL_STORE_DIR="$MODEL_STORE_DIR" GPU_DEVICE_ID="$gpu" \
        FRONTEND_PORT=$WEB_PORT BACKEND_PORT=$API_PORT FLOWER_PORT=6475 POSTGRES_PORT=6476 REDIS_PORT=6477 \
        PUBLIC_BASE_URL="http://localhost:$WEB_PORT" \
        bash -s -- --yes --no-models < "$REPO/setup-openaudio.sh"
    cd "$dir"
    [[ -f .env && -x openaudio.sh ]] || fail "the installer left no .env or openaudio.sh"

    step "$mode: first start and health"
    PATH="$path" ./openaudio.sh start
    PATH="$path" ./openaudio.sh health
    # Without a card the server works and says so: analysis steps of the engine are skipped.
    local want=ok
    [[ "$mode" != nogpu ]] || want=degraded
    [[ "$(curl -sf "$API/health/ready" | json 'd["status"]')" == "$want" ]] || fail "/health/ready is not $want"
    [[ "$(curl -sf "http://localhost:$WEB_PORT/")" == *OpenAudio* ]] || fail "the web page does not load"
    if [[ "$mode" == nogpu ]]; then
        [[ -z "$(docker compose ps -q celery-gpu-worker)" ]] || fail "a GPU worker started without a GPU"
        [[ -z "$(docker compose ps -q ot-engine)" ]] || fail "the audio engine started without a GPU"
        [[ "$(curl -sf "$API/health/ready" | json 'd["checks"]["engine"]["detail"]')" == "not deployed on this install"* ]] \
            || fail "the health page does not say the audio engine is not deployed"
    else
        docker compose exec -T ot-engine ot-engine healthcheck --ready || fail "the audio engine is not ready"
        [[ "$(curl -sf "$API/health/ready" | json 'd["checks"]["engine"]["detail"]')" == None ]] \
            || fail "the API does not reach the audio engine, or models are missing"
    fi

    step "$mode: upload and clean"
    sample_wav "$dir/sample.wav" 7
    local body rec job child
    body="$(curl -sf -F "file=@$dir/sample.wav" -F analyze=false "$API/api/v1/recordings")"
    rec="$(json 'd["recording"]["id"]' <<< "$body")"
    wait_job "$(json 'd["job"]["id"]' <<< "$body")"
    job="$(curl -sf -H 'Content-Type: application/json' -d '{"strength": 1.0}' \
        "$API/api/v1/recordings/$rec/clean" | json 'd["id"]')"
    wait_job "$job"
    child="$(curl -sf "$API/api/v1/jobs/$job" | json 'd["outputs"][0]["recording_id"]')"
    [[ "$(curl -sf "$API/api/v1/recordings/$child" | json 'd["derivation"]')" == cleaned ]] \
        || fail "the cleaned recording is not marked cleaned"

    if [[ "$mode" == gpu ]]; then
        step "$mode: upload with analysis, on the audio engine"
        analyse_on_the_engine "$dir"
    fi

    step "$mode: backup, delete, restore (README commands)"
    ./openaudio.sh db backup
    docker compose run --rm --no-deps -T --entrypoint tar backend -C /data --exclude=./scratch -czf - . \
        > backups/media.tar.gz
    curl -sf -X DELETE "$API/api/v1/recordings/$rec" > /dev/null
    [[ "$(curl -s -o /dev/null -w '%{http_code}' "$API/api/v1/recordings/$rec")" == 404 ]] \
        || fail "the recording is still there after delete"
    local dump
    dump="$(ls -t backups/openaudio_*.dump | head -1)"
    ASSUME_YES=true ./openaudio.sh db restore "$dump"
    docker compose run --rm --no-deps -T --entrypoint tar backend -C /data -xzf - < backups/media.tar.gz
    PATH="$path" ./openaudio.sh restart
    PATH="$path" ./openaudio.sh health
    curl -sf -o /dev/null "$API/api/v1/recordings/$rec/audio" || fail "restored recording has no audio"
    curl -sf -o /dev/null "$API/api/v1/recordings/$child/audio" || fail "restored child has no audio"

    step "$mode: purge"
    ASSUME_YES=true ./openaudio.sh purge
    [[ -z "$(docker ps -aq --filter "label=com.docker.compose.project=$project")" ]] \
        || fail "containers of $project remain after purge"
    [[ -z "$(docker volume ls -q --filter "label=com.docker.compose.project=$project")" ]] \
        || fail "volumes of $project remain after purge"
    cd "$REPO"
    rm -rf "$dir"
    current=""
    echo "$mode: PASS"
}

mkdir -p "$ROOT"
marker="$ROOT/.started"
touch "$marker"
for mode in $MODES; do
    run_mode "$mode"
done
step "model stores untouched"
for store in "$MODEL_STORE_DIR" "$ENGINE_MODELS_DIR"; do
    [[ -z "$(find "$store" -newer "$marker" -print -quit)" ]] || fail "something wrote to $store"
done
rm -rf "$ROOT"
echo "fresh install: PASS ($MODES)"
