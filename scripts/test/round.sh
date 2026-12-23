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
# The stack tiers (stack, e2e, browser) replace the running instance's containers with the images the
# images tier built. The gpu tier uses GPU_DEVICE_ID (default 0); check that the GPU is free first.
# A red tier is never retried into green. Exit 0 only when every tier that ran passed.
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 2

DEV="COMPOSE_FILE=docker-compose.yml:docker-compose.override.yml docker compose run --rm --no-deps -T"
UNIT=".venv/bin/pytest -m 'not (db or gpu or e2e)' backend/tests tests/scripts integrations/openwebui/tests"

# Tier name -> command. Keep the names in step with scripts/guards/tiers.toml.
declare -A TIER_CMD=(
    [precommit]=".venv/bin/pre-commit run --all-files && .venv/bin/pre-commit run --all-files --hook-stage pre-push"
    [unit]="$UNIT"
    [shell]='for t in tests/shell/test_*.sh; do timeout 300 "$t" || exit 1; done'
    [frontend]="cd frontend && npm ci && npm run check && npm run lint && npm test && npm run build"
    [images]="scripts/build-push.sh --no-push"
    [db]="$DEV backend pytest -m db -p no:cacheprovider --timeout=300"
    [stack]="./openaudio.sh start && ./openaudio.sh health"
    [e2e]="$DEV -e OPENAUDIO_E2E_URL=http://backend:8080 backend pytest -m e2e -p no:cacheprovider --timeout=900"
    [browser]="cd frontend && BASE_URL=\${BASE_URL:-http://localhost:5473} npm run test:e2e"
    [gpu]="GPU_DEVICE_ID=\${GPU_DEVICE_ID:-0} $DEV celery-gpu-worker pytest -m gpu -p no:cacheprovider --timeout=900"
    [fresh]="scripts/test/fresh_install.sh"
)
ORDER=(precommit unit shell frontend images db stack e2e browser gpu fresh)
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
ran=() skipped=() red=()
for tier in "${ORDER[@]}"; do
    if [[ ! " ${wanted[*]} " =~ \ ${tier}\  ]]; then
        skipped+=("$tier")
        continue
    fi
    start=$SECONDS
    timeout "$TIER_TIMEOUT" bash -c "${TIER_CMD[$tier]}" > "$out/$tier.log" 2>&1
    rc=$?
    status=pass
    if [[ $rc -ne 0 ]]; then
        status=FAIL
        red+=("$tier")
    fi
    printf '%s\t%s\t%d\t%s\n' "$tier" "$status" "$((SECONDS - start))" "$out/$tier.log" >> "$out/status.tsv"
    ran+=("$tier")
done

{
    echo "commit: $head"
    echo "date: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "tiers run: ${ran[*]:-none}"
    echo "tiers not run: ${skipped[*]:-none}"
    if [[ ${#red[@]} -eq 0 ]]; then
        if [[ ${#skipped[@]} -eq 0 ]]; then
            echo "verdict: PASS"
        else
            echo "verdict: PASS (partial)"
        fi
    else
        echo "verdict: FAIL (${red[*]})"
    fi
} > "$out/verdict.txt"
cat "$out/verdict.txt"
[[ ${#red[@]} -eq 0 ]]
