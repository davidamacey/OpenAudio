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

# get_env_value KEY [FILE]: the value of the last KEY= line, without surrounding quotes.
get_env_value() {
    local key="$1" file="${2:-.env}" value=""
    [[ -f "$file" ]] || return 0
    value="$(KEY="$key" awk -F= '$1 == ENVIRON["KEY"] { v = substr($0, length($1) + 2) } END { print v }' "$file")"
    value="${value#\"}"
    printf '%s\n' "${value%\"}"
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

# An NVIDIA card with a working driver, and Docker able to hand it to a container.
has_gpu() {
    command -v nvidia-smi > /dev/null 2>&1 \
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
