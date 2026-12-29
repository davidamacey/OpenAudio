#!/bin/bash
# OpenAudio management. Which compose files are used comes from COMPOSE_FILE in .env (see .env.example).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
# shellcheck source=scripts/common.sh
source scripts/common.sh
# shellcheck source=scripts/cards.sh
source scripts/cards.sh
# shellcheck source=scripts/sound-engine.sh
source scripts/sound-engine.sh
# shellcheck source=scripts/shared-engine.sh
source scripts/shared-engine.sh

PROJECT="$(project_name)"
ENGINE_MODELS_DIR="$(engine_models_dir)"
export ENGINE_MODELS_DIR
SERVICES=(postgres redis backend celery-cpu-worker celery-engine-worker)
has_shared_engine || SERVICES+=(ot-engine)
SERVICES+=(celery-gpu-worker celery-query-worker celery-beat flower frontend)
! has_sound_engine || SERVICES+=("$SOUND_SERVICE")
# The named volumes of the compose files, also of an engine that is no longer used. The model stores are not among them and are
# never removed.
VOLUMES=("${PROJECT}_pg18_data" "${PROJECT}_media" "${PROJECT}_redis8_data" "${PROJECT}_engine_spool"
    "${PROJECT}_engine_sound_spool")

usage() {
    cat << 'EOF'
Usage: ./openaudio.sh COMMAND

  start [--build]      Start the stack and wait until it is healthy
  stop                 Stop the stack (data is kept)
  restart [service]    Restart services and wait until healthy
  status               Container list
  logs [service]       Follow the logs
  health               Health of every service; exit 1 if one is not healthy
  build [service]      Build images from this checkout
  update               Pull the images of IMAGE_TAG (a checkout is rebuilt instead) and restart
  db backup            Write backups/openaudio_<time>.dump
  db restore FILE      Restore a dump made by 'db backup'
  db reset             Delete the database and create an empty one
  models [options]     Fill the model store (scripts/download-models.sh --help)
  engine-models [opt]  Fill the audio engine's model store (scripts/engine-models.sh --help)
  samples              Download the test samples into samples/
  shell [service]      Shell in a container ('db' opens psql, 'redis' opens redis-cli)
  push [options]       Build, scan and push the images (scripts/build-push.sh --help)
  clean                Remove this instance's stopped containers and dangling images
  purge                Remove this instance's containers and data volumes

The instance is COMPOSE_PROJECT_NAME in .env (default: openaudio).
EOF
}

require_env() {
    require_docker
    [[ -f .env ]] || die "no .env here; run ./setup-openaudio.sh first"
}

access_info() {
    local frontend backend
    frontend="$(get_env_value FRONTEND_PORT)"
    backend="$(get_env_value BACKEND_PORT)"
    log_info "Web UI:   http://localhost:${frontend:-5473}"
    log_info "API:      http://localhost:${backend:-5474}/docs"
}

# Everything a start needs, looked at before anything is stopped, removed or started.
warn_retired() {
    local retired
    retired="$(retired_settings | tr '\n' ' ')"
    [[ -n "$retired" ]] || return 0
    log_warn "Settings in .env without any effect: $retired"
    log_warn "The audio engine transcribes now, not a separate server. ./setup-openaudio.sh removes them."
}

# An engine that does not know one of the app's settings ends at once at every start. It is asked with the same settings
# before; it reads them and ends, without the card. A question that fails for another reason stops nothing.
require_engine_of_this_version() {
    local said unknown contract
    said="$(docker compose --profile tools run --rm --no-deps -T engine-config print --effective 2>&1 < /dev/null)" \
        && return 0
    unknown="$(sed -nE 's/^([a-z0-9_.-]+): unknown field.*/\1/p' <<< "$said" | paste -sd' ')"
    [[ -n "$unknown" ]] || return 0
    contract="$(sed -n 's/^contract=//p' engine-contract/VERSION)"
    die "the audio engine $(env_or_file ENGINE_IMAGE) is too old for this OpenAudio, which needs contract $contract: it \
does not know the setting $unknown. Take a newer one: ENGINE_IMAGE=<its name> ./setup-openaudio.sh. Nothing was changed."
}

