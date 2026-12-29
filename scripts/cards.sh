#!/bin/bash
# Which NVIDIA cards this install uses, and whether the model for audio questions has room beside the audio engine.
# Sourced after common.sh by setup-openaudio.sh, which chooses, and by openaudio.sh, which looks again before a
# start; it only defines things.

# Memory in use, in MiB, that a desktop alone may hold; more means that something else works on the card.
CARD_IDLE_MIB=1024

# What the model that hears audio questions (Voxtral) gets of a card, in GB: the one number behind the layout,
# the GPU worker's cap and the engine's reservation. AN ESTIMATE: the catalog says 10.5 GB, and the cache grows
# with the length of the audio. Replace it by the peak measured on a real stack, never to make a layout fit.
LISTEN_RESERVE_GB=11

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
    # Beside a shared engine the card is the GPU worker's, as it was before there was an engine.
    if [[ "$old" == none ]] || { [[ -n "$old" ]] && { has_shared_engine || ! engine_is_new; }; }; then
        return 0
    fi
    if [[ -n "${ENGINE_GPU_DEVICE_ID:-}" && -n "${LISTEN_GPU_DEVICE_ID:-}" ]]; then
        take_card "$ENGINE_GPU_DEVICE_ID"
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
        if has_shared_engine; then
            take_card none
            log_warn "GPU_DEVICE_ID=none: the shared engine needs no card here, but the GPU worker does, for audio questions,"
            log_warn "and search by description. Name one: GPU_DEVICE_ID=<number> ./setup-openaudio.sh"
            return 0
        fi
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
    local ids services=(celery-gpu-worker)
    has_shared_engine || services=(ot-engine "${services[@]}")
    mapfile -t ids < <(docker compose ps --status running -q "${services[@]}" && engine_containers "$SOUND_SERVICE")
    ((${#ids[@]} == 0)) || [[ -z "${ids[0]}" ]] || docker inspect --format \
        '{{range .HostConfig.DeviceRequests}}{{range .DeviceIDs}}{{println .}}{{end}}{{end}}' "${ids[@]}"
}

# require_free_cards: before a start, long after setup looked. Nothing to ask when this instance works on the card
# already, or the operator shares it (GPU_SHARE_CARD).
require_free_cards() {
    local own listed
    [[ "$(env_or_file GPU_SHARE_CARD)" != true ]] || return 0
    own="$(own_cards)" || die "the running containers cannot be listed"
    listed="$(gpu_cards)" || die "nvidia-smi does not list the cards; nothing was started"
    has_shared_engine || require_free_card "$(engine_card)" "$own" "$listed"
    require_free_card "$(listen_card)" "$own" "$listed"
    ! has_sound_engine || require_free_card "$(sound_card)" "$own" "$listed" ENGINE_SOUND_GPU_DEVICE_ID
}

# require_free_card CARD OWN LISTED [SETTING]: the answers of own_cards and gpu_cards; SETTING chooses the card.
require_free_card() {
    local card="$1" own="$2" listed="$3" index name free state uuid
    while IFS='|' read -r index name free state uuid; do
        [[ "$card" == "$index" || "$card" == "$uuid" ]] || continue
        if [[ "$state" == idle ]] || grep -qxF -e "$index" -e "$uuid" <<< "$own"; then
            return 0
        fi
        log_error "Card $index ($name) is in use, $free MiB free:"
        programs_on "$uuid" >&2
        die "nothing was started. Wait for it, take another card (${4:-GPU_DEVICE_ID}=<number> ./setup-openaudio.sh), or \
share this one: GPU_SHARE_CARD=true in .env"
    done <<< "$listed"
    die "there is no card $card (GPU_DEVICE_ID, ENGINE_GPU_DEVICE_ID, LISTEN_GPU_DEVICE_ID, ENGINE_SOUND_GPU_DEVICE_ID); nvidia-smi -L lists them"
}

# listen_layout ENGINE_CARD ENGINE_MIB NEED_MIB LISTEN_CARD LISTEN_MIB [SOUND_CARD]: where Voxtral runs beside the
# audio engine. ENGINE_MIB is the usable memory of the engine's card and NEED_MIB what its stack takes of it,
# LISTEN_MIB the memory of the card chosen for Voxtral, all in MiB and empty when unknown; SOUND_CARD is the card
# of a separation model, which takes all it finds there. It asks nothing and changes nothing. Prints
#   own               two cards, each its own
#   shared            one card, LISTEN_RESERVE_GB of it always kept for Voxtral
#   off_no_room       the memory is not enough
#   off_need_unknown  one card, and what the engine needs of it is not known
#   off_sound_card    the card is the separation model's
listen_layout() {
    local engine_card="$1" engine_mib="$2" need_mib="$3" listen_card="$4" listen_mib="$5" sound_card="${6:-}"
    local reserve_mib=$((LISTEN_RESERVE_GB * 1024))
    if [[ -n "$sound_card" && "$listen_card" == "$sound_card" ]]; then
        echo off_sound_card
    elif [[ "$listen_card" != "$engine_card" ]]; then
        if [[ -z "$listen_mib" ]] || ((listen_mib >= reserve_mib)); then echo own; else echo off_no_room; fi
    elif [[ -z "$engine_mib" || -z "$need_mib" ]]; then
        echo off_need_unknown
    elif ((engine_mib - reserve_mib >= need_mib)); then
        echo shared
    else
        echo off_no_room
    fi
}

# card_facts CARD: `UUID|total MiB` of a card given by its number or UUID, the size empty when the driver does not
# tell it; nothing when the card is not listed.
card_facts() {
    nvidia-smi --query-gpu=index,uuid,memory.total --format=csv,noheader,nounits 2> /dev/null \
        | awk -F', *' -v card="$1" '$1 == card || $2 == card { print $2 "|" ($3 ~ /^[0-9]+$/ ? $3 : "") }'
}

# engine_memory: `usable|needed` MiB as the engine itself counts them, for its stack on its card: what it always
# holds and its speech model at full speed. Its other models take turns in the rest. Fails when the engine
# cannot be asked, or answers in another form than `ot-engine config check` has.
engine_memory() {
    local ask=(docker compose --profile tools run --rm --no-deps -T) effective answer
    # Without a reservation of an earlier run, which would count as needed.
    effective="$("${ask[@]}" -e OT_ENGINE__GPU__RESERVED_EXTERNAL_MB=0 engine-config \
        print --effective --opened-card < /dev/null)" || return 1
    answer="$("${ask[@]}" engine-config check /dev/stdin <<< "$effective")" || return 1
    answer="$(sed -nE 's/^vram budget: ([0-9]+) of ([0-9]+) MB committed(, ([0-9]+) MB with the lazy Whisper loaded)?$/\2|\1|\4/p' \
        <<< "$answer")"
    [[ "$answer" =~ ^([0-9]+)\|([0-9]+)\|([0-9]*)$ ]] || return 1
    printf '%s|%s\n' "${BASH_REMATCH[1]}" "${BASH_REMATCH[3]:-${BASH_REMATCH[2]}}"
}

# engine_limit: the most the engine may take of its card (docs/engine.md, Memory); empty without a limit.
engine_limit() { env_or_file OT_ENGINE__GPU__VRAM_BUDGET_MB; }

# reserve_beside_limit TOTAL_MIB LIMIT_MIB: what of LISTEN_RESERVE_GB, in MiB, the engine has to leave out of its limit,
# because the rest of the card has no room for it. All of it without a limit.
reserve_beside_limit() {
    local reserve=$((LISTEN_RESERVE_GB * 1024)) beside=0
    if [[ "$1" =~ ^[0-9]+$ && "$2" =~ ^[0-9]+$ ]]; then
        # The driver keeps about 3 % of a card for itself.
        beside=$(($1 * 96 / 100 - $2))
    fi
    if ((beside <= 0)); then
        echo "$reserve"
    elif ((beside >= reserve)); then
        echo 0
    else
        echo $((reserve - beside))
    fi
}

# choose_listen_layout [--no-engine]: work out LISTEN_LAYOUT and write it with the two limits it needs. With
# --no-engine (no image or models yet) the engine is not asked; what an earlier run found then stays, unless this
# one names a card.
choose_listen_layout() {
    local chosen engine listen sound engine_facts listen_facts memory="" layout reserve
    chosen="$(get_env_value LISTEN_LAYOUT)"
    # What was found beside a shared engine says nothing of our own.
    [[ "$chosen" != off_shared_engine ]] || chosen=""
    engine="$(engine_card)" listen="$(listen_card)"
    if ! uses_gpu; then
        [[ "$chosen" == off ]] || chosen=""
        write_listen_layout "$chosen"
        return 0
    fi
    [[ -n "$engine" && -n "$listen" ]] || return 0
    if [[ "$chosen" == off ]]; then
        write_listen_layout off
        log_info "Audio questions (Voxtral) stay switched off. To have setup decide: LISTEN_LAYOUT=auto ./setup-openaudio.sh"
        return 0
    fi
    if has_shared_engine; then
        layout="$(layout_beside_shared_engine "$listen" "$(card_facts "$listen")")"
        write_listen_layout "$layout"
        report_listen_layout "$layout" ""
        return 0
    fi
    # The card of the second audio engine, on an install that has one.
    sound="$(sound_card)"
    engine_facts="$(card_facts "$engine")" || engine_facts=""
    listen_facts="$(card_facts "$listen")" || listen_facts=""
    # One card has a number and a UUID: only the UUIDs tell two cards apart.
    if [[ -n "$engine_facts" && -n "$listen_facts" ]]; then
        engine="${engine_facts%|*}" listen="${listen_facts%|*}"
        [[ -z "$sound" ]] || sound="$(card_facts "$sound" | cut -d'|' -f1)"
    elif [[ "$engine" != "$listen" ]]; then
        log_warn "nvidia-smi does not list both cards, so they count as one."
        listen="$engine"
    fi
    if [[ "$engine" == "$listen" ]]; then
        if [[ "${1:-}" != --no-engine ]]; then
            memory="$(engine_memory)" || memory=""
        elif [[ "$chosen" == shared || "$chosen" == off_* ]] \
            && [[ -z "${GPU_DEVICE_ID:-}${ENGINE_GPU_DEVICE_ID:-}${LISTEN_GPU_DEVICE_ID:-}" ]]; then
            return 0
        fi
    fi
    reserve="$(reserve_beside_limit "${engine_facts#*|}" "$(engine_limit)")"
    # What the engine and Voxtral have together: also what lies outside the engine's limit.
    [[ -z "$memory" ]] || memory="$((${memory%|*} + LISTEN_RESERVE_GB * 1024 - reserve))|${memory#*|}"
    layout="$(listen_layout "$engine" "${memory%|*}" "${memory#*|}" "$listen" "${listen_facts#*|}" "$sound")"
    write_listen_layout "$layout" "$reserve"
    report_listen_layout "$layout" "$memory"
}

# layout_beside_shared_engine CARD FACTS: as listen_layout, for the card chosen for Voxtral and its card_facts, and
#   off_shared_engine  the shared engine works on that card, or its card is not known
# That engine plans its memory without us, so nothing on its card can be kept for Voxtral.
layout_beside_shared_engine() {
    local uuid="${2%|*}" cards card
    cards="$(shared_engine_cards)" || cards=all
    [[ -n "$uuid" ]] || cards=all
    while read -r card; do
        [[ -n "$card" ]] || continue
        if [[ "$card" == all || "$(card_facts "$card" | cut -d'|' -f1)" == "$uuid" ]]; then
            echo off_shared_engine
            return 0
        fi
    done <<< "$cards"
    listen_layout "" "" "" "$1" "${2#*|}"
}

# report_listen_layout LAYOUT MEMORY: MEMORY as engine_memory gives it, empty when it was not asked.
report_listen_layout() {
    local layout="$1" memory="$2"
    case "$layout" in
        own) log_success "Audio questions (Voxtral) have a card of their own" ;;
        shared)
            log_success "Audio questions (Voxtral) share the engine's card: $LISTEN_RESERVE_GB GB of it are always kept for them"
            ;;
        off_no_room)
            log_warn "Audio questions (Voxtral) are off: they need $LISTEN_RESERVE_GB GB of a card."
            [[ -z "$memory" ]] || log_warn "The card has ${memory%|*} MiB, and the audio engine needs ${memory#*|} of them."
            ;;
        off_need_unknown)
            log_warn "Audio questions (Voxtral) are off: the audio engine could not be asked how much of the card it needs."
            log_warn "Run ./setup-openaudio.sh again, without --env-only, once its image and models are here."
            ;;
        off_sound_card)
            log_warn "Audio questions (Voxtral) are off: their card is the one for separation. Name another in LISTEN_GPU_DEVICE_ID."
            ;;
        off_shared_engine)
            log_warn "Audio questions (Voxtral) are off: OpenTranscribe's engine works on their card, or does not run now to say"
            log_warn "which card it has. Name another one: LISTEN_GPU_DEVICE_ID=<number> ./setup-openaudio.sh"
            ;;
    esac
    [[ "$layout" != off_* ]] || log_info "Text questions work all the same, with a text model at TEXT_LLM_URL."
}

