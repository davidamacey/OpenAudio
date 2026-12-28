#!/bin/bash
# A second audio engine, for sounds only, on a card of its own (docker-compose.engine-sound.yml). Sourced after
# common.sh and cards.sh by setup-openaudio.sh, which adds or removes it, and by openaudio.sh, which looks again
# before a start; it only defines things.

SOUND_OVERLAY=docker-compose.engine-sound.yml
SOUND_SERVICE=ot-engine-sound
SOUND_SECRET_FILE=secrets/ot_engine_client_openaudio_sound

# sound_card: the card of the second engine; empty means one engine.
sound_card() {
    local card
    card="$(env_or_file ENGINE_SOUND_GPU_DEVICE_ID)"
    [[ "$card" == none ]] || printf '%s\n' "$card"
}

has_sound_engine() { has_overlay "$SOUND_OVERLAY"; }

# same_card A B: whether two settings, each a number or a UUID, name one card. Stops when that cannot be told.
same_card() {
    local first second
    [[ "$1" != "$2" ]] || return 0
    first="$(card_facts "$1")" || first=""
    second="$(card_facts "$2")" || second=""
    [[ -n "$first" && -n "$second" ]] \
        || die "nvidia-smi does not list both cards $1 and $2, so nobody can tell whether they are two. Nothing was changed."
    [[ "${first%|*}" == "${second%|*}" ]]
}

# require_a_second_card: two engines on one card are refused. Neither counts the memory the other takes.
require_a_second_card() {
    local sound engine
    sound="$(sound_card)" engine="$(engine_card)"
    [[ -n "$sound" && -n "$engine" && "$engine" != none ]] || return 0
    uses_gpu || return 0
    ! same_card "$sound" "$engine" \
        || die "ENGINE_SOUND_GPU_DEVICE_ID=$sound is the audio engine's own card, and two engines do not share one. \
Name another card, or ENGINE_SOUND_GPU_DEVICE_ID=none: one engine then does everything, by turns."
}

# choose_sound_engine: make COMPOSE_FILE what ENGINE_SOUND_GPU_DEVICE_ID says.
choose_sound_engine() {
    local card
    card="$(sound_card)"
    if [[ -n "$card" ]] && has_shared_engine; then
        log_warn "ENGINE_SOUND_GPU_DEVICE_ID=$card has no effect with a shared engine, which does this work too, and was emptied."
        card=""
    elif [[ -n "$card" ]] && ! uses_gpu; then
        log_warn "ENGINE_SOUND_GPU_DEVICE_ID=$card has no effect with GPU_DEVICE_ID=none, and was emptied."
        card=""
    fi
    set_env_value ENGINE_SOUND_GPU_DEVICE_ID "$card"
    if [[ -n "$card" ]]; then
        add_overlay "$SOUND_OVERLAY"
        log_success "A second audio engine, for noise removal and extraction, on card $card"
    elif has_sound_engine; then
        remove_overlay "$SOUND_OVERLAY"
        log_info "One audio engine does everything. ./openaudio.sh start removes the second one."
    fi
}

# require_sound_engine: before a start, what a hand in .env may have changed since setup.
require_sound_engine() {
    local card again="run ./setup-openaudio.sh"
    card="$(sound_card)"
    if ! has_sound_engine; then
        [[ -z "$card" ]] || die "ENGINE_SOUND_GPU_DEVICE_ID=$card, but COMPOSE_FILE has no $SOUND_OVERLAY: $again"
        return 0
    fi
    uses_gpu || die "the second audio engine needs a card, and GPU_DEVICE_ID is none: $again"
    [[ -n "$card" ]] || die "COMPOSE_FILE has $SOUND_OVERLAY, but ENGINE_SOUND_GPU_DEVICE_ID names no card: $again"
    require_a_second_card
    case "$(env_or_file LISTEN_LAYOUT)" in
        off | off_*) ;;
        *)
            ! same_card "$card" "$(listen_card)" \
                || die "audio questions (Voxtral) and the second audio engine have the same card $card: $again"
            ;;
    esac
}

# engine_containers SERVICE [docker ps options]: the ids of an engine of this instance, also when COMPOSE_FILE no
# longer has it and compose does not know it any more.
engine_containers() {
    local service="$1"
    shift
    docker ps -q "$@" --filter "label=com.docker.compose.project=$(project_name)" \
        --filter "label=com.docker.compose.service=$service"
}

ensure_sound_secret() {
    ! has_sound_engine || ensure_engine_secret "$SOUND_SECRET_FILE"
}

# drop_old_engines: one that COMPOSE_FILE no longer has would keep its card and its memory.
drop_old_engines() {
    has_sound_engine || drop_engine "$SOUND_SERVICE"
    ! has_shared_engine || drop_engine ot-engine
}

drop_engine() {
    local ids
    mapfile -t ids < <(engine_containers "$1" --all)
    ((${#ids[@]} > 0)) || return 0
    log_info "Removing our own audio engine $1, which COMPOSE_FILE no longer has"
    docker stop --time 30 "${ids[@]}" > /dev/null
    docker rm "${ids[@]}" > /dev/null
}
