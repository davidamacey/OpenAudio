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

require_docker() {
    command -v docker > /dev/null 2>&1 || die "docker is not installed: https://docs.docker.com/get-docker/"
    docker info > /dev/null 2>&1 || die "the Docker daemon is not reachable; start it and try again"
    docker compose version > /dev/null 2>&1 || die "the 'docker compose' plugin is not installed"
}

# An NVIDIA card with a working driver, Docker able to hand it to a container, and leave to use it.
has_gpu() {
    [[ "${GPU_DEVICE_ID:-$(get_env_value GPU_DEVICE_ID)}" != none ]] \
        && command -v nvidia-smi > /dev/null 2>&1 \
        && nvidia-smi > /dev/null 2>&1 \
        && docker info 2> /dev/null | grep -qi nvidia
}

# project_name: this instance's compose project, which also prefixes its containers and volumes. Compose's
# order: the shell's COMPOSE_PROJECT_NAME, then .env's, then `name:` in docker-compose.yml.
# https://docs.docker.com/compose/how-tos/project-name/
project_name() {
    local name="${COMPOSE_PROJECT_NAME:-$(get_env_value COMPOSE_PROJECT_NAME)}"
    printf '%s\n' "${name:-openaudio}"
}

# COMPOSE_FILE names the overlay of published images; otherwise the images are built from the checkout.
uses_published_images() {
    [[ "${COMPOSE_FILE:-$(get_env_value COMPOSE_FILE)}" == *docker-compose.prod.yml* ]]
}

# The folder of the audio engine's models, as compose reads it.
engine_models_dir() {
    local dir="${ENGINE_MODELS_DIR:-$(get_env_value ENGINE_MODELS_DIR)}"
    printf '%s\n' "${dir:-./engine_models}"
}

# The secret this app shows the audio engine, a file that compose mounts into both. Made once, never printed.
ENGINE_SECRET_FILE=secrets/ot_engine_client_openaudio

ensure_engine_secret() {
    local file="$ENGINE_SECRET_FILE"
    if [[ ! -s "$file" ]]; then
        (
            umask 077
            mkdir -p "$(dirname "$file")"
            generate_password 32 | tr -d '\n' > "$file.part"
            mv "$file.part" "$file"
        )
        [[ "$(id -u)" != 0 ]] || chown 1000:1000 "$file"
        log_success "Generated the audio engine's secret ($file)"
    fi
    # Compose mounts it with its owner and mode, and the containers run as uid 1000.
    [[ "$(stat -c %u "$file")" == 1000 ]] \
        || log_warn "$file is not owned by uid 1000, so the containers cannot read it: sudo chown 1000 $file"
}
