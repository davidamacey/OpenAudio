#!/bin/bash
# Build the four OpenAudio images one at a time, scan each with Trivy and push them to Docker Hub.
# Nothing is pushed unless every image passes scripts/release/trivy_gate.sh.
#
# Usage: ./scripts/build-push.sh [options]
#   --only NAME        backend, gpu, frontend or postgres (repeatable)
#   --version=X.Y.Z    version tag (default: the VERSION file)
#   --no-push          build and scan only; :latest is moved by a push alone, never by a build
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
# shellcheck source=scripts/common.sh
source scripts/common.sh

REPOSITORY="${OPENAUDIO_REPOSITORY:-davidamacey}"
ALL_IMAGES=(backend gpu frontend postgres)

build_args() {
    case "$1" in
        backend) echo "--file backend/Dockerfile --target prod --build-context project=. backend" ;;
        gpu) echo "--file backend/Dockerfile.gpu --target prod --build-context project=. backend" ;;
        frontend) echo "--file frontend/Dockerfile.prod frontend" ;;
        postgres) echo "--file docker/postgres/Dockerfile docker/postgres" ;;
        *) die "unknown image: $1 (one of ${ALL_IMAGES[*]})" ;;
    esac
}

main() {
    local push=true version images=() name args
    version="$(< VERSION)"
    while (($# > 0)); do
        case "$1" in
            --only)
                [[ $# -ge 2 ]] || die "--only needs an image name"
                images+=("$2")
                shift
                ;;
            --version=*) version="${1#*=}" ;;
            --no-push) push=false ;;
            --help | -h)
                sed -n '2,8p' scripts/build-push.sh
                return 0
                ;;
            *) die "unknown option: $1" ;;
        esac
        shift
    done
    ((${#images[@]} > 0)) || images=("${ALL_IMAGES[@]}")
    for name in "${images[@]}"; do
        build_args "$name" > /dev/null
    done

    require_docker
    command -v trivy > /dev/null 2>&1 || die "trivy is required: https://trivy.dev/latest/getting-started/installation/"

    local tags=()
    for name in "${images[@]}"; do
        local image="$REPOSITORY/openaudio-$name"
        log_header "$image:$version"
        read -ra args <<< "$(build_args "$name")"
        docker build --tag "$image:$version" "${args[@]}"
        scripts/release/trivy_gate.sh image "$image:$version"
        tags+=("$image:$version")
    done

    if [[ "$push" != true ]]; then
        log_success "Built and scanned: ${tags[*]}"
        return 0
    fi
    local tag
    for tag in "${tags[@]}"; do
        docker push "$tag"
        docker tag "$tag" "${tag%:*}:latest"
        docker push "${tag%:*}:latest"
    done
    log_success "Pushed: ${tags[*]}"
}

main "$@"
