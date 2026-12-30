#!/bin/bash
# OpenAudio setup: writes .env, then gets the images and the models. Run it from a clone, or as the one-line
# installer in README.md, which fetches the compose files and scripts (the images come from Docker Hub).
# Options and environment variables: ./setup-openaudio.sh --help
set -euo pipefail

# The release these files belong to; tests/shell/test_setup.sh keeps it equal to VERSION. The one-line
# installer fetches the files of this tag, and .env gets the images of the same release.
OPENAUDIO_VERSION="0.2.0"
# Empty when bash reads this script from stdin, as the one-line installer does.
SCRIPT_PATH="${BASH_SOURCE[0]:-}"
RAW_BASE="${OPENAUDIO_RAW_BASE:-https://raw.githubusercontent.com/davidamacey/OpenAudio/v$OPENAUDIO_VERSION}"
STANDALONE_FILES=(
    docker-compose.yml
    docker-compose.prod.yml
    docker-compose.openwebui.yml
    docker-compose.engine-sound.yml
    docker-compose.engine-shared.yml
    .env.example
    openaudio.sh
    setup-openaudio.sh
    scripts/common.sh
    scripts/cards.sh
    scripts/sound-engine.sh
    scripts/shared-engine.sh
    scripts/download-models.sh
    scripts/engine-models.sh
    scripts/model_store.py
    scripts/download-samples.py
    models/manifest.yaml
)

export ASSUME_YES=false
ENV_ONLY=false
NEW_PASSWORDS=false
NO_MODELS=false
ENGINE_CHOICE="" # empty (keep it, or ask when .env is new), own or shared
MODE=""          # empty (keep .env; published images when it is new), dev or build

usage() {
    cat << 'EOF'
Usage: ./setup-openaudio.sh [options]
The one-line installer (README.md) takes the same options after `bash -s --`.

Without a mode a new .env uses the published images, and an existing .env keeps its mode.
  --dev            development: local images, source mounted, live reload (needs a clone)
  --build          production images built from this checkout (needs a clone)

  --engine own     an audio engine of our own, on a card of this machine (the default)
  --engine shared  that of an OpenTranscribe on this machine, started with --with-engine-share openaudio: no
                   engine and no engine models here (docs/engine.md)
  --opentranscribe PATH   the folder of OpenTranscribe, or its secret file for this app; means --engine shared

  --yes            answer yes to every question (no prompts)
  --env-only       write .env and the folders, then stop
  --no-models      do not download models (for a model store that is already filled)
  --new-passwords  replace the database and Redis passwords (only for an empty database volume)

Any setting of .env.example that is set in the environment is written to .env, for example:
  MODEL_STORE_DIR=/srv/models GPU_DEVICE_ID=1 ./setup-openaudio.sh --yes
Two cards: ENGINE_GPU_DEVICE_ID for the audio engine and LISTEN_GPU_DEVICE_ID for the GPU worker.
A second audio engine, for noise removal and extraction only: ENGINE_SOUND_GPU_DEVICE_ID (docs/engine.md);
none removes it.

The one-line installer also reads OPENAUDIO_DIR (the install folder, default $HOME/openaudio) and
OPENAUDIO_RAW_BASE (where the files are fetched from; default the release tag of this installer).
IMAGE_TAG in .env is set to the release of the compose files on every run, unless given in the environment.

.env is created once. Running setup again keeps it and only fills the passwords that are still placeholders,
and API_TOKEN and ALLOWED_HOSTS while they are empty.
EOF
}

# set_mode dev|build
set_mode() {
    if [[ -n "$MODE" && "$MODE" != "$1" ]]; then
        echo "--dev and --build exclude each other" >&2
        exit 1
    fi
    MODE="$1"
}

bad_option() {
    echo "$1" >&2
    exit 1
}

