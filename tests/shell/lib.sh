#!/bin/bash
# Small assertions shared by the shell tests, a fake `docker` that records its arguments, and a copy of the
# project so no test touches the checkout.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export ROOT
FAILURES=0

check() {
    local name="$1" expected="$2" actual="$3"
    if [[ "$expected" == "$actual" ]]; then
        echo "ok   $name"
    else
        echo "FAIL $name: expected [$expected] got [$actual]"
        FAILURES=$((FAILURES + 1))
    fi
}

check_contains() {
    local name="$1" needle="$2" haystack="$3"
    if [[ "$haystack" == *"$needle"* ]]; then
        echo "ok   $name"
    else
        echo "FAIL $name: [$needle] not in [$haystack]"
        FAILURES=$((FAILURES + 1))
    fi
}

# fake_docker DIR: put a `docker` on PATH that appends its arguments to $DOCKER_LOG, and a `nvidia-smi` that
# lists the cards of $GPUS and the busy ones of $GPU_APPS, and fails when NO_GPU is set. The fake docker answers:
#   compose ps         $DOCKER_PS
#   compose config     $DOCKER_IMAGES (the --images list); -q fails when DOCKER_CONFIG_FAIL is set
#   compose up         fails when DOCKER_UP_FAIL is set
#   info               the NVIDIA runtime, unless NO_GPU is set
#   image inspect REF  fails when REF is a word of $DOCKER_MISSING
#   pull REF           fails when REF is a word of $DOCKER_PULL_FAIL
#   compose ... run    fails when DOCKER_RUN_FAIL is set
fake_docker() {
    mkdir -p "$1"
    cat > "$1/docker" << 'FAKE'
#!/bin/bash
echo "$*" >> "$DOCKER_LOG"
case "$*" in
    "compose ps"*) printf '%s\n' "${DOCKER_PS:-}" ;;
    "compose config --images") printf '%s\n' ${DOCKER_IMAGES:-} ;;
    "compose config -q") [[ -z "${DOCKER_CONFIG_FAIL:-}" ]] ;;
    "compose up "*) [[ -z "${DOCKER_UP_FAIL:-}" ]] ;;
    info) [[ -n "${NO_GPU:-}" ]] || echo " Runtimes: nvidia runc" ;;
    "image inspect "*) [[ " ${DOCKER_MISSING:-} " != *" $3 "* ]] ;;
    "pull "*) [[ " ${DOCKER_PULL_FAIL:-} " != *" $2 "* ]] ;;
    "compose "*" run "*) [[ -z "${DOCKER_RUN_FAIL:-}" ]] ;;
esac
FAKE
    cat > "$1/nvidia-smi" << 'FAKE'
#!/bin/bash
[[ -z "${NO_GPU:-}" ]] || exit 9
case "$*" in
    *--query-gpu=index,uuid,memory.free,memory.used,name*) [[ -z "${GPUS:-}" ]] || printf '%s\n' "$GPUS" ;;
    *--query-compute-apps=gpu_uuid*) [[ -z "${GPU_APPS:-}" ]] || printf '%s\n' "$GPU_APPS" ;;
esac
FAKE
    chmod +x "$1/docker" "$1/nvidia-smi"
    PATH="$1:$PATH"
    export PATH
}

# project_copy DIR: what a clone has, as far as the scripts look.
project_copy() {
    mkdir -p "$1/scripts" "$1/backend" "$1/frontend"
    cp "$ROOT/openaudio.sh" "$ROOT/setup-openaudio.sh" "$ROOT/.env.example" "$ROOT/docker-compose.yml" "$1/"
    cp "$ROOT"/scripts/{common,cards,download-models,engine-models}.sh "$1/scripts/"
    cp "$ROOT/backend/Dockerfile" "$1/backend/"
    cp "$ROOT/frontend/Dockerfile.prod" "$1/frontend/"
}

finish() {
    if ((FAILURES > 0)); then
        echo "$FAILURES check(s) failed"
        exit 1
    fi
}
