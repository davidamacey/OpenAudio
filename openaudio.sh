#!/bin/bash

# OpenAudio Management CLI
# A comprehensive script for all OpenAudio operations
# Usage: ./openaudio.sh [command] [options]

set -e

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Source common functions
# shellcheck source=scripts/common.sh
if [ -f "$SCRIPT_DIR/scripts/common.sh" ]; then
    source "$SCRIPT_DIR/scripts/common.sh"
else
    echo "Error: scripts/common.sh not found"
    exit 1
fi

# Change to project directory
cd "$SCRIPT_DIR"

# Load environment variables from .env if present
if [ -f ".env" ]; then
    set -a
    # shellcheck source=.env
    source ./.env
    set +a
fi

# Maximum compose files list for stopping/removing all containers
MAX_COMPOSE_FILES="-f docker-compose.yml -f docker-compose.override.yml -f docker-compose.prod.yml -f docker-compose.gpu.yml"

#######################
# HELPER FUNCTIONS
#######################

# Display help menu
show_help() {
    echo ""
    echo -e "${BOLD}OpenAudio Management CLI${NC}"
    echo "========================="
    echo ""
    echo "Usage: ./openaudio.sh [command] [options]"
    echo ""
    echo -e "${CYAN}Service Commands:${NC}"
    echo "  start [dev|prod|gpu]    Start services (default: dev)"
    echo "  stop                    Stop all services"
    echo "  restart                 Restart all services"
    echo "  status                  Show service status"
    echo "  logs [service]          View logs (all services by default)"
    echo "  health                  Health check all services"
    echo ""
    echo -e "${CYAN}Database Commands:${NC}"
    echo "  db migrate              Run database migrations"
    echo "  db reset                Reset database (WARNING: deletes data)"
    echo "  db backup               Create database backup"
    echo "  db restore [file]       Restore from backup"
    echo ""
    echo -e "${CYAN}Model Commands:${NC}"
    echo "  download-models         Download all ML models (via Docker containers)"
    echo ""
    echo -e "${CYAN}Image Commands:${NC}"
    echo "  push [options]          Build and push images to DockerHub"
    echo "                          Options: --no-push, --version=X.Y"
    echo ""
    echo -e "${CYAN}Development Commands:${NC}"
    echo "  shell [backend|db]      Open interactive shell"
    echo "  build                   Rebuild all containers"
    echo "  rebuild [service]       Rebuild specific service"
    echo ""
    echo -e "${CYAN}Maintenance Commands:${NC}"
    echo "  clean                   Remove stopped containers and dangling images"
    echo "  purge                   Remove all data (WARNING: destructive)"
    echo ""
    echo -e "${CYAN}Other Commands:${NC}"
    echo "  help                    Show this help menu"
    echo ""
    echo -e "${CYAN}Examples:${NC}"
    echo "  ./openaudio.sh start                 # Start in development mode"
    echo "  ./openaudio.sh start gpu             # Start with GPU support"
    echo "  ./openaudio.sh start prod            # Start in production mode"
    echo "  ./openaudio.sh logs backend          # View backend logs"
    echo "  ./openaudio.sh shell backend         # Open backend shell"
    echo "  ./openaudio.sh db migrate            # Run migrations"
    echo ""
}

# Detect and configure hardware
detect_hardware() {
    log_header "Detecting Hardware Configuration"

    # Detect platform
    PLATFORM=$(uname -s | tr '[:upper:]' '[:lower:]')
    ARCH=$(uname -m)

    log_info "Platform: $PLATFORM ($ARCH)"

    # Check for NVIDIA GPU
    if check_gpu; then
        GPU_INFO=$(get_gpu_info)
        log_success "NVIDIA GPU detected: $GPU_INFO"

        if check_nvidia_docker; then
            log_success "NVIDIA Container Toolkit available"
            export GPU_ENABLED="true"
            export DOCKER_RUNTIME="nvidia"
        else
            log_warn "NVIDIA Container Toolkit not available"
            log_info "Install: https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/install-guide.html"
            export GPU_ENABLED="false"
        fi
    else
        log_info "No NVIDIA GPU detected - using CPU mode"
        export GPU_ENABLED="false"
    fi
}

