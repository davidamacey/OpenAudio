#!/bin/bash
# Which NVIDIA card this install uses. Sourced by setup-openaudio.sh after common.sh; it only defines things.

# Memory in use, in MiB, that a desktop alone may hold; more means that something else works on the card.
CARD_IDLE_MIB=1024

# gpu_cards: a line `index|name|free MiB|idle or in use` per card; nothing without a driver.
gpu_cards() {
    command -v nvidia-smi > /dev/null 2>&1 || return 0
    local apps cards index uuid free used name state
    cards="$(nvidia-smi --query-gpu=index,uuid,memory.free,memory.used,name --format=csv,noheader,nounits \
        2> /dev/null)" || return 0
    apps="$(nvidia-smi --query-compute-apps=gpu_uuid --format=csv,noheader 2> /dev/null)" || apps=""
    while IFS=, read -r index uuid free used name; do
        [[ -n "$index" ]] || continue
        state=idle
        if grep -qF "${uuid# }" <<< "$apps" || ! [[ "${used# }" =~ ^[0-9]+$ ]] || ((used > CARD_IDLE_MIB)); then
            state="in use"
        fi
        printf '%s|%s|%s|%s\n' "$index" "${name# }" "${free# }" "$state"
    done <<< "$cards"
}

# choose_card: fill an empty GPU_DEVICE_ID. The only card is taken when it is idle; between several, and for
# one in use, a person decides. It stays empty when nobody can: a wrong guess disturbs somebody's work.
choose_card() {
    [[ -z "$(get_env_value GPU_DEVICE_ID)" ]] || return 0
    local cards=() line index name free state answer
    mapfile -t cards < <(gpu_cards)
    if ((${#cards[@]} == 0)); then
        set_env_value GPU_DEVICE_ID none
        log_info "GPU_DEVICE_ID=none: no NVIDIA card here"
        return 0
    fi
    log_info "NVIDIA cards:"
    for line in "${cards[@]}"; do
        IFS='|' read -r index name free state <<< "$line"
        log_info "  $index  $name, $free MiB free, $state"
    done
    IFS='|' read -r index _ _ state <<< "${cards[0]}"
    if ((${#cards[@]} == 1)) && [[ "$state" == idle ]]; then
        set_env_value GPU_DEVICE_ID "$index"
        log_success "GPU_DEVICE_ID=$index, the only card"
        return 0
    fi
    answer=""
    ! is_interactive || answer="$(prompt_user "Card for OpenAudio (its number): " "")"
    if [[ -z "$answer" ]]; then
        log_warn "No card chosen. Name one: GPU_DEVICE_ID=<number> ./setup-openaudio.sh"
        return 0
    fi
    for line in "${cards[@]}"; do
        IFS='|' read -r index _ _ state <<< "$line"
        [[ "$index" == "$answer" ]] || continue
        [[ "$state" == idle ]] || confirm "Card $index is in use. Take it all the same?" || die "no card chosen"
        set_env_value GPU_DEVICE_ID "$index"
        log_success "GPU_DEVICE_ID=$index"
        return 0
    done
    die "there is no card $answer"
}
