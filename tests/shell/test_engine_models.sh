#!/bin/bash
# engine-models.sh against a fake engine image: which sets it installs, that a licence comes before any
# download, and that a person is told what is missing. The answers have the columns of `ot-engine models`.
set -euo pipefail
# shellcheck source=tests/shell/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
# shellcheck source=scripts/common.sh
source "$ROOT/scripts/common.sh"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export DOCKER_LOG="$tmp/docker.log" ENGINE_STATE="$tmp/state"
fake_docker "$tmp/bin"
mv "$tmp/bin/docker" "$tmp/bin/plain-docker"
cat > "$tmp/bin/docker" << 'FAKE'
#!/bin/bash
[[ "$*" == "compose --profile tools run --rm --no-deps -T engine-models "* ]] || exec plain-docker "$@"
shift 8
echo "$*" >> "$DOCKER_LOG"
row() { printf '%s\n' "$(printf '%s\t' "$@" | sed 's/\t$//')"; }
case "$*" in
    "list --stack openaudio") printf 'turbo-native\ndiar\n' ;;
    "list --stack openaudio --capability events") echo ced ;;
    "list --stack openaudio --capability search_text") echo embed ;;
    "list --stack openaudio --capability search_text --gated") ;;
    "list --stack openaudio --capability events --gated") ;;
    "list --stack openaudio --capability separation") echo t5 ;;
    "list --stack openaudio --capability separation --gated") printf 'sam\tcustom-terms\n' ;;
    "list --stack openaudio --all --describe")
        row turbo-native transcription 1600000000
        row diar speakers 40000000
        ;;
    "list --stack openaudio --all --optional --describe")
        row ced events 330000000
        row t5 - 220000000
        row old-native transcription 90000000
        row embed search_text 92000000
        ;;
    "list --stack openaudio --all --gated --describe")
        row sam sam@123456789abc "$(grep -qx sam "$ENGINE_STATE.accepted" 2> /dev/null && echo accepted || echo pending)" \
            absent separation 3000000000 custom-terms
        ;;
    "status --stack openaudio --all")
        cat "$ENGINE_STATE"
        exit "${ENGINE_STATUS_EXIT:-1}"
        ;;
    "accept --set sam --accept-licence sam@123456789abc") echo sam >> "$ENGINE_STATE.accepted" ;;
    "pull --set ${PULL_FAIL:-none}") exit 1 ;;
    "export-encoder --set "*" --device cuda") ;;
    pull\ * | convert\ * | export-whisper\ * | verify\ *) ;;
    *)
        echo "unexpected: $*" >&2
        exit 2
        ;;
esac
FAKE
chmod +x "$tmp/bin/docker"

project="$tmp/project"
project_copy "$project"
cp "$project/.env.example" "$project/.env"
set_env_value ENGINE_IMAGE example/engine:1 "$project/.env"
unset ENGINE_CAPABILITIES ENGINE_MODEL_SETS ENGINE_ACCEPT_LICENCES ENGINE_MODELS_DIR ENGINE_IMAGE GPU_DEVICE_ID HF_TOKEN

# states SET=STATE...: what is on disk; a set that is not named is not installed.
states() {
    local set given
    rm -f "$ENGINE_STATE.accepted"
    for set in turbo-native diar ced t5 old-native embed sam; do
        given=not_installed
        for pair in "$@"; do [[ "$pair" != "$set="* ]] || given="${pair#*=}"; done
        printf '%s\t%s\twhy\n' "$set" "$given"
    done > "$ENGINE_STATE"
}
run() {
    local vars=()
    while [[ "${1:-}" == *=* ]]; do
        vars+=("$1")
        shift
    done
    : > "$DOCKER_LOG"
    status=0
    output="$(env ${vars[@]+"${vars[@]}"} ASSUME_YES=true "$project/scripts/engine-models.sh" "$@" 2>&1 < /dev/null)" \
        || status=$?
}
did() { { grep -E "^($1) " "$DOCKER_LOG" || true; } | paste -sd'|'; }

states
run
check "a new install succeeds" 0 "$status"
check "it takes what the engine starts with, step by step" \
    "pull --set turbo-native|convert --set turbo-native|export-whisper --model turbo|verify --set turbo-native|pull --set diar|convert --set diar|verify --set diar" \
    "$(did 'pull|convert|export-whisper|verify')"
check_contains "and says the size first" "1.7GB to download" "$output"
check "the store is made" yes "$([[ -d "$project/engine_models" ]] && echo yes)"

