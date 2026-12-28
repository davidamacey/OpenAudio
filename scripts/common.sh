#!/bin/bash
# Shared functions of the OpenAudio shell scripts. Source it; it only defines things.
#
# .env is never sourced: it is data, read and written one KEY=VALUE line at a time.

# Colours only when the terminal shows them.
if [[ -t 2 ]]; then
    C_RED=$'\033[0;31m' C_GREEN=$'\033[0;32m' C_YELLOW=$'\033[1;33m' C_BLUE=$'\033[0;34m'
    C_BOLD=$'\033[1m' C_OFF=$'\033[0m'
else
    C_RED="" C_GREEN="" C_YELLOW="" C_BLUE="" C_BOLD="" C_OFF=""
fi

# Messages go to stderr, so a function's stdout is only its result.
log_info() { printf '%s[INFO]%s %s\n' "$C_BLUE" "$C_OFF" "$1" >&2; }
log_success() { printf '%s[OK]%s %s\n' "$C_GREEN" "$C_OFF" "$1" >&2; }
log_warn() { printf '%s[WARN]%s %s\n' "$C_YELLOW" "$C_OFF" "$1" >&2; }
log_error() { printf '%s[ERROR]%s %s\n' "$C_RED" "$C_OFF" "$1" >&2; }
log_header() { printf '\n%s=== %s ===%s\n\n' "$C_BOLD" "$1" "$C_OFF" >&2; }

die() {
    log_error "$1"
    exit 1
}

# A person can answer: stdin is a terminal, or (as with `curl ... | bash`) a terminal shows our messages and
# /dev/tty opens. ASSUME_YES=true turns prompting off.
is_interactive() {
    [[ "${ASSUME_YES:-false}" != true ]] || return 1
    [[ -t 0 ]] && return 0
    [[ -t 2 ]] && { : < /dev/tty; } 2> /dev/null
}

# prompt_user PROMPT [DEFAULT]: print the answer, or DEFAULT when nobody can answer or the answer is empty.
# Set PROMPT_SECRET=true to hide what is typed.
prompt_user() {
    local prompt="$1" default="${2:-}" answer=""
    if ! is_interactive; then
        printf '%s\n' "$default"
        return 0
    fi
    local flags=(-r)
    [[ "${PROMPT_SECRET:-false}" != true ]] || flags+=(-s)
    printf '%s' "$prompt" >&2
    if [[ -t 0 ]]; then
        read "${flags[@]}" answer || answer=""
    else
        read "${flags[@]}" answer < /dev/tty || answer=""
    fi
    [[ "${PROMPT_SECRET:-false}" != true ]] || printf '\n' >&2
    printf '%s\n' "${answer:-$default}"
}

# confirm PROMPT: yes with ASSUME_YES=true, no when nobody can answer.
confirm() {
    [[ "${ASSUME_YES:-false}" != true ]] || return 0
    local answer
    answer="$(prompt_user "$1 (y/N): " "n")"
    [[ "$answer" =~ ^[Yy] ]]
}

# generate_password [BYTES]: hex, so it is safe in .env, URLs and shell words.
generate_password() {
    local bytes="${1:-24}"
    if command -v openssl > /dev/null 2>&1; then
        openssl rand -hex "$bytes"
    else
        od -An -tx1 -N "$bytes" /dev/urandom | tr -d ' \n'
        printf '\n'
    fi
}

