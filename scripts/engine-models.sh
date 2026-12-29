#!/bin/bash
# Fill and check the audio engine's model store (ENGINE_MODELS_DIR). It is the only writer of that folder. The
# work is done by the engine's own command line in a container of ENGINE_IMAGE, without a GPU: it knows the
# model sets, their pinned files and their licences.
#
# Usage: ./scripts/engine-models.sh [options]
#   (none)      install what is missing: the sets the engine starts with, those of ENGINE_CAPABILITIES and
#               ENGINE_MODEL_SETS, and any set already there that is damaged or of another version
#   --choose    ask first which capabilities to add, and keep the answer in ENGINE_CAPABILITIES
#   --list      the capabilities, their sets, sizes, licences and state; changes nothing
#   --status    the state of the same sets as (none); exit 1 when one is not whole; changes nothing
#
# Licences are shown and accepted before anything is downloaded: type the answer, or name the licence in
# ENGINE_ACCEPT_LICENCES as --list prints it. A set whose licence restricts its use is marked, and is
# installed only when you ask for it.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
# shellcheck source=scripts/common.sh
source scripts/common.sh
# shellcheck source=scripts/sound-engine.sh
source scripts/sound-engine.sh

STACK=(--stack openaudio)
# The capabilities whose models the engine loads from a copy of its own making (`export-encoder`: text, alignment and
# gender models). Every install makes the copy where there is one to make; this finds a set that an earlier one left without.
WITH_COPY=" search_text word_align gender pii chat_rerank toxicity "

# The engine's `models` command; only its answer is on stdout.
engine_models() {
    docker compose --profile tools run --rm --no-deps -T engine-models "$@" < /dev/null
}

setting() { env_or_file "$1" | tr -d ' '; }

# Read once: CATALOG has `set, capabilities, bytes, use, licence token, accepted|pending` for every set of the
# stack, and STATES `set, state, reason`. The unused fields are `-`. The engine calls a set verified when its download is
# whole, also when it cannot load it because the copy is not there: that is `not_exported` here.
read_catalog() {
    local plain optional gated code=0 name
    plain="$(engine_models list "${STACK[@]}" --all --describe)"
    optional="$(engine_models list "${STACK[@]}" --all --optional --describe)"
    gated="$(engine_models list "${STACK[@]}" --all --gated --describe)"
    CATALOG="$({
        printf '%s\n%s\n' "$plain" "$optional" \
            | awk -F'\t' -v OFS='\t' 'NF { print $1, $2, $3, ($4 == "" ? "-" : $4), "-", "-" }'
        awk -F'\t' -v OFS='\t' 'NF { print $1, $5, $6, ($7 == "" ? "-" : $7), $2, $3 }' <<< "$gated"
    } | sort -u)"
    # 1: a set is not whole, which is what this script is for.
    STATES="$(engine_models status "${STACK[@]}" --all)" || code=$?
    [[ "$code" -le 1 && -n "$STATES" ]] || die "the engine image could not say which models are installed"
    while read -r name; do
        ! lacks_copy "$name" \
            || STATES="$(awk -F'\t' -v OFS='\t' -v s="$name" '$1 == s { $2 = "not_exported" } { print }' <<< "$STATES")"
    done < <(awk -F'\t' '$2 == "verified" { print $1 }' <<< "$STATES")
}

# lacks_copy SET: whether the engine needs a copy of the set and has none.
lacks_copy() {
    local names=() name
    IFS=, read -r -a names <<< "$(field "$1" 2)"
    for name in ${names[@]+"${names[@]}"}; do
        [[ "$WITH_COPY" != *" $name "* ]] || {
            ! compgen -G "$ENGINE_MODELS_DIR/encoder-native/$1/*/manifest.json" > /dev/null
            return
        }
    done
    return 1
}

# field SET N: a column of CATALOG.
field() { awk -F'\t' -v s="$1" -v n="$2" '$1 == s { print $n; exit }' <<< "$CATALOG"; }
state_of() { awk -F'\t' -v s="$1" '$1 == s { print $2; exit }' <<< "$STATES"; }