# Start services
start_services() {
    local MODE="${1:-dev}"

    log_header "Starting OpenAudio ($MODE mode)"

    check_docker

    # Detect hardware
    detect_hardware

    # Create required directories
    create_required_dirs

    # Build compose file list
    local COMPOSE_FILES
    COMPOSE_FILES=$(get_compose_files "$MODE" "$GPU_ENABLED")

    log_info "Using compose files: $COMPOSE_FILES"

    # Start services
    case "$MODE" in
        dev|development)
            log_step "Starting development services..."
            # shellcheck disable=SC2086
            docker compose $COMPOSE_FILES up -d --build
            ;;
        prod|production)
            log_step "Starting production services..."
            # shellcheck disable=SC2086
            docker compose $COMPOSE_FILES up -d
            ;;
        gpu)
            if [ "$GPU_ENABLED" != "true" ]; then
                log_error "GPU mode requested but no GPU available"
                exit 1
            fi
            log_step "Starting services with GPU support..."
            COMPOSE_FILES=$(get_compose_files "dev" "true")
            # shellcheck disable=SC2086
            docker compose $COMPOSE_FILES up -d --build
            ;;
        *)
            log_error "Unknown mode: $MODE"
            exit 1
            ;;
    esac

    # Wait for services
    log_step "Waiting for services to be ready..."
    sleep 5

    # Show status
    show_status

    # Print access info
    print_access_info
}

# Stop services
stop_services() {
    log_header "Stopping OpenAudio Services"

    check_docker

    # Use all compose files to ensure everything stops
    # shellcheck disable=SC2086
    docker compose $MAX_COMPOSE_FILES down 2>/dev/null || docker compose down

    log_success "All services stopped"
}

# Restart services
restart_services() {
    log_header "Restarting OpenAudio Services"

    check_docker

    docker compose restart

    log_success "All services restarted"

    show_status
}

# Show service status
show_status() {
    log_header "Service Status"

    docker compose ps
}

# View logs
view_logs() {
    local SERVICE="$1"

    if [ -z "$SERVICE" ]; then
        log_info "Showing logs for all services (Ctrl+C to exit)..."
        docker compose logs -f
    else
        log_info "Showing logs for $SERVICE (Ctrl+C to exit)..."
        docker compose logs -f "$SERVICE"
    fi
}

# Health check all services
health_check() {
    log_header "Health Check"

    local ALL_HEALTHY=true

    # Backend
    echo -n "Backend API: "
    if docker compose exec -T backend curl -sf http://localhost:8080/health > /dev/null 2>&1; then
        echo -e "${GREEN}Healthy${NC}"
    else
        echo -e "${RED}Unhealthy${NC}"
        ALL_HEALTHY=false
    fi

    # PostgreSQL
    echo -n "PostgreSQL: "
    if docker compose exec -T postgres pg_isready -U postgres > /dev/null 2>&1; then
        echo -e "${GREEN}Healthy${NC}"
    else
        echo -e "${RED}Unhealthy${NC}"
        ALL_HEALTHY=false
    fi

    # Redis
    echo -n "Redis: "
    if docker compose exec -T redis redis-cli ping > /dev/null 2>&1; then
        echo -e "${GREEN}Healthy${NC}"
    else
        echo -e "${RED}Unhealthy${NC}"
        ALL_HEALTHY=false
    fi

    # MinIO
    echo -n "MinIO: "
    if docker compose exec -T minio curl -sf http://localhost:9000/minio/health/live > /dev/null 2>&1; then
        echo -e "${GREEN}Healthy${NC}"
    else
        echo -e "${RED}Unhealthy${NC}"
        ALL_HEALTHY=false
    fi

    # Celery Torch Worker
    echo -n "Celery Torch Worker: "
    if docker compose ps celery-torch-worker 2>/dev/null | grep -q "Up"; then
        echo -e "${GREEN}Running${NC}"
    else
        echo -e "${RED}Not Running${NC}"
        ALL_HEALTHY=false
    fi

    # Celery CPU Worker
    echo -n "Celery CPU Worker: "
    if docker compose ps celery-cpu-worker 2>/dev/null | grep -q "Up"; then
        echo -e "${GREEN}Running${NC}"
    else
        echo -e "${RED}Not Running${NC}"
        ALL_HEALTHY=false
    fi

    echo ""
    if [ "$ALL_HEALTHY" = true ]; then
        log_success "All services are healthy"
    else
        log_warn "Some services are unhealthy"
    fi
}

# Database operations
db_operations() {
    local OPERATION="$1"
    shift

    case "$OPERATION" in
        migrate)
            log_header "Running Database Migrations"
            docker compose exec -T backend alembic upgrade head
            log_success "Migrations completed"
            ;;
        reset)
            log_header "Resetting Database"
            log_warn "This will delete all data!"
            echo -n "Are you sure? (y/N): "
            read -r confirm
            if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
                log_info "Cancelled"
                exit 0
            fi

            docker compose down -v postgres
            docker compose up -d postgres
            sleep 5
            docker compose exec -T backend alembic upgrade head
            log_success "Database reset completed"
            ;;
        backup)
            log_header "Creating Database Backup"
            local TIMESTAMP
            TIMESTAMP=$(date +%Y%m%d_%H%M%S)
            local BACKUP_FILE="backups/openaudio_backup_${TIMESTAMP}.sql"

            mkdir -p backups
            docker compose exec -T postgres pg_dump -U postgres openaudio > "$BACKUP_FILE"
            log_success "Backup created: $BACKUP_FILE"
            ;;
        restore)
            local BACKUP_FILE="$1"
            if [ -z "$BACKUP_FILE" ]; then
                log_error "Please specify backup file"
                exit 1
            fi
            if [ ! -f "$BACKUP_FILE" ]; then
                log_error "Backup file not found: $BACKUP_FILE"
                exit 1
            fi

            log_header "Restoring Database"
            docker compose exec -T postgres psql -U postgres openaudio < "$BACKUP_FILE"
            log_success "Database restored from $BACKUP_FILE"
            ;;
        *)
            log_error "Unknown database operation: $OPERATION"
            echo "Available: migrate, reset, backup, restore"
            exit 1
            ;;
    esac
}