# get_env_value KEY [FILE]: the value of the last KEY line, read the way Compose reads .env
# (https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/#env-file-syntax):
# `=` or `:`, spaces around the value dropped; single quotes literal with \' escaped; double quotes with
# \n \r \t and \\ escapes; a comment after the closing quote, or after a space on an unquoted value, dropped.
# Not done: ${VAR} interpolation and values over several lines.
get_env_value() {
    local key="$1" file="${2:-.env}"
    [[ -f "$file" ]] || return 0
    # The single quote comes in as `sq`: not every awk reads \x27.
    KEY="$key" awk -v sq="'" '
        function quoted(s, q,    out, i, c, n) {
            out = ""
            for (i = 2; i <= length(s); i++) {
                c = substr(s, i, 1)
                if (c == q) return out
                if (c == "\\" && i < length(s)) {
                    n = substr(s, i + 1, 1)
                    if (q == sq) {
                        if (n == q) { out = out q; i++; continue }
                    } else if (n == "n") { out = out "\n"; i++; continue }
                    else if (n == "r") { out = out "\r"; i++; continue }
                    else if (n == "t") { out = out "\t"; i++; continue }
                    else if (n != "$") { out = out n; i++; continue }
                }
                out = out c
            }
            return out
        }
        {
            line = $0
            sub(/^[ \t]+/, "", line)
            k = ENVIRON["KEY"]
            if (substr(line, 1, length(k)) != k) next
            rest = substr(line, length(k) + 1)
            if (rest !~ /^[ \t]*[=:]/) next
            sub(/^[ \t]*[=:]/, "", rest)
            first = rest
            sub(/^[ \t]+/, "", first)
            first = substr(first, 1, 1)
            if (first == "\"" || first == sq) {
                sub(/^[ \t]+/, "", rest)
                value = quoted(rest, first)
            } else {
                if (match(rest, /[ \t]#/)) rest = substr(rest, 1, RSTART - 1)
                gsub(/^[ \t]+|[ \t]+$/, "", rest)
                value = rest
            }
        }
        END { print value }
    ' "$file"
}

# set_env_value KEY VALUE [FILE]: replace the KEY= line or append one. The value is written literally.
set_env_value() {
    local key="$1" value="$2" file="${3:-.env}" tmp
    [[ "$value" != *$'\n'* ]] || die "$key: a value cannot span lines"
    touch "$file"
    tmp="$(mktemp "${file}.XXXXXX")"
    # ENVIRON, not -v: awk -v would interpret backslashes in the value.
    KEY="$key" VALUE="$value" awk -F= '
        $1 == ENVIRON["KEY"] { if (!done) print ENVIRON["KEY"] "=" ENVIRON["VALUE"]; done = 1; next }
        { print }
        END { if (!done) print ENVIRON["KEY"] "=" ENVIRON["VALUE"] }
    ' "$file" > "$tmp"
    chmod 600 "$tmp"
    mv "$tmp" "$file"
}

# remove_env_value KEY [FILE]: drop every KEY line, also after `export`, which Compose allows. A comment stays.
remove_env_value() {
    local key="$1" file="${2:-.env}" tmp
    tmp="$(mktemp "${file}.XXXXXX")"
    KEY="$key" awk '
        {
            line = $0
            sub(/^[ \t]*(export[ \t]+)?/, "", line)
            k = ENVIRON["KEY"]
            if (substr(line, 1, length(k)) == k && substr(line, length(k) + 1) ~ /^[ \t]*[=:]/) next
            print
        }
    ' "$file" > "$tmp"
    chmod 600 "$tmp"
    mv "$tmp" "$file"
}

# Settings of an earlier version: transcription through a separate server. The audio engine transcribes.
RETIRED_SETTINGS=(TRANSCRIPTION_PROVIDER OPENTRANSCRIBE_URL OPENTRANSCRIBE_API_TOKEN OPENTRANSCRIBE_TIMEOUT_S)

# retired_settings [FILE]: the names of those that are still there, never a value.
retired_settings() {
    local key file="${1:-.env}"
    for key in "${RETIRED_SETTINGS[@]}"; do
        ! grep -Eq "^[[:space:]]*(export[[:space:]]+)?${key}[[:space:]]*[=:]" "$file" || printf '%s\n' "$key"
    done
}

require_docker() {
    command -v docker > /dev/null 2>&1 || die "docker is not installed: https://docs.docker.com/get-docker/"
    docker info > /dev/null 2>&1 || die "the Docker daemon is not reachable; start it and try again"
    docker compose version > /dev/null 2>&1 || die "the 'docker compose' plugin is not installed"
}

# env_or_file KEY: a setting as compose reads it, the shell's before .env's.
env_or_file() {
    local value="${!1:-}"
    [[ -n "$value" ]] || value="$(get_env_value "$1")"
    printf '%s\n' "$value"
}

# The card of the audio engine, and that of the GPU worker with the model that hears audio questions (Voxtral),
# as compose reads them.
engine_card() { card_setting ENGINE_GPU_DEVICE_ID; }
listen_card() { card_setting LISTEN_GPU_DEVICE_ID; }
card_setting() {
    local value
    value="$(env_or_file "$1")"
    [[ -n "$value" ]] || value="$(env_or_file GPU_DEVICE_ID)"
    printf '%s\n' "$value"
}

# Whether this install works on a card. Only the setting says so: a card that cannot be seen at the moment is
# a fault to report, never a machine without one.
uses_gpu() { [[ "$(env_or_file GPU_DEVICE_ID)" != none ]]; }

# probe_gpu: 0 when Docker can hand a card to a container, 1 on a machine without NVIDIA, and 2, with the
# reason in GPU_PROBLEM, when that cannot be told now.
probe_gpu() {
    local info=""
    GPU_PROBLEM=""
    # Read whole, not through `grep -q`: that closes the pipe early, and pipefail then reports a failure.
    if command -v docker > /dev/null 2>&1 && ! info="$(docker info 2> /dev/null)"; then
        GPU_PROBLEM="the Docker daemon does not answer"
    elif ! command -v nvidia-smi > /dev/null 2>&1; then
        [[ "${info,,}" == *nvidia* ]] || return 1
        GPU_PROBLEM="Docker has the NVIDIA runtime, but there is no nvidia-smi"
    elif ! nvidia-smi > /dev/null 2>&1; then
        GPU_PROBLEM="nvidia-smi fails"
    elif [[ "${info,,}" != *nvidia* ]]; then
        GPU_PROBLEM="Docker has no NVIDIA runtime (install the NVIDIA Container Toolkit)"
    fi
    [[ -z "$GPU_PROBLEM" ]] || return 2
}

require_gpu() {
    probe_gpu || die "the card cannot be used now: ${GPU_PROBLEM:-no NVIDIA driver here}. Nothing was changed. \
To run without a card: GPU_DEVICE_ID=none ./setup-openaudio.sh"
}

# A .env from before the audio engine. Its GPU_DEVICE_ID may be the 0 that .env.example had, which nobody chose.
engine_is_new() {
    [[ -f .env ]] && ! grep -qE '^[[:space:]]*ENGINE_IMAGE[[:space:]]*[=:]' .env
}

# What docker-compose.yml names while ENGINE_IMAGE is empty.
export NO_ENGINE_IMAGE=not-set.invalid/run-setup-openaudio

require_engine_image() {
    [[ -n "$(env_or_file ENGINE_IMAGE)" ]] \
        || die "no image of the audio engine is published for this version. Build one from the OpenTranscribe \
repository and run ENGINE_IMAGE=<its name> ./setup-openaudio.sh, or go on without a card: \
GPU_DEVICE_ID=none ./setup-openaudio.sh"
}

# The settings that starting the engine needs. Reading and stopping commands need none of them.
require_engine_settings() {
    uses_gpu || return 0
    if has_shared_engine; then
        # The card is the GPU worker's alone, and the engine's image is not ours to run.
        [[ -n "$(listen_card)" && "$(listen_card)" != none ]] \
            || die "no card chosen for the GPU worker: GPU_DEVICE_ID=<number> ./setup-openaudio.sh (nvidia-smi lists \
them), or GPU_DEVICE_ID=none to go without one"
        return 0
    fi
    if engine_is_new && [[ -z "${GPU_DEVICE_ID:-}" ]]; then
        die "this .env is from before the audio engine: run ./setup-openaudio.sh once, to choose its card"
    fi
    [[ "$(engine_card)" != none && "$(listen_card)" != none ]] \
        || die "ENGINE_GPU_DEVICE_ID and LISTEN_GPU_DEVICE_ID name cards. To run without a card: \
GPU_DEVICE_ID=none ./setup-openaudio.sh; without audio questions: LISTEN_LAYOUT=off ./setup-openaudio.sh"
    [[ -n "$(engine_card)" && -n "$(listen_card)" ]] \
        || die "no card chosen: GPU_DEVICE_ID=<number> ./setup-openaudio.sh (nvidia-smi lists them)"
    require_engine_image
}

# project_name: this instance's compose project, which also prefixes its containers and volumes. Compose's
# order: the shell's COMPOSE_PROJECT_NAME, then .env's, then `name:` in docker-compose.yml.
# https://docs.docker.com/compose/how-tos/project-name/
project_name() {
    local name
    name="$(env_or_file COMPOSE_PROJECT_NAME)"
    printf '%s\n' "${name:-openaudio}"
}

# COMPOSE_FILE names the overlay of published images; otherwise the images are built from the checkout.
uses_published_images() {
    [[ "$(env_or_file COMPOSE_FILE)" == *docker-compose.prod.yml* ]]
}

# has_overlay FILE: whether COMPOSE_FILE has it. add_overlay and remove_overlay change .env, last in the list.
has_overlay() { [[ ":$(env_or_file COMPOSE_FILE):" == *":$1:"* ]]; }
add_overlay() {
    local files
    files="$(get_env_value COMPOSE_FILE)"
    [[ ":$files:" == *":$1:"* ]] \
        || set_env_value COMPOSE_FILE "${files:-docker-compose.yml:docker-compose.override.yml}:$1"
}
remove_overlay() {
    local files
    files="$(get_env_value COMPOSE_FILE)"
    [[ ":$files:" != *":$1:"* ]] || set_env_value COMPOSE_FILE "${files//:$1/}"
}

# Whose audio engine it is: that of an OpenTranscribe stack (scripts/shared-engine.sh), or our own, which needs a card.
SHARED_OVERLAY=docker-compose.engine-shared.yml
has_shared_engine() { has_overlay "$SHARED_OVERLAY"; }
runs_own_engine() { uses_gpu && ! has_shared_engine; }

# host_path PATH: a folder on this machine as compose reads it in a volume, absolute: `~` is the home folder,
# and a relative path starts at the project folder, where every script runs.
host_path() {
    case "$1" in
        \~ | \~/*) printf '%s\n' "$HOME${1:1}" ;;
        /*) printf '%s\n' "$1" ;;
        *) printf '%s\n' "$PWD/${1#./}" ;;
    esac
}

# The folder of the audio engine's models. The scripts export it, so compose and they mean the same one.
engine_models_dir() {
    local dir
    dir="$(env_or_file ENGINE_MODELS_DIR)"
    host_path "${dir:-./engine_models}"
}

# The secret this app shows an audio engine, a file that compose mounts into both. Made once, never printed.
ENGINE_SECRET_FILE=secrets/ot_engine_client_openaudio

# ensure_engine_secret [FILE]
ensure_engine_secret() {
    local file="${1:-$ENGINE_SECRET_FILE}"
    if [[ ! -s "$file" ]]; then
        (
            umask 077
            mkdir -p "$(dirname "$file")"
            generate_password 32 | tr -d '\n' > "$file.part"
            mv "$file.part" "$file"
        )
        log_success "Generated the audio engine's secret ($file)"
    fi
    require_secret_owner "$file"
}

require_secret_owner() {
    local file="$1" owner
    [[ "$(id -u)" != 0 ]] || chown 1000:1000 "$file"
    # Compose mounts it with its owner and mode, and the containers run as uid 1000.
    owner="$(stat -c %u "$file")"
    [[ "$owner" == 1000 ]] || die "$file belongs to uid $owner and the containers read it as uid 1000. Nothing \
was started. Run: sudo chown 1000 $file   and then this command again."
}