check_start() {
    require_env
    warn_retired
    require_engine_settings
    require_sound_engine
    docker compose config -q || die "settings are missing in .env: run ./setup-openaudio.sh"
    require_shared_engine
    has_shared_engine || ensure_engine_secret
    ensure_sound_secret
    uses_gpu || return 0
    require_gpu
    # Written by the engine's own check of the first set. Some sets missing is no reason to stop.
    ! runs_own_engine || [[ -s "$ENGINE_MODELS_DIR/engine-provision.json" ]] \
        || die "the audio engine has no models in $ENGINE_MODELS_DIR: run ./openaudio.sh engine-models first"
    ! runs_own_engine || require_engine_of_this_version
    require_listen_layout
    require_free_cards
}

bring_up() {
    local args=(up -d --wait --wait-timeout 900 "$@") service
    drop_old_engines
    if ! uses_gpu; then
        if has_shared_engine; then
            log_warn "GPU_DEVICE_ID=none: the GPU worker is not started. The shared engine does its part all the same."
        else
            log_warn "GPU_DEVICE_ID=none: the GPU worker and the audio engine are not started, so diarization,"
            log_warn "events, emotion and transcription jobs will wait; cleaning and extraction are refused."
            docker compose rm --stop --force ot-engine
        fi
        # By name, so compose does not look for the image of an engine that will not run.
        args+=(--scale celery-gpu-worker=0)
        for service in "${SERVICES[@]}"; do
            [[ "$service" == ot-engine ]] || args+=("$service")
        done
    fi
    if ! docker compose "${args[@]}"; then
        log_error "Not every service became healthy:"
        health || true
        has_shared_engine || log_info "Without ot-engine alone the app works, and what the engine does waits: ./openaudio.sh logs ot-engine"
        ! has_sound_engine \
            || log_info "Without $SOUND_SERVICE noise removal and extraction wait, and the rest works: ./openaudio.sh logs $SOUND_SERVICE"
        return 1
    fi
    access_info
}

start() {
    case "${1:-}" in
        "" | --build) ;;
        *) die "unknown option for start: $1 (the mode is COMPOSE_FILE in .env)" ;;
    esac
    check_start
    bring_up "$@"
}

health() {
    require_env
    local listing service line bad=0
    listing="$(docker compose ps --all --format '{{.Service}} {{.State}} {{.Health}}')"
    for service in "${SERVICES[@]}"; do
        line="$(awk -v s="$service" '$1 == s { print $2, $3 }' <<< "$listing")"
        if [[ "$line" == "running healthy" ]]; then
            log_success "$service"
        elif [[ -z "$line" && "$service" =~ ^(celery-gpu-worker|ot-engine)$ ]] && ! uses_gpu; then
            log_warn "$service: not started (GPU_DEVICE_ID=none)"
        else
            log_error "$service: ${line:-not created}"
            bad=1
        fi
    done
    return "$bad"
}

update() {
    check_start
    if uses_published_images; then
        # IMAGE_TAG names one release, the one of these compose files: this fetches its images again.
        log_info "Images of release ${IMAGE_TAG:-$(get_env_value IMAGE_TAG)} (IMAGE_TAG in .env)."
        log_info "To move to a newer release, run the installer of the newer release first (README.md, Update)."
        local service services=()
        for service in "${SERVICES[@]}"; do
            [[ "$service" == ot-engine || "$service" == "$SOUND_SERVICE" ]] || services+=("$service")
        done
        docker compose pull "${services[@]}"
        # One image for both engines. Pinned by its digest, or an image built on this machine that no registry has.
        ! runs_own_engine || docker compose pull --policy missing ot-engine
    else
        # Built from this checkout: pulling the published images would replace the build.
        docker compose build --pull
    fi
    bring_up
}