# The names of the sets a new install of the stack takes, or of the capabilities given.
default_sets() {
    local args=() name
    for name in "$@"; do args+=(--capability "$name"); done
    engine_models list "${STACK[@]}" ${args[@]+"${args[@]}"} | cut -f1 || return 1
    [[ $# -eq 0 ]] || engine_models list "${STACK[@]}" "${args[@]}" --gated | cut -f1
}

# The sets this install is to have, one a line: the engine's start, what the settings ask for, and what is
# there already. A licensed set that is there without an accepted licence was never asked for.
wanted_sets() {
    local capabilities=() names=() name state found
    IFS=, read -r -a capabilities <<< "$(setting ENGINE_CAPABILITIES)"
    IFS=, read -r -a names <<< "$(setting ENGINE_MODEL_SETS)"
    found="$(default_sets)" || return 1
    [[ -n "$found" ]] || die "the engine image names no model to start with"
    if ((${#capabilities[@]} > 0)); then
        found+=$'\n'"$(default_sets "${capabilities[@]}")" || return 1
    fi
    for name in ${names[@]+"${names[@]}"}; do
        [[ -n "$(field "$name" 1)" ]] || die "ENGINE_MODEL_SETS: the engine has no set $name (see --list)"
        found+=$'\n'"$name"
    done
    while IFS=$'\t' read -r name state _; do
        [[ "$state" == not_installed || "$(field "$name" 6)" == pending ]] || found+=$'\n'"$name"
    done <<< "$STATES"
    awk 'NF && !seen[$0]++' <<< "$found"
}

size() { numfmt --to=si --suffix=B "${1:-0}"; }

# describe SET: its size, licence and state on one line.
describe() {
    local use token
    use="$(field "$1" 4)" token="$(field "$1" 5)"
    printf '%s, %s%s%s, %s\n' "$1" "$(size "$(field "$1" 3)")" \
        "$([[ "$use" == - ]] || printf ', %s' "$use")" \
        "$([[ "$token" == - ]] || printf ', licence %s %s' "$token" "$(field "$1" 6)")" \
        "$(state_of "$1")"
}

# Every capability with its sets; `*` marks what the engine starts with.
show_catalog() {
    local start capability name mark
    start="$(default_sets)"
    while read -r capability; do
        mark=" "
        while read -r name; do
            ! grep -qxF "$name" <<< "$start" || mark="*"
        done < <(sets_of "$capability")
        printf '%s %s\n' "$mark" "$capability"
        while read -r name; do
            printf '      %s\n' "$(describe "$name")"
        done < <(sets_of "$capability")
    done < <(capabilities)
    printf '\n* installed in any case. A capability brings its default set; name another in ENGINE_MODEL_SETS.\n'
}

capabilities() { cut -f2 <<< "$CATALOG" | tr ',' '\n' | awk '$0 != "-" && NF && !seen[$0]++' | sort; }
sets_of() { awk -F'\t' -v c="$1" 'index("," $2 ",", "," c ",") { print $1 }' <<< "$CATALOG"; }

choose() {
    local current answer name names=()
    is_interactive || {
        log_info "Nobody to ask which capabilities to add: ENGINE_CAPABILITIES in .env decides."
        return 0
    }
    current="$(setting ENGINE_CAPABILITIES)"
    show_catalog >&2
    answer="$(prompt_user "Capabilities to add, comma-separated [${current:-none}]: " "$current")"
    answer="$(tr -d ' ' <<< "$answer")"
    [[ "$answer" != none ]] || answer=""
    IFS=, read -r -a names <<< "$answer"
    for name in ${names[@]+"${names[@]}"}; do
        grep -qxF "$name" <<< "$(capabilities)" || die "the engine has no capability $name"
    done
    set_env_value ENGINE_CAPABILITIES "$answer"
    export ENGINE_CAPABILITIES="$answer"
}

# Before any download: a licence nobody accepts stops the install, not a half-filled store.
accept_licences() {
    local name token accepted
    accepted=",$(setting ENGINE_ACCEPT_LICENCES),"
    for name in "$@"; do
        [[ "$(field "$name" 6)" == pending ]] || continue
        token="$(field "$name" 5)"
        if [[ "$accepted" == *",$token,"* ]]; then
            engine_models accept --set "$name" --accept-licence "$token" >&2
        elif is_interactive; then
            docker compose --profile tools run --rm --no-deps engine-models accept --set "$name" >&2 < /dev/tty
        else
            die "$name has a licence to accept: run this on a terminal, or add $token to ENGINE_ACCEPT_LICENCES"
        fi || die "the licence of $name was not accepted; nothing was downloaded"
    done
}

# install SET: the engine's own steps. Files that are there and whole are kept, so a second run goes on.
install() {
    local name="$1"
    log_info "Installing $name"
    engine_models pull --set "$name" >&2 || return 1
    engine_models convert --set "$name" >&2 || return 1
    if [[ "$name" == *-native ]]; then
        engine_models export-whisper --model "${name%-native}" >&2 || return 1
    else
        # Says so when the set has none. This app's own engine always has a card.
        engine_models export-encoder --set "$name" --device cuda >&2 || return 1
    fi
    engine_models verify --set "$name" >&2
}

fill() {
    local wanted=() missing=() failed=() name bytes=0 free dir
    mapfile -t wanted <<< "$1"
    for name in "${wanted[@]}"; do
        [[ "$(state_of "$name")" != verified ]] || continue
        missing+=("$name")
        [[ "$(state_of "$name")" == not_exported ]] || bytes=$((bytes + $(field "$name" 3)))
    done
    if ((${#missing[@]} == 0)); then
        log_success "All ${#wanted[@]} model sets of the engine are installed"
        return 0
    fi
    dir="$(engine_models_dir)"
    free="$(df -PB1 "$dir" | awk 'NR == 2 { print $4 }')"
    log_info "To install in $dir (converted copies take more room):"
    for name in "${missing[@]}"; do log_info "  $(describe "$name")"; done
    log_info "$(size "$bytes") to download, $(size "$free") free"
    ((bytes < free)) || die "not enough room in $dir (ENGINE_MODELS_DIR)"
    ! is_interactive || confirm "Install them now?" || die "cancelled"
    accept_licences "${missing[@]}"
    for name in "${missing[@]}"; do
        install "$name" || failed+=("$name")
    done
    ((${#failed[@]} == 0)) || die "not installed: ${failed[*]}. Run this again; whole files are kept."
    log_success "The engine's models are installed. A running engine loads them after: ./openaudio.sh restart ot-engine$(has_sound_engine && echo " $SOUND_SERVICE")"
}

show_status() {
    local name state bad=0
    while read -r name; do
        state="$(state_of "$name")"
        if [[ "$state" == verified ]]; then
            log_success "$name"
        else
            log_error "$name: ${state:-unknown to the engine}"
            bad=1
        fi
    done <<< "$1"
    return "$bad"
}

main() {
    local mode="${1:-fill}" wanted dir
    case "$mode" in
        --help | -h)
            sed -n '2,17p' scripts/engine-models.sh
            return
            ;;
        fill | --choose | --list | --status) ;;
        *) die "unknown option: $mode" ;;
    esac
    require_docker
    [[ -f .env ]] || die "no .env here; run ./setup-openaudio.sh first"
    ! has_shared_engine || die "the audio engine is OpenTranscribe's: its models are installed and removed in \
OpenTranscribe's model library (Settings, Transcription). The Models page here says which are missing"
    require_engine_image
    dir="$(engine_models_dir)"
    export ENGINE_MODELS_DIR="$dir"
    mkdir -p "$dir"
    # For the engine's record of who accepted a licence.
    OT_OPERATOR="$(id -un)" OT_OPERATOR_HOST="$(hostname)"
    export OT_OPERATOR OT_OPERATOR_HOST
    read_catalog
    case "$mode" in
        --list) show_catalog ;;
        --status)
            wanted="$(wanted_sets)"
            show_status "$wanted"
            ;;
        *)
            [[ "$mode" != --choose ]] || choose
            wanted="$(wanted_sets)"
            fill "$wanted"
            ;;
    esac
}

main "$@"