parse_args() {
    while (($# > 0)); do
        case "$1" in
            --engine)
                [[ "${2:-}" =~ ^(own|shared)$ ]] || bad_option "--engine takes own or shared"
                ENGINE_CHOICE="$2"
                shift
                ;;
            --opentranscribe)
                [[ -n "${2:-}" && "$2" != --* ]] || bad_option "--opentranscribe takes a folder or a file"
                # From where the person is, before this script changes the folder.
                ENGINE_SHARED_FROM="$2"
                [[ "$2" == /* || "$2" == \~* ]] || ENGINE_SHARED_FROM="$PWD/$2"
                ENGINE_CHOICE="${ENGINE_CHOICE:-shared}"
                shift
                ;;
            --yes | -y) ASSUME_YES=true ;;
            --env-only) ENV_ONLY=true ;;
            --no-models) NO_MODELS=true ;;
            --new-passwords) NEW_PASSWORDS=true ;;
            --dev) set_mode dev ;;
            --build) set_mode build ;;
            --help | -h)
                usage
                exit 0
                ;;
            *) bad_option "unknown option: $1" ;;
        esac
        shift
    done
}

# The sources the images are built from: a clone has them, a one-line install does not.
has_source() {
    [[ -f backend/Dockerfile && -f frontend/Dockerfile.prod ]]
}

need_source() {
    echo "--$MODE builds from source. Clone https://github.com/davidamacey/OpenAudio and run it there." >&2
    exit 1
}

# fetch RELATIVE_PATH DEST: download through a .part file, so a broken transfer leaves nothing behind.
fetch() {
    local path="$1" dest="$2"
    mkdir -p "$(dirname "$dest")"
    if ! curl -fsSL --retry 3 --connect-timeout 10 --max-time 120 -o "$dest.part" "$RAW_BASE/$path"; then
        rm -f "$dest.part"
        echo "could not download $RAW_BASE/$path" >&2
        exit 1
    fi
    mv "$dest.part" "$dest"
}

# Set the project folder, fetching the files first when there is no clone.
locate_project() {
    local here=""
    [[ -z "$SCRIPT_PATH" ]] || here="$(cd "$(dirname "$SCRIPT_PATH")" && pwd)"
    if [[ -n "$here" && -f "$here/docker-compose.yml" && -f "$here/scripts/common.sh" ]]; then
        cd "$here"
        # shellcheck source=scripts/common.sh
        source scripts/common.sh
        # shellcheck source=scripts/cards.sh
        source scripts/cards.sh
        # shellcheck source=scripts/sound-engine.sh
        source scripts/sound-engine.sh
        # shellcheck source=scripts/shared-engine.sh
        source scripts/shared-engine.sh
        [[ -z "$MODE" ]] || has_source || need_source
        return
    fi

    [[ -z "$MODE" ]] || need_source
    local lib target path id
    lib="$(mktemp)"
    fetch scripts/common.sh "$lib"
    # shellcheck source=scripts/common.sh
    source "$lib"
    rm -f "$lib"
    target="${OPENAUDIO_DIR:-}"
    [[ -n "$target" ]] || target="$(prompt_user "Install directory [$HOME/openaudio]: " "$HOME/openaudio")"
    mkdir -p "$target"
    cd "$target"
    log_header "Downloading OpenAudio into $target"
    for path in "${STANDALONE_FILES[@]}"; do
        fetch "$path" "$path"
    done
    while read -r id; do
        fetch "models/cards/$id.md" "models/cards/$id.md"
    done < <(awk '$1 == "-" && $2 == "id:" { print $3 }' models/manifest.yaml)
    chmod +x openaudio.sh setup-openaudio.sh scripts/download-models.sh scripts/engine-models.sh
    # shellcheck source=scripts/cards.sh
    source scripts/cards.sh
    # shellcheck source=scripts/sound-engine.sh
    source scripts/sound-engine.sh
    # shellcheck source=scripts/shared-engine.sh
    source scripts/shared-engine.sh
}

# Every setting .env.example names, also the commented-out optional ones.
example_keys() {
    sed -n 's/^\(# \)\{0,1\}\([A-Z][A-Z0-9_]*\)=.*/\2/p' .env.example
}

# Settings of .env.example given in the environment win over the file.
apply_environment() {
    local key
    while read -r key; do
        if [[ -n "${!key:-}" ]]; then
            set_env_value "$key" "${!key}"
        fi
    done < <(example_keys)
}

# The images of the release these compose files belong to, unless IMAGE_TAG is given in the environment.
pin_images() {
    local current
    [[ -z "${IMAGE_TAG:-}" ]] || return 0
    current="$(get_env_value IMAGE_TAG)"
    [[ "$current" != "$OPENAUDIO_VERSION" ]] || return 0
    set_env_value IMAGE_TAG "$OPENAUDIO_VERSION"
    log_success "IMAGE_TAG=$OPENAUDIO_VERSION, the release of these compose files (was ${current:-unset})"
}

# The audio engine's image: the one .env.example names (the release writes it there and nowhere else), unless
# ENGINE_IMAGE is given in the environment; while it names none, a build on this machine.
pin_engine_image() {
    local pinned current local_build=opentranscribe-engine:dev
    [[ -z "${ENGINE_IMAGE:-}" ]] || return 0
    pinned="$(get_env_value ENGINE_IMAGE .env.example)"
    current="$(get_env_value ENGINE_IMAGE)"
    if [[ -n "$pinned" ]]; then
        [[ "$current" != "$pinned" ]] || return 0
    else
        [[ -z "$current" ]] || return 0
        docker image inspect "$local_build" > /dev/null 2>&1 || return 0
        pinned="$local_build"
    fi
    set_env_value ENGINE_IMAGE "$pinned"
    log_success "ENGINE_IMAGE=$pinned"
}

# A --dev or --build asked for on the command line; the Open WebUI overlay stays, and
# write_engine_choice and choose_sound_engine put back those of the engines.
apply_mode() {
    local files
    case "$MODE" in
        dev) files="docker-compose.yml:docker-compose.override.yml" ;;
        build) files="docker-compose.yml" ;;
        *) return 0 ;;
    esac
    [[ "$(get_env_value COMPOSE_FILE)" != *docker-compose.openwebui.yml* ]] \
        || files+=":docker-compose.openwebui.yml"
    set_env_value COMPOSE_FILE "$files"
}

