#!/bin/bash
# Which NVIDIA card this install uses. Sourced after common.sh by setup-openaudio.sh, which chooses it, and by
# openaudio.sh, which looks again before a start; it only defines things.

# Memory in use, in MiB, that a desktop alone may hold; more means that something else works on the card.
CARD_IDLE_MIB=1024

# gpu_cards: a line `index|name|free MiB|idle or in use|UUID` per card; fails when the driver does not answer.
gpu_cards() {
    local apps cards index uuid free used name state
    cards="$(nvidia-smi --query-gpu=index,uuid,memory.free,memory.used,name --format=csv,noheader,nounits \
        2> /dev/null)" || return 1
    apps="$(nvidia-smi --query-compute-apps=gpu_uuid --format=csv,noheader 2> /dev/null)" || return 1
    while IFS=, read -r index uuid free used name; do
        [[ -n "$index" ]] || continue
        state=idle
        if grep -qF "${uuid# }" <<< "$apps" || ! [[ "${used# }" =~ ^[0-9]+$ ]] || ((used > CARD_IDLE_MIB)); then
            state="in use"
        fi
        printf '%s|%s|%s|%s|%s\n' "$index" "${name# }" "${free# }" "$state" "${uuid# }"
    done <<< "$cards"
}

# programs_on UUID: what computes on the card, for the message.
programs_on() {
    local apps
    apps="$(nvidia-smi --query-compute-apps=gpu_uuid,pid,process_name,used_memory --format=csv,noheader \
        2> /dev/null)" || return 0
    awk -F', *' -v uuid="$1" '$1 == uuid { printf "  process %s  %s  %s\n", $2, $3, $4 }' <<< "$apps"
}

# take_card CARD [STATE]: write the choice, and with it whether the card is shared on purpose.
take_card() {
    local shared=""
    [[ "${2:-idle}" == idle ]] || shared=true
    # A run that names the same card again keeps what was said about it.
    [[ -z "$shared" && "$(get_env_value GPU_DEVICE_ID)" == "$1" ]] || set_env_value GPU_SHARE_CARD "$shared"
    set_env_value GPU_DEVICE_ID "$1"
    # From here on the .env knows the engine (`engine_is_new`): the card was asked for once.
    ! engine_is_new || set_env_value ENGINE_IMAGE ""
}

# choose_card: fill GPU_DEVICE_ID, when it is empty or the engine is new to this .env. The only card is taken
# when it is idle; between several, and for one in use, a person decides. When nobody can, it stays empty, or
# setup stops: a wrong guess disturbs somebody's work.
choose_card() {
    local cards=() listed line index name free state answer old probe=0
    if [[ -n "${GPU_DEVICE_ID:-}" ]]; then
        take_card "$GPU_DEVICE_ID"
        return 0
    fi
    old="$(get_env_value GPU_DEVICE_ID)"
    if [[ "$old" == none ]] || { [[ -n "$old" ]] && ! engine_is_new; }; then
        return 0
    fi
    probe_gpu || probe=$?
    if ((probe == 1)); then
        take_card none
        log_info "GPU_DEVICE_ID=none: no NVIDIA card here"
        return 0
    fi
    if ! listed="$(gpu_cards)" || [[ -z "$listed" ]]; then
        die "the cards cannot be listed: ${GPU_PROBLEM:-nvidia-smi names none}. No card was written. Try again, or \
on a machine without one: GPU_DEVICE_ID=none ./setup-openaudio.sh"
    fi
    mapfile -t cards <<< "$listed"
    [[ -z "$old" ]] || log_info "The audio engine is new here and works on the card too. Until now: GPU_DEVICE_ID=$old"
    log_info "NVIDIA cards:"
    for line in "${cards[@]}"; do
        IFS='|' read -r index name free state _ <<< "$line"
        log_info "  $index  $name, $free MiB free, $state"
    done
    IFS='|' read -r index _ _ state _ <<< "${cards[0]}"
    if ((${#cards[@]} == 1)) && [[ "$state" == idle ]]; then
        take_card "$index"
        log_success "GPU_DEVICE_ID=$index, the only card"
        return 0
    fi
    answer=""
    ! is_interactive || answer="$(prompt_user "Card for OpenAudio (its number): " "")"
    if [[ -z "$answer" ]]; then
        [[ -z "$old" ]] || die "GPU_DEVICE_ID=$old is from before the audio engine, and nobody confirmed that card. \
Name one: GPU_DEVICE_ID=<number> ./setup-openaudio.sh"
        log_warn "No card chosen. Name one: GPU_DEVICE_ID=<number> ./setup-openaudio.sh"
        return 0
    fi
    for line in "${cards[@]}"; do
        IFS='|' read -r index _ _ state _ <<< "$line"
        [[ "$index" == "$answer" ]] || continue
        [[ "$state" == idle ]] || confirm "Card $index is in use. Take it all the same?" || die "no card chosen"
        take_card "$index" "$state"
        log_success "GPU_DEVICE_ID=$index"
        return 0
    done
    die "there is no card $answer"
}

# own_cards: the cards that this instance's running containers hold, one a line.
own_cards() {
    local ids
    mapfile -t ids < <(docker compose ps --status running -q ot-engine celery-gpu-worker)
    ((${#ids[@]} == 0)) || [[ -z "${ids[0]}" ]] || docker inspect --format \
        '{{range .HostConfig.DeviceRequests}}{{range .DeviceIDs}}{{println .}}{{end}}{{end}}' "${ids[@]}"
}

# require_free_card: before a start, long after setup looked. Nothing to ask when this instance works on the card
# already, or the operator shares it (GPU_SHARE_CARD).
require_free_card() {
    local card own listed index name free state uuid
    card="$(env_or_file GPU_DEVICE_ID)"
    [[ "$(env_or_file GPU_SHARE_CARD)" != true ]] || return 0
    own="$(own_cards)" || die "the running containers cannot be listed"
    listed="$(gpu_cards)" || die "nvidia-smi does not list the cards; nothing was started"
    while IFS='|' read -r index name free state uuid; do
        [[ "$card" == "$index" || "$card" == "$uuid" ]] || continue
        if [[ "$state" == idle ]] || grep -qxF -e "$index" -e "$uuid" <<< "$own"; then
            return 0
        fi
        log_error "Card $index ($name) is in use, $free MiB free:"
        programs_on "$uuid" >&2
        die "nothing was started. Wait for it, take another card (GPU_DEVICE_ID=<number> ./setup-openaudio.sh), or \
share this one: GPU_SHARE_CARD=true in .env"
    done <<< "$listed"
    die "there is no card $card (GPU_DEVICE_ID); nvidia-smi -L lists them"
}
