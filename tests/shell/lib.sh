#!/bin/bash
# Small assertions shared by the shell tests, a fake `docker` that records its arguments, and a copy of the
# project so no test touches the checkout.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export ROOT
FAILURES=0
# As a person writes it in .env, where no shell expands it.
TILDE='~'
export TILDE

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
# lists the cards of $GPUS and the busy ones of $GPU_APPS, and fails when GPU_FAULT is set. A `stat` says that
# files belong to uid $FAKE_UID (default 1000), whoever runs the tests. The fake docker answers:
#   compose ps         $DOCKER_PS; with -q the running containers $DOCKER_OWN
#   ps                 $DOCKER_SOUND, the containers of a second engine; $DOCKER_OLD_ENGINE, those of our first one;
#                      $DOCKER_SHARED on another app's network; $DOCKER_BORROWERS (`project name`) by a volume
#   inspect            $DOCKER_OWN_CARDS, the cards those hold; of $DOCKER_SHARED, $DOCKER_SHARED_CARDS
#   network inspect, volume inspect   fail when the name is a word of $DOCKER_ABSENT
#   compose config     $DOCKER_IMAGES (the --images list); -q fails when DOCKER_CONFIG_FAIL is set
#   compose up         fails when DOCKER_UP_FAIL is set
#   info               the NVIDIA runtime, unless NO_RUNTIME is set, and a long rest; fails with DOCKER_DOWN
#   image inspect REF  fails when REF is a word of $DOCKER_MISSING
#   pull REF           fails when REF is a word of $DOCKER_PULL_FAIL
#   compose ... run    fails when DOCKER_RUN_FAIL is set; engine-config check answers $ENGINE_BUDGET, a line of
#                      `ot-engine config check`, and engine-config fails with the words of ENGINE_ASK_FAIL
fake_docker() {
    mkdir -p "$1"
    cat > "$1/docker" << 'FAKE'
#!/bin/bash
echo "$*" >> "$DOCKER_LOG"
case "$*" in
    "compose ps"*" -q "*) [[ -z "${DOCKER_OWN:-}" ]] || printf '%s\n' $DOCKER_OWN ;;
    "ps "*"network="*) [[ -z "${DOCKER_SHARED:-}" ]] || printf '%s\n' $DOCKER_SHARED ;;
    "ps "*"volume="*) [[ -z "${DOCKER_BORROWERS:-}" ]] || printf '%s\n' "$DOCKER_BORROWERS" ;;
    "ps "*"service=ot-engine") [[ -z "${DOCKER_OLD_ENGINE:-}" ]] || printf '%s\n' $DOCKER_OLD_ENGINE ;;
    "network inspect "* | "volume inspect "*) [[ " ${DOCKER_ABSENT:-} " != *" $3 "* ]] ;;
    "inspect "*" ${DOCKER_SHARED:-none}") printf '%s\n' ${DOCKER_SHARED_CARDS:-} ;;
    "ps "*) [[ -z "${DOCKER_SOUND:-}" ]] || printf '%s\n' $DOCKER_SOUND ;;
    "inspect "*) printf '%s\n' ${DOCKER_OWN_CARDS:-} ;;
    "compose ps"*) printf '%s\n' "${DOCKER_PS:-}" ;;
    "compose config --images") printf '%s\n' ${DOCKER_IMAGES:-} ;;
    "compose config -q") [[ -z "${DOCKER_CONFIG_FAIL:-}" ]] ;;
    "compose up "*) [[ -z "${DOCKER_UP_FAIL:-}" ]] ;;
    info)
        [[ -z "${DOCKER_DOWN:-}" ]] || exit 1
        [[ -n "${NO_RUNTIME:-}" ]] || echo " Runtimes: nvidia runc"
        # More than a pipe holds: a reader that leaves early kills the writer.
        seq -f ' Label: %.0f' 20000 || exit 1
        ;;
    "image inspect "*) [[ " ${DOCKER_MISSING:-} " != *" $3 "* ]] ;;
    "pull "*) [[ " ${DOCKER_PULL_FAIL:-} " != *" $2 "* ]] ;;
    "compose "*" run "*" engine-config "*)
        [[ -z "${ENGINE_ASK_FAIL:-}" ]] || { echo "$ENGINE_ASK_FAIL" >&2; exit 1; }
        [[ "$*" != *" check /dev/stdin" ]] || { grep -q '^effective$' && printf '%s\n' "ok: a profile" "${ENGINE_BUDGET:-}"; }
        [[ "$*" != *" print "* ]] || echo effective
        ;;
    "compose "*" run "*) [[ -z "${DOCKER_RUN_FAIL:-}" ]] ;;
esac
FAKE
    cat > "$1/nvidia-smi" << 'FAKE'
#!/bin/bash
[[ -z "${GPU_FAULT:-}" ]] || exit 9
case "$*" in
    *--query-gpu=index,uuid,memory.free,memory.used,name*) [[ -z "${GPUS:-}" ]] || printf '%s\n' "$GPUS" ;;
    *--query-gpu=index,uuid,memory.total*) awk -F', ' 'NF { print $1 ", " $2 ", " $3 + $4 }' <<< "${GPUS:-}" ;;
    *--query-compute-apps=gpu_uuid*) [[ -z "${GPU_APPS:-}" ]] || printf '%s\n' "$GPU_APPS" ;;
esac
FAKE
    cat > "$1/stat" << 'FAKE'
#!/bin/bash
if [[ "$1 $2" == "-c %u" ]]; then echo "${FAKE_UID:-1000}"; else exec /usr/bin/stat "$@"; fi
FAKE
    chmod +x "$1/docker" "$1/nvidia-smi" "$1/stat"
    PATH="$1:$PATH"
    export PATH
}

# without_nvidia DIR FAKES: a PATH of FAKES and this machine's tools, without any nvidia-smi.
without_nvidia() {
    mkdir -p "$1"
    ln -s /usr/bin/* "$1/"
    ln -sf "$2"/* "$1/"
    rm -f "$1/nvidia-smi"
    printf '%s\n' "$1"
}

# project_copy DIR: what a clone has, as far as the scripts look.
project_copy() {
    mkdir -p "$1/scripts" "$1/backend" "$1/frontend" "$1/engine-contract"
    cp "$ROOT/engine-contract/VERSION" "$1/engine-contract/"
    cp "$ROOT/openaudio.sh" "$ROOT/setup-openaudio.sh" "$ROOT/.env.example" "$ROOT/docker-compose.yml" \
        "$ROOT/docker-compose.engine-sound.yml" "$ROOT/docker-compose.engine-shared.yml" "$1/"
    cp "$ROOT"/scripts/{common,cards,sound-engine,shared-engine,download-models,engine-models}.sh "$1/scripts/"
    cp "$ROOT/backend/Dockerfile" "$1/backend/"
    cp "$ROOT/frontend/Dockerfile.prod" "$1/frontend/"
}

finish() {
    if ((FAILURES > 0)); then
        echo "$FAILURES check(s) failed"
        exit 1
    fi
}