fill_passwords() {
    local key value volume folder
    volume="$(project_name)_pg18_data"
    folder="$(get_env_value DB_DATA_DIR)"
    for key in POSTGRES_PASSWORD REDIS_PASSWORD; do
        value="$(get_env_value "$key")"
        if [[ "$NEW_PASSWORDS" == true || -z "$value" || "$value" == CHANGE_ME* ]]; then
            set_env_value "$key" "$(generate_password)"
            log_success "Generated $key"
            if [[ "$key" == POSTGRES_PASSWORD && -n "$folder" ]]; then
                [[ ! -d "$folder/18" ]] \
                    || log_warn "The database in $folder already exists and keeps its old password: restore the old .env."
            elif [[ "$key" == POSTGRES_PASSWORD ]] && docker volume inspect "$volume" > /dev/null 2>&1; then
                log_warn "The database volume $volume already exists and keeps its old password."
                log_warn "For a second instance, set COMPOSE_PROJECT_NAME in .env (see README.md)."
                log_warn "For the same one, restore the old .env, or delete it with ./openaudio.sh db reset."
            fi
        fi
    done
}

# This machine's names, comma-separated: a browser that opens OpenAudio by one of them is let through.
machine_hosts() {
    {
        hostname 2> /dev/null || true
        hostname -f 2> /dev/null || true
    } \
        | awk 'NF && !seen[$0]++' | paste -sd, -
}

# The /v1 token and the host names browsers may use; each only while it is empty, so a choice is kept.
fill_access() {
    local hosts
    if [[ -z "$(get_env_value API_TOKEN)" ]]; then
        set_env_value API_TOKEN "$(generate_password)"
        log_success "Generated API_TOKEN: the tool API (/v1) now needs \"Authorization: Bearer <API_TOKEN>\""
        log_info "Open WebUI: put API_TOKEN from $PWD/.env in the api_key Valve of the OpenAudio tool."
    fi
    if [[ -z "$(get_env_value ALLOWED_HOSTS)" ]]; then
        hosts="$(machine_hosts)"
        if [[ -n "$hosts" ]]; then
            set_env_value ALLOWED_HOSTS "$hosts"
            log_success "ALLOWED_HOSTS=$hosts (browsers may also use localhost and IP addresses)"
        fi
    fi
}