# write_listen_layout LAYOUT [RESERVE_MIB]: the layout, and the worker's cap and the engine's reservation: both, or
# neither. A reservation of 0 is one too: the engine's limit already leaves the room. A cap that somebody set without a
# reservation is theirs, and stays.
write_listen_layout() {
    set_env_value LISTEN_LAYOUT "$1"
    if [[ "$1" == shared ]]; then
        [[ -n "$(get_env_value ENGINE_RESERVED_EXTERNAL_MB)" || -z "$(get_env_value GPU_MEMORY_LIMIT_GB)" ]] \
            || log_warn "GPU_MEMORY_LIMIT_GB in .env is replaced: on a shared card it goes with the engine's reservation."
        set_env_value GPU_MEMORY_LIMIT_GB "$LISTEN_RESERVE_GB"
        set_env_value ENGINE_RESERVED_EXTERNAL_MB "$2"
    elif [[ -n "$(get_env_value ENGINE_RESERVED_EXTERNAL_MB)" ]]; then
        set_env_value ENGINE_RESERVED_EXTERNAL_MB ""
        set_env_value GPU_MEMORY_LIMIT_GB ""
    fi
}

# require_listen_layout: before a start, what a hand in .env may have changed since setup.
require_listen_layout() {
    local layout engine listen facts again="run ./setup-openaudio.sh"
    layout="$(env_or_file LISTEN_LAYOUT)"
    case "$layout" in
        shared)
            ! has_shared_engine || die "LISTEN_LAYOUT=shared is for an engine of our own: $again"
            [[ -n "$(env_or_file GPU_MEMORY_LIMIT_GB)" && -n "$(env_or_file ENGINE_RESERVED_EXTERNAL_MB)" ]] \
                || die "LISTEN_LAYOUT=shared needs GPU_MEMORY_LIMIT_GB and ENGINE_RESERVED_EXTERNAL_MB: $again"
            ;;
        "" | auto | own)
            # require_free_cards sees whether the shared engine works on this card.
            ! has_shared_engine || return 0
            engine="$(engine_card)" listen="$(listen_card)"
            facts="$(card_facts "$engine")" || facts=""
            [[ "$engine" == "$listen" ]] || { [[ -n "$facts" ]] && [[ "$facts" == "$(card_facts "$listen")" ]]; } || return 0
            [[ "$layout" != own ]] \
                || die "LISTEN_LAYOUT=own, but the engine and the GPU worker have the same card: $again"
            log_warn "Nothing keeps audio questions (Voxtral) and the audio engine apart on their card: $again"
            ;;
        off | off_no_room | off_need_unknown | off_sound_card | off_shared_engine) ;;
        *) die "LISTEN_LAYOUT has an unknown value: $again with LISTEN_LAYOUT=auto" ;;
    esac
}
