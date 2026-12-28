#!/bin/bash
# The audio engine of an OpenTranscribe stack on this machine instead of one of our own
# (docker-compose.engine-shared.yml). Sourced after common.sh by setup-openaudio.sh, which chooses, and by
# openaudio.sh, which looks again before a start; it only defines things.

# Setup's copy of the secret that OpenTranscribe made for this app. That of an engine of our own stays beside it.
SHARED_SECRET_FILE=secrets/ot_engine_client_openaudio_shared
OPENTRANSCRIBE_START="./opentr.sh start prod --with-engine-share openaudio"

shared_network() {
    local name
    name="$(env_or_file ENGINE_SHARED_NETWORK)"
    printf '%s\n' "${name:-ot-engine-shared}"
}

has_shared_network() { docker network inspect "$(shared_network)" > /dev/null 2>&1; }

# opentranscribe_secret PATH: the secret file, given itself or by the folder of OpenTranscribe.
opentranscribe_secret() {
    if [[ -d "$1" ]]; then printf '%s\n' "${1%/}/secrets/ot_engine_client_openaudio"; else printf '%s\n' "$1"; fi
}

# sharing_problem PATH: why the engine cannot be used now, or nothing. Never a secret.
sharing_problem() {
    local file
    file="$(opentranscribe_secret "$1")"
    if [[ ! -e "$1" ]]; then
        echo "there is no $1 (the folder of OpenTranscribe, or its secret file for this app)."
    elif [[ "$file" -ef "$ENGINE_SECRET_FILE" ]]; then
        echo "$1 is OpenAudio's own folder; name that of OpenTranscribe."
    elif [[ ! -s "$file" ]]; then
        echo "OpenTranscribe does not share its engine with this app yet: there is no $file. In its folder: \
$OPENTRANSCRIBE_START (with every app it shares with in the list). Then: $(setup_again "$1")"
    elif ! LC_ALL=C grep -qE '^[!-~]+$' "$file" 2> /dev/null || (($(wc -l < "$file") > 1)); then
        echo "$file cannot be read, or is not one line of visible characters."
    elif ! has_shared_network; then
        echo "there is no Docker network $(shared_network): OpenTranscribe does not share its engine now. In its \
folder: $OPENTRANSCRIBE_START. Then: $(setup_again "$1")"
    fi
}

setup_again() { printf './setup-openaudio.sh --engine shared --opentranscribe %q\n' "$1"; }

# OpenTranscribe mounts the recordings into its engine and does not start before the volume is there. The labels are
# those compose gives it, so compose takes it for its own.
ensure_media_volume() {
    local project name
    project="$(project_name)"
    name="${project}_media"
    if ! docker volume inspect "$name" > /dev/null 2>&1; then
        docker volume create --label "com.docker.compose.project=$project" \
            --label com.docker.compose.volume=media "$name" > /dev/null
        log_success "Made the volume for the recordings, $name"
    fi
    [[ "$name" == openaudio_media ]] \
        || log_info "In OpenTranscribe's .env: ENGINE_SHARE_LIBRARY_VOLUME=$name, the recordings of this instance"
}

# copy_shared_secret PATH: only when it is another one than the copy.
copy_shared_secret() {
    local file
    file="$(opentranscribe_secret "$1")"
    if ! cmp -s "$file" "$SHARED_SECRET_FILE"; then
        (
            umask 077
            mkdir -p "$(dirname "$SHARED_SECRET_FILE")"
            cp "$file" "$SHARED_SECRET_FILE.part"
            mv "$SHARED_SECRET_FILE.part" "$SHARED_SECRET_FILE"
        )
        log_success "Copied OpenTranscribe's secret for this app ($SHARED_SECRET_FILE)"
    fi
    require_secret_owner "$SHARED_SECRET_FILE"
}

ask_engine() {
    local answer
    ! is_interactive || log_info "The audio engine needs a card of its own, or can be that of an OpenTranscribe on this machine."
    answer="$(prompt_user "Audio engine, own or shared [own]: " own)"
    [[ "$answer" =~ ^(own|shared)$ ]] || die "answer own or shared, not $answer"
    printf '%s\n' "$answer"
}

