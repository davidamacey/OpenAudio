#!/bin/bash
# round.sh on a copy of the project against a fake docker and a fake trivy: the tiers that start the stack
# run only when every image was built from the commit under test, and a red scan alone does not stop them.
set -euo pipefail
# shellcheck source=tests/shell/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export DOCKER_LOG="$tmp/docker.log" IMAGE_DB="$tmp/images"
project="$tmp/project"
: > "$IMAGE_DB"

mkdir -p "$tmp/bin" "$project/scripts/test" "$project/scripts/release" "$project/.venv/bin" "$project/frontend"
# Images are "ref id" lines; an id is new for each build.
cat > "$tmp/bin/docker" << 'FAKE'
#!/bin/bash
echo "$*" >> "$DOCKER_LOG"
id_of() { awk -v ref="$1" '$1 == ref { id = $2 } END { if (id) print id; else exit 1 }' "$IMAGE_DB"; }
case "$1 ${2:-}" in
    "build "*)
        [[ -z "${BUILD_FAIL_ON:-}" || "$*" != *"openaudio-$BUILD_FAIL_ON:"* ]] || exit 1
        id="id-$(wc -l < "$IMAGE_DB")"
        while (($# > 0)); do
            [[ "$1" != --tag ]] || echo "$2 $id" >> "$IMAGE_DB"
            shift
        done
        ;;
    "image inspect") id_of "${!#}" ;;
    "tag "*) id="$(id_of "$2")" && echo "$3 $id" >> "$IMAGE_DB" ;;
    "ps "*) printf '%s\n' "${RUNNING_FROM:-}" ;;
esac
FAKE
cat > "$tmp/bin/trivy" << 'FAKE'
#!/bin/bash
[[ -z "${TRIVY_FAIL_ON:-}" || "$*" != *"openaudio-$TRIVY_FAIL_ON:"* ]]
FAKE
printf '#!/bin/sh\nprintf "Avail\\n900G\\n"\n' > "$tmp/bin/df"
for tool in npm curl gh; do
    printf '#!/bin/sh\nexit 0\n' > "$tmp/bin/$tool"
done
chmod +x "$tmp/bin/"*
PATH="$tmp/bin:$PATH"

cp "$ROOT/scripts/test/round.sh" "$project/scripts/test/"
cp "$ROOT/scripts/build-push.sh" "$ROOT/scripts/common.sh" "$project/scripts/"
cp "$ROOT/scripts/release/trivy_gate.sh" "$project/scripts/release/"
export TAG_LOG="$tmp/tags"
for script in openaudio.sh scripts/test/fresh_install.sh .venv/bin/pytest; do
    printf '#!/bin/sh\necho "$0 $IMAGE_TAG" >> "$TAG_LOG"\n' > "$project/$script"
    chmod +x "$project/$script"
done
echo 9.9.0 > "$project/VERSION"
touch "$project/frontend/.keep"
git -C "$project" init -q
commit() {
    git -C "$project" add -A
    git -C "$project" -c user.name=t -c user.email=t@example.invalid -c commit.gpgsign=false \
        -c core.hooksPath=/dev/null commit -q --allow-empty -m "$1"
}
commit first

STACK_TIERS=(stack e2e browser gpu fresh)
ALL_TIERS="images,stack,e2e,browser,gpu,fresh"

round() {
    status=0
    rm -rf "$tmp/out"
    : > "$TAG_LOG"
    "$project/scripts/test/round.sh" --out "$tmp/out" --only "$1" > "$tmp/log" 2>&1 || status=$?
}
tier() { awk -F '\t' -v tier="$1" '$1 == tier { print $2 }' "$tmp/out/status.tsv"; }
stack_tiers() {
    local name out=()
    for name in "${STACK_TIERS[@]}"; do out+=("$(tier "$name")"); done
    echo "${out[*]}"
}

unset IMAGE_TAG COMPOSE_PROJECT_NAME COMPOSE_FILE
round "$ALL_TIERS"
check "a clean round passes" 0 "$status"
tag="9.9.0-g$(git -C "$project" rev-parse --short=12 HEAD)"
check "the stack and the fresh install run the round's images" "$tag" \
    "$(awk '/openaudio.sh|fresh_install.sh/ { print $2 }' "$TAG_LOG" | sort -u)"
check "no image of another instance is replaced: every tag written is the round's" "$tag" \
    "$(awk '{ sub(/.*:/, "", $1); print $1 }' "$IMAGE_DB" | sort -u)"
check "and runs every stack tier" "pass pass pass pass pass" "$(stack_tiers)"

commit second
export TRIVY_FAIL_ON=backend
round "$ALL_TIERS"
check "a failed scan fails the round" 1 "$status"
check "the images tier is red" FAIL "$(tier images)"
check "every image is still built" 4 "$(grep -c "^build .*9.9.0-g$(git -C "$project" rev-parse --short=12 HEAD)" "$DOCKER_LOG" || true)"
check "the scan alone blocks no tier" "pass pass pass pass pass" "$(stack_tiers)"
unset TRIVY_FAIL_ON

commit third
export BUILD_FAIL_ON=frontend
round "$ALL_TIERS"
check "a failed build fails the round" 1 "$status"
check "no stack tier tests the old frontend" "blocked blocked blocked blocked blocked" "$(stack_tiers)"
check_contains "the reason names the image" openaudio-frontend "$(cat "$tmp/out/e2e.log" 2> /dev/null)"
check_contains "and the verdict says so" "blocked: stack e2e browser gpu fresh" "$(cat "$tmp/out/verdict.txt")"
unset BUILD_FAIL_ON

round stack
check "a rerun without the images tier is blocked for the unbuilt commit" blocked "$(tier stack)"
round images
round stack
check "and runs once the images are this commit's" pass "$(tier stack)"

export RUNNING_FROM="$tmp/elsewhere"
round stack
check "a stack of the same name from another folder is not replaced" 2 "$status"
check_contains "the reason names it" "openaudio runs from $tmp/elsewhere" "$(cat "$tmp/log")"
check "nothing ran" "" "$(cat "$TAG_LOG")"
round images
check "images alone touch no stack" 0 "$status"
RUNNING_FROM="$(cd "$project" && pwd -P)" round stack
check "the round's own stack is replaced" pass "$(tier stack)"
unset RUNNING_FROM

touch "$project/uncommitted"
round stack
check "images of the clean commit do not stand for a changed tree" blocked "$(tier stack)"
finish