# Download ML models
download_models() {
    log_header "Downloading ML Models"

    if [ -f "./scripts/download-models.sh" ]; then
        ./scripts/download-models.sh
    else
        log_error "Model download script not found"
        exit 1
    fi
}

# Build and push Docker images to DockerHub
push_images() {
    if [ -f "./scripts/build-push.sh" ]; then
        ./scripts/build-push.sh "$@"
    else
        log_error "Build/push script not found (only available from cloned repo)"
        exit 1
    fi
}

# Open shell
open_shell() {
    local SERVICE="${1:-backend}"

    log_info "Opening shell in $SERVICE..."

    case "$SERVICE" in
        backend)
            docker compose exec backend /bin/bash || docker compose exec backend /bin/sh
            ;;
        db|postgres)
            docker compose exec postgres psql -U postgres openaudio
            ;;
        redis)
            docker compose exec redis redis-cli
            ;;
        *)
            docker compose exec "$SERVICE" /bin/bash || docker compose exec "$SERVICE" /bin/sh
            ;;
    esac
}

# Build containers
build_containers() {
    log_header "Building Containers"

    detect_hardware

    local COMPOSE_FILES
    COMPOSE_FILES=$(get_compose_files "dev" "$GPU_ENABLED")

    # shellcheck disable=SC2086
    docker compose $COMPOSE_FILES build

    log_success "Build completed"
}

# Rebuild specific service
rebuild_service() {
    local SERVICE="$1"

    if [ -z "$SERVICE" ]; then
        log_error "Please specify a service to rebuild"
        exit 1
    fi

    log_header "Rebuilding $SERVICE"

    docker compose up -d --build "$SERVICE"

    log_success "$SERVICE rebuilt"
}

# Clean up
clean_up() {
    log_header "Cleaning Up"

    log_step "Removing stopped containers..."
    docker container prune -f

    log_step "Removing dangling images..."
    docker image prune -f

    log_step "Removing unused volumes..."
    docker volume prune -f

    log_success "Cleanup completed"
}

# Purge everything
purge_all() {
    log_header "Purging All Data"

    log_warn "This will remove ALL containers, volumes, and data!"
    echo -n "Are you sure? (y/N): "
    read -r confirm
    if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
        log_info "Cancelled"
        exit 0
    fi

    # shellcheck disable=SC2086
    docker compose $MAX_COMPOSE_FILES down -v --rmi all 2>/dev/null || docker compose down -v --rmi all

    log_success "Purge completed"
}

# Print access info
print_access_info() {
    echo ""
    log_header "Access Information"
    echo -e "  Frontend:           ${CYAN}http://localhost:${FRONTEND_PORT:-5473}${NC}"
    echo -e "  Backend API:        ${CYAN}http://localhost:${BACKEND_PORT:-5474}${NC}"
    echo -e "  API Documentation:  ${CYAN}http://localhost:${BACKEND_PORT:-5474}/docs${NC}"
    echo -e "  MinIO Console:      ${CYAN}http://localhost:${MINIO_CONSOLE_PORT:-5479}${NC}"
    echo -e "  Flower Dashboard:   ${CYAN}http://localhost:${FLOWER_PORT:-5475}${NC}"
    echo ""
}

#######################
# MAIN SCRIPT
#######################

# Process commands
if [ $# -eq 0 ]; then
    show_help
    exit 0
fi

COMMAND="$1"
shift

case "$COMMAND" in
    start)
        start_services "$@"
        ;;
    stop)
        stop_services
        ;;
    restart)
        restart_services
        ;;
    status)
        show_status
        ;;
    logs)
        view_logs "$@"
        ;;
    health)
        health_check
        ;;
    db)
        db_operations "$@"
        ;;
    download-models)
        download_models
        ;;
    push)
        push_images "$@"
        ;;
    shell)
        open_shell "$@"
        ;;
    build)
        build_containers
        ;;
    rebuild)
        rebuild_service "$@"
        ;;
    clean)
        clean_up
        ;;
    purge)
        purge_all
        ;;
    help|--help|-h)
        show_help
        ;;
    *)
        log_error "Unknown command: $COMMAND"
        show_help
        exit 1
        ;;
esac

exit 0