states turbo-native=verified diar=verified
run
check "nothing is installed twice" "" "$(did 'pull|verify')"
check_contains "and it says so" "All 2 model sets" "$output"
run ENGINE_CAPABILITIES=events
check "a capability adds its set" "pull --set ced" "$(did pull)"
run ENGINE_MODEL_SETS=old-native
check "a named set is added" "pull --set old-native" "$(did pull)"
run ENGINE_MODEL_SETS=no-such-set
check "an unknown set is refused" 1 "$status"
check "before anything is downloaded" "" "$(did pull)"
set_env_value ENGINE_CAPABILITIES events "$project/.env"
run
check "the setting in .env counts" "pull --set ced" "$(did pull)"
set_env_value ENGINE_CAPABILITIES "" "$project/.env"

# A text model, which the engine loads from a copy.
run ENGINE_CAPABILITIES=search_text
check "its copy is made before it is verified" "convert --set embed|export-encoder --set embed --device cuda|verify --set embed" \
    "$(did 'convert|export-encoder|verify')"
states turbo-native=verified diar=verified embed=verified
run --status
check "a set without its copy is not whole" 1 "$status"
check_contains "and it says why" "embed: not_exported" "$output"
run
check "the next install makes it" "export-encoder --set embed --device cuda" "$(did export-encoder)"
check_contains "and counts nothing to download" "0B to download" "$output"
mkdir -p "$project/engine_models/encoder-native/embed/1"
echo '{}' > "$project/engine_models/encoder-native/embed/1/manifest.json"
run
check "and then nothing is left to do" "" "$(did 'pull|export-encoder|verify')"

states turbo-native=verified diar=verified old-native=failed sam=failed
run
check "a damaged set is installed again, a licensed one nobody accepted is not" "pull --set old-native" "$(did pull)"

# A licence.
states turbo-native=verified diar=verified
run ENGINE_CAPABILITIES=separation
check "a licence nobody accepted stops the install" 1 "$status"
check "before anything is downloaded" "" "$(did 'pull|accept')"
check_contains "it names the licence" "sam@123456789abc" "$output"
check_contains "and that the use is restricted" "custom-terms" "$output"
run ENGINE_CAPABILITIES=separation ENGINE_ACCEPT_LICENCES=sam@123456789abc
check "a licence accepted by name comes before every download" \
    "accept --set sam --accept-licence sam@123456789abc|pull --set t5|pull --set sam" "$(did 'pull|accept')"
states turbo-native=verified diar=verified
run ENGINE_CAPABILITIES=separation ENGINE_ACCEPT_LICENCES=sam@000000000000
check "another version of it does not count" 1 "$status"

# What went wrong is said.
states
run PULL_FAIL=turbo-native
check "a failed download fails" 1 "$status"
check_contains "it is named" "not installed: turbo-native" "$output"
check "the others are installed" 1 "$(grep -c '^verify --set diar' "$DOCKER_LOG" || true)"
run ENGINE_STATUS_EXIT=2
check "an engine image that cannot answer fails" 1 "$status"
check "and installs nothing" "" "$(did pull)"

states turbo-native=verified diar=stale
run --status
check "the status fails on a set that is not whole" 1 "$status"
check_contains "and names it" "diar: stale" "$output"
check "it changes nothing" "" "$(did 'pull|accept|verify')"
states turbo-native=verified diar=verified
run ENGINE_STATUS_EXIT=0 --status
check "a whole store passes" 0 "$status"
run --list
check_contains "the list has every capability" "  events" "$output"
check_contains "marks what is always there" "* speakers" "$output"
check_contains "and shows a restricted licence" "sam, 3.0GB, custom-terms, licence sam@123456789abc pending" "$output"
set_env_value ENGINE_MODELS_DIR "$TILDE/engine-store" "$project/.env"
run HOME="$tmp/home" ENGINE_STATUS_EXIT=0 --status
check "a store in the home folder is made there" "yes no" \
    "$([[ -d "$tmp/home/engine-store" ]] && echo yes) $([[ -e "$project/~" ]] && echo yes || echo no)"
set_env_value ENGINE_IMAGE "" "$project/.env"
run
check "without an engine image it stops" 1 "$status"
check_contains "and says so" "no image of the audio engine is published" "$output"
check "before it runs anything" "" "$(cat "$DOCKER_LOG" | grep -v -e '^info' -e '^compose version' || true)"
run --no-such-option
check "an unknown option is refused" 1 "$status"
finish