# choose_engine IS_NEW: settle ENGINE_CHOICE (--engine) and write it. Without that option an install keeps what it
# has, and a person is asked only when .env is new. Nothing is written when the shared engine cannot be used.
choose_engine() {
    if [[ -n "${COMPOSE_FILE:-}" ]]; then
        # From here on .env alone says which files apply.
        set_env_value COMPOSE_FILE "$COMPOSE_FILE"
        unset COMPOSE_FILE
    fi
    if [[ -z "$ENGINE_CHOICE" ]]; then
        if has_shared_engine; then
            ENGINE_CHOICE=shared
        elif [[ "$1" == true ]]; then
            ENGINE_CHOICE="$(ask_engine)"
        else
            ENGINE_CHOICE=own
        fi
    fi
    if [[ "$ENGINE_CHOICE" == shared ]]; then take_shared_engine; else leave_shared_engine; fi
    write_engine_choice
}

write_engine_choice() {
    if [[ "$ENGINE_CHOICE" == shared ]]; then add_overlay "$SHARED_OVERLAY"; else remove_overlay "$SHARED_OVERLAY"; fi
}

take_shared_engine() {
    local from problem
    require_docker
    from="${ENGINE_SHARED_FROM:-$(get_env_value ENGINE_SHARED_FROM)}"
    [[ -n "$from" ]] || from="$(prompt_user "Folder of OpenTranscribe, or its secret file for this app: " "")"
    [[ -n "$from" ]] || die "name the folder of OpenTranscribe: ./setup-openaudio.sh --engine shared --opentranscribe <folder>"
    from="$(host_path "$from")"
    [[ ! -e "$from" ]] || ensure_media_volume
    problem="$(sharing_problem "$from")"
    if [[ -z "$problem" ]]; then
        copy_shared_secret "$from"
    elif has_shared_engine && [[ -s "$SHARED_SECRET_FILE" ]]; then
        # It was set up before, and another setting may be what this run is for. A start looks again.
        log_warn "The shared engine stays as it is set up, but $problem"
    else
        die "$problem"
    fi
    set_env_value ENGINE_SHARED_FROM "$from"
    ENGINE_SHARED_FROM="$from"
    log_success "Audio engine: OpenTranscribe's. Its card, its models and its start and stop are OpenTranscribe's too."
}

# Back to an engine of our own: recordings and results are in our own volumes and stay.
leave_shared_engine() {
    has_shared_engine || return 0
    rm -f "$SHARED_SECRET_FILE"
    # The shared engine needed no card here, so `none` was no answer to the question that comes now.
    [[ "$(get_env_value GPU_DEVICE_ID)" != none ]] || set_env_value GPU_DEVICE_ID ""
    log_info "Audio engine: our own again. ./openaudio.sh start takes the app off OpenTranscribe's network; then start"
    log_info "OpenTranscribe without openaudio in --with-engine-share."
}

# require_shared_engine: before a start.
require_shared_engine() {
    has_shared_engine || return 0
    ! has_sound_engine \
        || die "a second engine of our own does not go with a shared one: run ./setup-openaudio.sh"
    [[ -s "$SHARED_SECRET_FILE" ]] \
        || die "there is no $SHARED_SECRET_FILE: run ./setup-openaudio.sh --engine shared"
    require_secret_owner "$SHARED_SECRET_FILE"
    has_shared_network \
        || die "there is no Docker network $(shared_network): start OpenTranscribe first, in its folder: \
$OPENTRANSCRIBE_START. Or take an engine of our own: ./setup-openaudio.sh --engine own"
}

# shared_engine_cards: the cards of the shared engine, one a line, nothing for one on the CPU, `all` when it does not
# say which. Fails when it does not run.
shared_engine_cards() {
    local ids
    mapfile -t ids < <(docker ps -q --filter "network=$(shared_network)" \
        --filter label=com.docker.compose.service=ot-engine)
    ((${#ids[@]} > 0)) || return 1
    docker inspect --format '{{range .HostConfig.DeviceRequests}}{{range .DeviceIDs}}{{println .}}{{else}}{{println "all"}}{{end}}{{end}}' \
        "${ids[@]}"
}