remove_retired() {
    local key retired=()
    mapfile -t retired < <(retired_settings)
    ((${#retired[@]})) || return 0
    for key in "${retired[@]}"; do
        remove_env_value "$key"
    done
    log_warn "Removed from .env: ${retired[*]}. The audio engine transcribes now, in the same job as the rest"
    log_warn "of the analysis; no separate transcription server is used."
}

report_unused() {
    local unused
    unused="$(comm -23 \
        <(sed -n 's/^\([A-Za-z_][A-Za-z0-9_]*\)=.*/\1/p' .env | sort -u) \
        <(example_keys | sort -u) | tr '\n' ' ')"
    [[ -z "$unused" ]] || log_warn "Settings in .env that nothing reads any more: $unused"
}

ask_settings() {
    local answer
    if [[ -z "${MODEL_STORE_DIR:-}" ]]; then
        answer="$(prompt_user "Model store folder [$(get_env_value MODEL_STORE_DIR)]: " "")"
        [[ -z "$answer" ]] || set_env_value MODEL_STORE_DIR "$answer"
    fi
    if [[ -z "$(get_env_value HF_TOKEN)" ]]; then
        log_info "Gated models (pyannote, SAM Audio) need a Hugging Face token and accepted licences:"
        log_info "see models/cards/. Press Enter to skip."
        answer="$(PROMPT_SECRET=true prompt_user "Hugging Face token: " "")"
        [[ -z "$answer" ]] || set_env_value HF_TOKEN "$answer"
    fi
}

setup_env() {
    local is_new=false
    log_header "Settings"
    if [[ ! -f .env ]]; then
        (
            umask 077
            cp .env.example .env
        )
        is_new=true
        log_success "Created .env"
    else
        log_info "Keeping the existing .env"
    fi
    # Before anything is written, and again for the card a person names now.
    require_a_second_card
    # Before the card: an engine that is shared needs none here.
    choose_engine "$is_new"
    # Before the rest: what follows may write ENGINE_IMAGE, by which it knows that the engine is new here.
    choose_card
    require_a_second_card
    apply_environment
    pin_images
    has_shared_engine || pin_engine_image
    apply_mode
    write_engine_choice
    choose_sound_engine
    fill_passwords
    fill_access
    ask_settings
    remove_retired
    report_unused
}

setup_folders() {
    local store
    store="$(get_env_value MODEL_STORE_DIR)"
    store="$(host_path "${store:-./model_store}")"
    mkdir -p "$store" samples
    # The containers run as uid 1000 and only the downloader writes to the store.
    if [[ "$(stat -c %u "$store")" != 1000 ]]; then
        log_warn "$store is not owned by uid 1000; the model downloader may not be able to write there."
    fi
    log_success "Model store: $store"
    ensure_sound_secret
    ! has_shared_engine || return 0
    store="$(engine_models_dir)"
    mkdir -p "$store"
    if [[ "$(stat -c %u "$store")" != 1000 ]]; then
        log_warn "$store is not owned by uid 1000; the engine's models cannot be installed there."
    fi
    log_success "Models of the audio engine: $store"
    ensure_engine_secret
}

# Pull only what is not there. `docker compose pull`, also with `--policy missing`, refreshes a `latest` tag
# that is present (Compose pkg/compose/pull.go, shouldPullImage), which would replace a local image.
pull_missing_images() {
    local images image failed=()
    images="$(docker compose config --images)"
    if ! uses_gpu; then
        # The engine does not run here, and its image may not even be named.
        images="$(grep -vxF -e "$NO_ENGINE_IMAGE" -e "$(env_or_file ENGINE_IMAGE)" <<< "$images")"
    fi
    while read -r image; do
        docker image inspect "$image" > /dev/null 2>&1 || docker pull "$image" || failed+=("$image")
    done < <(sort -u <<< "$images")
    ((${#failed[@]} > 0)) || return 0
    log_error "Could not pull: ${failed[*]}"
    if has_source; then
        log_info "Build the images from this checkout instead: ./setup-openaudio.sh --build"
    else
        log_info "Build the images from source instead:"
        log_info "  git clone https://github.com/davidamacey/OpenAudio.git"
        log_info "  cd OpenAudio && ./setup-openaudio.sh --build"
    fi
    exit 1
}

setup_images() {
    if uses_published_images; then
        if confirm "Pull the missing images now? They are several gigabytes."; then
            pull_missing_images
        else
            log_info "./openaudio.sh start pulls them."
        fi
    elif confirm "Build the images now? It downloads several gigabytes."; then
        docker compose build
    else
        log_info "Later, before the first start: docker compose build"
    fi
}

setup_models() {
    if [[ "$NO_MODELS" != true ]] && confirm "Download the models into the model store now (tens of gigabytes)?"; then
        scripts/download-models.sh \
            || log_warn "Some models did not download (gated ones need HF_TOKEN). Retry: ./openaudio.sh models"
    else
        log_info "Later: ./openaudio.sh models"
    fi
}

setup_engine_models() {
    if has_shared_engine; then
        log_info "The audio engine's models are installed in OpenTranscribe's model library (Settings, Transcription)."
    elif ! uses_gpu; then
        log_info "The audio engine needs an NVIDIA GPU: its models are not installed."
    elif [[ "$NO_MODELS" != true ]] && confirm "Choose and download the models of the audio engine now?"; then
        scripts/engine-models.sh --choose \
            || log_warn "The engine's models are not all installed. Retry: ./openaudio.sh engine-models"
    else
        log_info "Before the first start: ./openaudio.sh engine-models"
    fi
}

main() {
    parse_args "$@"
    command -v curl > /dev/null 2>&1 || {
        echo "curl is required" >&2
        exit 1
    }
    locate_project
    [[ "$ENV_ONLY" == true ]] || require_docker
    setup_env
    setup_folders
    if [[ "$ENV_ONLY" == true ]]; then
        choose_listen_layout --no-engine
        return
    fi
    # Before the downloads: compose starts no engine without these.
    require_engine_settings
    if uses_gpu; then
        require_gpu
        log_success "NVIDIA GPU available (GPU_DEVICE_ID, ENGINE_GPU_DEVICE_ID and LISTEN_GPU_DEVICE_ID in .env select the card)"
    else
        log_warn "GPU_DEVICE_ID=none: GPU jobs will not run."
    fi
    setup_images
    setup_models
    setup_engine_models
    choose_listen_layout
    log_header "Done"
    log_info "Start with ./openaudio.sh start (in $PWD)"
}

main "$@"
