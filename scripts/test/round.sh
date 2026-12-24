#!/bin/bash
# Release round: every test tier of scripts/guards/tiers.toml, the image gate and a fresh install, on one
# pinned commit. It never tags or pushes. Skeleton: the release-round skill of the claude-setup kit.
#
# usage: scripts/test/round.sh [--preflight] [--only t1,t2] [--expect-head SHA] [--out DIR]
#   --preflight        check tools, disk and the tree, run no tier
#   --only LIST        run only these tiers (a fix round reruns only the tiers the fixes touched)
#   --expect-head SHA  pin the commit: fail unless HEAD is SHA and the tree is clean
#   --out DIR          results: status.tsv (one row per tier) and verdict.txt (names the commit)
#
# The stack tiers (stack, e2e, browser) replace the containers of the instance that COMPOSE_PROJECT_NAME names
# with the images the images tier built; beside another installation give the round a name and ports of its own.
# It is refused while a stack of that name runs from another folder. The gpu, stack and fresh tiers use
# GPU_DEVICE_ID, from the environment or .env; check that the GPU is free first.
# The images tier tags each image with the commit. A tier that starts the stack (stack, e2e, browser,
# gpu, fresh) is `blocked`, not run, unless every image was built from this commit; a red image scan
# alone does not block it. A red tier is never retried into green. Exit 0 only when every tier asked
# for ran and passed.
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 2
# shellcheck source=scripts/common.sh
source scripts/common.sh

DEV="COMPOSE_FILE=docker-compose.yml:docker-compose.override.yml docker compose run --rm --no-deps -T"
UNIT=".venv/bin/pytest -m 'not (db or gpu or e2e)' backend/tests tests/scripts integrations/openwebui/tests"

# Tier name -> command. Keep the names in step with scripts/guards/tiers.toml.
declare -A TIER_CMD=(
    [precommit]=".venv/bin/pre-commit run --all-files && .venv/bin/pre-commit run --all-files --hook-stage pre-push"
    [unit]="$UNIT"
    [shell]='for t in tests/shell/test_*.sh; do timeout 300 "$t" || exit 1; done'
    [frontend]="cd frontend && npm ci && npm run check && npm run lint && npm test && npm run build"
    [images]="build_images"
    [db]="$DEV backend pytest -m db -p no:cacheprovider --timeout=300"
    [stack]="export IMAGE_TAG=\$ROUND_TAG; ./openaudio.sh start && ./openaudio.sh health"
    [e2e]="$DEV -e OPENAUDIO_E2E_URL=http://backend:8080 backend pytest -m e2e -p no:cacheprovider --timeout=900"
    [browser]="cd frontend && BASE_URL=\${BASE_URL:-http://localhost:5473} npm run test:e2e"
    [gpu]="$DEV celery-gpu-worker pytest -m gpu -p no:cacheprovider --timeout=900"
    [fresh]="IMAGE_TAG=\$ROUND_TAG scripts/test/fresh_install.sh"
)
ORDER=(precommit unit shell frontend images db stack e2e browser gpu fresh)
NEEDS_IMAGES=(stack e2e browser gpu fresh)
# These start, replace or write to the instance that COMPOSE_PROJECT_NAME names.
ON_THE_INSTANCE=(db stack e2e browser gpu)
REQUIRED_TOOLS=(git bash docker npm trivy curl)
MIN_FREE_GB=60
TIER_TIMEOUT="${TIER_TIMEOUT:-5400}"

only="" expect="" out="" preflight=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        --preflight)
            preflight=1
            shift
            ;;
        --only)
            only="$2"
            shift 2
            ;;
        --expect-head)
            expect="$2"
            shift 2
            ;;
        --out)
            out="$2"
            shift 2
            ;;
        *)
            echo "unknown option: $1" >&2
            exit 2
            ;;
    esac
done

head="$(git rev-parse HEAD)" || exit 2
fail=0

export REPOSITORY="${OPENAUDIO_REPOSITORY:-davidamacey}" # as scripts/build-push.sh names them
export IMAGES="backend gpu frontend postgres"
# The tag of an image built from this tree; a changed tree is not the commit.
ROUND_TAG="$(< VERSION)-g${head:0:12}"
[[ -z "$(git status --porcelain)" ]] || ROUND_TAG+="-dirty"
export ROUND_TAG

# One image at a time, so a failed build or scan leaves the others built. build-push.sh tags a build
# with --version before it scans it, so an image carrying ROUND_TAG was built from this commit
# whether or not its scan passed. No other tag is written: another instance on this machine may run the
# release's version or `latest`.
build_images() {
    local name rc=0
    for name in $IMAGES; do
        scripts/build-push.sh --no-push --only "$name" --version="$ROUND_TAG" || rc=1
    done
    return "$rc"
}
export -f build_images

