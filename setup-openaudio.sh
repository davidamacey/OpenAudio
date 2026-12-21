#!/bin/bash
# OpenAudio setup.
#
#   From a clone:  ./setup-openaudio.sh [--yes] [--env-only] [--new-passwords]
#   One-liner:     curl -fsSL https://raw.githubusercontent.com/davidamacey/OpenAudio/main/setup-openaudio.sh | bash
#                  (fetches the compose files and scripts; the images come from Docker Hub)
#
#   --yes            answer yes to every question (no prompts)
#   --env-only       write .env and the folders, then stop
#   --new-passwords  replace the database and Redis passwords (only for an empty database volume)
#
# Any setting of .env.example that is set in the environment is written to .env, for example:
#   MODEL_STORE_DIR=/srv/models GPU_DEVICE_ID=1 ./setup-openaudio.sh --yes
#
# .env is created once. Running setup again keeps it and only fills passwords that are still placeholders.
set -euo pipefail

RAW_BASE="${OPENAUDIO_RAW_BASE:-https://raw.githubusercontent.com/davidamacey/OpenAudio/main}"
STANDALONE_FILES=(
    docker-compose.yml
    docker-compose.prod.yml
    docker-compose.openwebui.yml
    .env.example
    openaudio.sh
    scripts/common.sh
    scripts/download-models.sh
    scripts/model_store.py
    scripts/download-samples.py
    models/manifest.yaml
)

export ASSUME_YES=false
ENV_ONLY=false
NEW_PASSWORDS=false
STANDALONE=false

parse_args() {
    local arg
    for arg in "$@"; do
        case "$arg" in
            --yes | -y) ASSUME_YES=true ;;
            --env-only) ENV_ONLY=true ;;
            --new-passwords) NEW_PASSWORDS=true ;;
            --help | -h)
                sed -n '2,16p' "${BASH_SOURCE[0]}"
                exit 0
                ;;
            *)
                echo "unknown option: $arg" >&2
                exit 1
                ;;
        esac
    done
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
    [[ -z "${BASH_SOURCE[0]:-}" ]] || here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    if [[ -n "$here" && -f "$here/docker-compose.yml" && -f "$here/scripts/common.sh" ]]; then
        cd "$here"
        # shellcheck source=scripts/common.sh
        source scripts/common.sh
        return
    fi

    STANDALONE=true
    local lib target path id
    lib="$(mktemp)"
    fetch scripts/common.sh "$lib"
    # shellcheck source=scripts/common.sh
    source "$lib"
    rm -f "$lib"
    target="$(prompt_user "Install directory [$HOME/openaudio]: " "$HOME/openaudio")"
    mkdir -p "$target"
    cd "$target"
    log_header "Downloading OpenAudio into $target"
    for path in "${STANDALONE_FILES[@]}"; do
        fetch "$path" "$path"
    done
    while read -r id; do
        fetch "models/cards/$id.md" "models/cards/$id.md"
    done < <(awk '$1 == "-" && $2 == "id:" { print $3 }' models/manifest.yaml)
    chmod +x openaudio.sh scripts/download-models.sh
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

fill_passwords() {
    local key value
    for key in POSTGRES_PASSWORD REDIS_PASSWORD; do
        value="$(get_env_value "$key")"
        if [[ "$NEW_PASSWORDS" == true || -z "$value" || "$value" == CHANGE_ME* ]]; then
            set_env_value "$key" "$(generate_password)"
            log_success "Generated $key"
            if [[ "$key" == POSTGRES_PASSWORD ]] && docker volume inspect openaudio_pg18_data > /dev/null 2>&1; then
                log_warn "The database volume already exists and keeps its old password."
                log_warn "Restore the old .env, or delete the database with ./openaudio.sh db reset."
            fi
        fi
    done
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
    log_header "Settings"
    if [[ ! -f .env ]]; then
        (
            umask 077
            cp .env.example .env
        )
        if [[ "$STANDALONE" == true ]]; then
            set_env_value COMPOSE_FILE "docker-compose.yml:docker-compose.prod.yml"
        fi
        log_success "Created .env"
    else
        log_info "Keeping the existing .env"
    fi
    apply_environment
    fill_passwords
    ask_settings
    report_unused
}

setup_folders() {
    local store
    store="$(get_env_value MODEL_STORE_DIR)"
    store="${store:-./model_store}"
    mkdir -p "$store" samples
    # The containers run as uid 1000 and only the downloader writes to the store.
    if [[ "$(stat -c %u "$store")" != 1000 ]]; then
        log_warn "$store is not owned by uid 1000; the model downloader may not be able to write there."
    fi
    log_success "Model store: $store"
}

setup_images_and_models() {
    local action=build
    [[ "$(get_env_value COMPOSE_FILE)" != *docker-compose.prod.yml* ]] || action=pull
    if confirm "Run 'docker compose $action' now? It downloads several gigabytes."; then
        docker compose "$action"
    else
        log_info "Later: docker compose $action"
    fi
    if confirm "Download the models into the model store now?"; then
        scripts/download-models.sh
    else
        log_info "Later: ./openaudio.sh models"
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
        return
    fi
    if has_gpu; then
        log_success "NVIDIA GPU available (GPU_DEVICE_ID in .env selects the card)"
    else
        log_warn "No NVIDIA GPU available to Docker: GPU jobs will not run."
    fi
    setup_images_and_models
    log_header "Done"
    log_info "Start with ./openaudio.sh start (in $PWD)"
}

main "$@"