database() {
    require_env
    local action="${1:-}"
    case "$action" in
        backup)
            mkdir -p backups
            local file
            file="backups/openaudio_$(date +%Y%m%d_%H%M%S).dump"
            # \$: the variables are the container's.
            docker compose exec -T postgres sh -c "pg_dump -Fc -U \"\$POSTGRES_USER\" \"\$POSTGRES_DB\"" > "$file.part"
            mv "$file.part" "$file"
            log_success "Backup written to $file"
            ;;
        restore)
            local file="${2:-}"
            [[ -f "$file" ]] || die "usage: ./openaudio.sh db restore FILE"
            confirm "Replace the database contents with $file?" || die "cancelled"
            docker compose exec -T postgres sh -c \
                "pg_restore --clean --if-exists --single-transaction -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\"" \
                < "$file"
            log_success "Database restored"
            ;;
        reset)
            check_start
            confirm "Delete the whole database (recordings, speakers, labels)?" || die "cancelled"
            docker compose down
            docker volume rm "${PROJECT}_pg18_data"
            bring_up
            ;;
        *) die "usage: ./openaudio.sh db backup|restore FILE|reset" ;;
    esac
}

samples() {
    require_env
    mkdir -p samples
    docker compose run --rm --no-deps \
        -v "$PWD/scripts:/scripts:ro" -v "$PWD/samples:/samples" \
        backend python /scripts/download-samples.py --output /samples
}

shell() {
    require_env
    case "${1:-backend}" in
        db | postgres)
            docker compose exec postgres sh -c "psql -U \"\$POSTGRES_USER\" \"\$POSTGRES_DB\""
            ;;
        redis) docker compose exec redis redis-cli ;;
        frontend) docker compose exec frontend sh ;;
        *) docker compose exec "${1:-backend}" bash ;;
    esac
}

clean() {
    require_docker
    local filter="label=com.docker.compose.project=$PROJECT"
    docker container prune -f --filter "$filter"
    docker image prune -f --filter "$filter"
}

# media_borrowers: containers of other apps that have the recordings, as a shared engine has.
media_borrowers() {
    docker ps --all --filter "volume=${PROJECT}_media" \
        --format '{{.Label "com.docker.compose.project"}} {{.Names}}' | awk -v own="$PROJECT" '$1 != own { print $NF }'
}

purge() {
    require_env
    local borrowers
    borrowers="$(media_borrowers | paste -sd' ')"
    # Docker does not remove a volume in use, and half of the data would be gone by then.
    [[ -z "$borrowers" ]] || die "the recordings are still used by $borrowers. Stop sharing there first (docs/engine.md). \
Nothing was removed."
    confirm "Remove the containers of $PROJECT and ALL its data (${VOLUMES[*]})?" || die "cancelled"
    docker compose down --remove-orphans
    local volume
    for volume in "${VOLUMES[@]}"; do
        if docker volume inspect "$volume" > /dev/null 2>&1; then
            docker volume rm "$volume"
        fi
    done
}

main() {
    local command="${1:-help}"
    [[ $# -eq 0 ]] || shift
    case "$command" in
        start) start "$@" ;;
        stop)
            require_env
            drop_old_engines
            docker compose down
            ;;
        restart)
            # Before the stop: what does not start again now is left running.
            check_start
            # Not `compose restart`: it restarts every container at once, ignoring depends_on, so the API
            # could migrate while PostgreSQL was still restarting. up --wait starts in dependency order and
            # waits for the healthchecks, as start does.
            docker compose stop "$@"
            bring_up
            ;;
        status)
            require_env
            docker compose ps
            ;;
        logs)
            require_env
            docker compose logs -f --tail 200 "$@"
            ;;
        health) health ;;
        build)
            require_env
            docker compose build "$@"
            ;;
        update) update ;;
        db) database "$@" ;;
        models) exec scripts/download-models.sh "$@" ;;
        engine-models) exec scripts/engine-models.sh "$@" ;;
        samples) samples ;;
        shell) shell "$@" ;;
        push) exec scripts/build-push.sh "$@" ;;
        clean) clean ;;
        purge) purge ;;
        help | --help | -h) usage ;;
        *)
            log_error "unknown command: $command"
            usage >&2
            exit 1
            ;;
    esac
}

main "$@"