# The images that were not built from this commit; nothing when all were.
stale_images() {
    local name stale=()
    for name in $IMAGES; do
        docker image inspect "$REPOSITORY/openaudio-$name:$ROUND_TAG" > /dev/null 2>&1 || stale+=("openaudio-$name")
    done
    echo "${stale[*]}"
}

# The folder of another installation whose stack runs under this round's instance name; nothing when none does.
foreign_stack() {
    local folder
    while read -r folder; do
        [[ -z "$folder" || "$folder" == "$PWD" ]] || echo "$folder"
    done < <(docker ps --filter "label=com.docker.compose.project=$(project_name)" \
        --format '{{.Label "com.docker.compose.project.working_dir"}}' | sort -u)
}

check_preflight() {
    for tool in "${REQUIRED_TOOLS[@]}"; do
        command -v "$tool" > /dev/null || {
            echo "preflight: missing tool $tool" >&2
            fail=1
        }
    done
    [[ -x .venv/bin/pytest ]] || {
        echo "preflight: no .venv (see README, Development)" >&2
        fail=1
    }
    local free
    free="$(df -BG --output=avail . | tail -1 | tr -dc '0-9')"
    [[ "$free" -ge "$MIN_FREE_GB" ]] || {
        echo "preflight: only ${free} GB free (need $MIN_FREE_GB)" >&2
        fail=1
    }
    if [[ -n "$expect" ]]; then
        [[ "$head" == "$expect"* ]] || {
            echo "preflight: HEAD is $head, expected $expect" >&2
            fail=1
        }
        [[ -z "$(git status --porcelain)" ]] || {
            echo "preflight: the tree is not clean" >&2
            fail=1
        }
    fi
    if command -v gh > /dev/null; then
        gh auth status --active > /dev/null 2>&1 || echo "preflight: warning, no active gh account" >&2
    fi
    return "$fail"
}

check_preflight || exit 2
if [[ "$preflight" -eq 1 ]]; then
    echo "preflight ok at $head"
    exit 0
fi

out="${out:-.claude/tmp/round-$(date +%Y%m%d-%H%M%S)}"
mkdir -p "$out"
printf 'tier\tstatus\tseconds\tlog\n' > "$out/status.tsv"

wanted=("${ORDER[@]}")
[[ -n "$only" ]] && IFS=',' read -r -a wanted <<< "$only"
for tier in "${wanted[@]}"; do
    [[ -n "${TIER_CMD[$tier]+x}" ]] || {
        echo "unknown tier: $tier (one of ${ORDER[*]})" >&2
        exit 2
    }
done
for tier in "${ON_THE_INSTANCE[@]}"; do
    [[ " ${wanted[*]} " =~ \ ${tier}\  ]] || continue
    foreign="$(foreign_stack)"
    [[ -z "$foreign" ]] || {
        echo "refused: an instance named $(project_name) runs from $foreign; set COMPOSE_PROJECT_NAME and ports" >&2
        exit 2
    }
    break
done
record() { # tier status seconds
    printf '%s\t%s\t%d\t%s\n' "$1" "$2" "$3" "$out/$1.log" >> "$out/status.tsv"
}

ran=() skipped=() red=() blocked=()
for tier in "${ORDER[@]}"; do
    if [[ ! " ${wanted[*]} " =~ \ ${tier}\  ]]; then
        skipped+=("$tier")
        continue
    fi
    if [[ " ${NEEDS_IMAGES[*]} " =~ \ ${tier}\  ]]; then
        unbuilt="$(stale_images)"
        if [[ -n "$unbuilt" ]]; then
            echo "blocked: not built from $head: $unbuilt (run the images tier)" > "$out/$tier.log"
            record "$tier" blocked 0
            blocked+=("$tier")
            continue
        fi
    fi
    start=$SECONDS
    timeout "$TIER_TIMEOUT" bash -c "${TIER_CMD[$tier]}" > "$out/$tier.log" 2>&1
    rc=$?
    status=pass
    if [[ $rc -ne 0 ]]; then
        status=FAIL
        red+=("$tier")
    fi
    record "$tier" "$status" "$((SECONDS - start))"
    ran+=("$tier")
done

{
    echo "commit: $head"
    echo "date: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "tiers run: ${ran[*]:-none}"
    echo "tiers not run: ${skipped[*]:-none}"
    if [[ ${#red[@]} -eq 0 && ${#blocked[@]} -eq 0 ]]; then
        if [[ ${#skipped[@]} -eq 0 ]]; then
            echo "verdict: PASS"
        else
            echo "verdict: PASS (partial)"
        fi
    else
        echo "verdict: FAIL (${red[*]:-none red}${blocked[*]:+; blocked: ${blocked[*]}})"
    fi
} > "$out/verdict.txt"
cat "$out/verdict.txt"
[[ ${#red[@]} -eq 0 && ${#blocked[@]} -eq 0 ]]
