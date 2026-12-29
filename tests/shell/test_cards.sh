#!/bin/bash
# Where the model that hears audio questions (Voxtral) runs beside the audio engine: the function that decides,
# what setup writes for it, and what a start makes of an .env that was changed since.
set -euo pipefail
# shellcheck source=tests/shell/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
# shellcheck source=scripts/common.sh
source "$ROOT/scripts/common.sh"
# shellcheck source=scripts/cards.sh
source "$ROOT/scripts/cards.sh"

# engine card | usable | needed | listen card | its memory | separation card | layout
while IFS='|' read -r name engine usable need listen size sound expected; do
    check "layout: $name" "$expected" "$(listen_layout "$engine" "$usable" "$need" "$listen" "$size" "$sound")"
done << 'TABLE'
12 GB, one card|A|11908|8116|A|12288||off_no_room
16 GB, one card|A|15869|8116|A|16376||off_no_room
24 GB, one card|A|23804|9019|A|24564||shared
exactly enough|A|19380|8116|A|20470||shared
one MiB less|A|19379|8116|A|20470||off_no_room
the engine was not asked|A|||A|49140||off_need_unknown
its need alone is unknown|A|47620||A|49140||off_need_unknown
two cards|A|||B|24564||own
two cards, the engine's is small|A|11908|8116|B|12288||own
a card of its own, exactly enough|A|||B|11264||own
a card of its own that is too small|A|||B|11263||off_no_room
a card of its own of unknown size|A|||B|||own
the separation model's card|A|||B|49140|B|off_sound_card
separation on a third card|A|||B|24564|C|own
one card, separation on another|A|23804|9019|A|24564|B|shared
one card for all three|A|47620|9028|A|49140|A|off_sound_card
TABLE

# card | limit | what the engine leaves out of it
while IFS='|' read -r name total limit expected; do
    check "reserve: $name" "$expected" "$(reserve_beside_limit "$total" "$limit")"
done << 'TABLE'
no limit|49140||11264
the rest of the card is enough|49140|15000|0
exactly enough|49140|35910|0
one MiB less|49140|35911|1
a part of it|24564|20000|7683
none of it|24564|24000|11264
a card of unknown size||15000|11264
TABLE

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export DOCKER_LOG="$tmp/docker.log"
fake_docker "$tmp/bin"
project="$tmp/project"
project_copy "$project"
env_file="$project/.env"
unset MODEL_STORE_DIR HF_TOKEN COMPOSE_FILE COMPOSE_PROJECT_NAME IMAGE_TAG GPU_DEVICE_ID ENGINE_IMAGE ENGINE_MODELS_DIR \
    GPU_SHARE_CARD ENGINE_GPU_DEVICE_ID LISTEN_GPU_DEVICE_ID LISTEN_LAYOUT GPU_MEMORY_LIMIT_GB \
    ENGINE_RESERVED_EXTERNAL_MB ENGINE_SOUND_GPU_DEVICE_ID TEXT_LLM_URL OT_ENGINE__GPU__VRAM_BUDGET_MB

# Present on this machine, so setup pulls nothing.
export DOCKER_IMAGES="repo/a:1"
small="0, GPU-aaaa, 12000, 288, Card A"
large="1, GPU-bbbb, 24544, 20, Card B"
small_budget="vram budget: 5264 of 11908 MB committed, 8116 MB with the lazy Whisper loaded"
large_budget="vram budget: 6167 of 23804 MB committed, 9019 MB with the lazy Whisper loaded"

# setup [VAR=VALUE...] -- [OPTIONS...]: sets $status, $output and $limits, the three settings it decides.
setup() {
    local vars=()
    while [[ "$1" != -- ]]; do
        vars+=("$1")
        shift
    done
    shift
    : > "$DOCKER_LOG"
    status=0
    output="$(env "${vars[@]}" bash "$project/setup-openaudio.sh" --yes --no-models "$@" 2>&1 < /dev/null)" || status=$?
    limits="$(get_env_value LISTEN_LAYOUT "$env_file")|$(get_env_value GPU_MEMORY_LIMIT_GB "$env_file")|$(get_env_value ENGINE_RESERVED_EXTERNAL_MB "$env_file")"
}
asked() { grep -c ' engine-config ' "$DOCKER_LOG" || true; }

setup GPUS="$small" ENGINE_BUDGET="$small_budget" --
check "12 GB: setup succeeds, Voxtral is off and no limit is set" "0 off_no_room||" "$status $limits"
check_contains "it says why" "The card has 11908 MiB, and the audio engine needs 8116 of them" "$output"
check_contains "and what works" "TEXT_LLM_URL" "$output"

setup GPUS="$small"$'\n'"$large" GPU_DEVICE_ID=1 ENGINE_BUDGET="$large_budget" --
check "24 GB: both limits, from one number" "shared|11|11264" "$limits"
check_contains "the engine is asked without the reservation of an earlier run" \
    "-e OT_ENGINE__GPU__RESERVED_EXTERNAL_MB=0 engine-config print --effective --opened-card" "$(cat "$DOCKER_LOG")"
setup GPUS="$small"$'\n'"$large" ENGINE_BUDGET="$large_budget" --
check "another run finds the same" "shared|11|11264" "$limits"
setup GPUS="$small"$'\n'"$large" -- --env-only
check "a run that only writes .env keeps it" "shared|11|11264 0" "$limits $(asked)"
setup GPUS="$small"$'\n'"$large" GPU_DEVICE_ID=0 -- --env-only
check "but not for another card" "off_need_unknown||" "$limits"
setup GPUS="$small"$'\n'"$large" GPU_DEVICE_ID=1 ENGINE_BUDGET="$large_budget" --
setup GPUS="$small"$'\n'"$large" LISTEN_GPU_DEVICE_ID=0 --
check "a second card: each its own, no limit, and the engine is not asked" "own|| 0" "$limits $(asked)"
setup GPUS="$small"$'\n'"$large" LISTEN_GPU_DEVICE_ID=GPU-bbbb ENGINE_BUDGET="$large_budget" --
check "the same card by its UUID is one card" "shared|11|11264" "$limits"
setup GPUS="$small"$'\n'"$large" LISTEN_GPU_DEVICE_ID=0 ENGINE_SOUND_GPU_DEVICE_ID=GPU-aaaa --
check "never on the separation model's card" "off_sound_card||" "$limits"

# A limit of the engine's own share: Voxtral has its room outside it, or as much of it as there is.
limited() { echo "vram budget: 6167 of $1 MB committed, 9019 MB with the lazy Whisper loaded"; }
setup GPUS="$small"$'\n'"$large" LISTEN_GPU_DEVICE_ID=1 OT_ENGINE__GPU__VRAM_BUDGET_MB=10000 ENGINE_BUDGET="$(limited 10000)" --
check "a limit that leaves the room: the engine keeps all of it" "shared|11|0" "$limits"
setup GPUS="$small"$'\n'"$large" OT_ENGINE__GPU__VRAM_BUDGET_MB=20000 ENGINE_BUDGET="$(limited 20000)" --
check "a limit that leaves a part of it: the engine leaves the rest" "shared|11|7683" "$limits"
setup GPUS="$small"$'\n'"$large" GPU_DEVICE_ID=0 LISTEN_GPU_DEVICE_ID=0 ENGINE_SOUND_GPU_DEVICE_ID=1 \
    OT_ENGINE__GPU__VRAM_BUDGET_MB=10000 ENGINE_BUDGET="$(limited 10000)" --
check "a limit on a card without the room for both" "off_no_room||" "$limits"
check_contains "it says what the card has, not the limit" "The card has 11796 MiB, and the audio engine needs 9019" "$output"
setup GPUS="$small"$'\n'"$large" GPU_DEVICE_ID=1 LISTEN_GPU_DEVICE_ID=1 ENGINE_SOUND_GPU_DEVICE_ID=0 --
sed -i '/^OT_ENGINE__GPU__VRAM_BUDGET_MB=/d' "$env_file"
setup GPUS="$small"$'\n'"$large" ENGINE_BUDGET="$large_budget" --
check "without the limit it is as before" "shared|11|11264" "$limits"

# What cannot be asked is never guessed.
for case in ENGINE_ASK_FAIL=1 ENGINE_BUDGET="vram budget: not evaluated, a term is pending" \
    ENGINE_BUDGET="vram budget: 1 MB" ENGINE_BUDGET=; do
    setup GPUS="$small"$'\n'"$large" LISTEN_GPU_DEVICE_ID=1 ENGINE_BUDGET="$large_budget" "$case" --
    check "$case: off" "0 off_need_unknown||" "$status $limits"
    check_contains "$case: it says so" "could not be asked" "$output"
done
setup GPUS="$small"$'\n'"$large" ENGINE_BUDGET="vram budget: 5264 of 23804 MB committed" --
check "an engine without a lazy speech model needs what it holds" "shared|11|11264" "$limits"

# A person's own choices.
setup GPUS="$small"$'\n'"$large" LISTEN_LAYOUT=off --
check "off in the environment switches it off, and the limits go" "off||" "$limits"
setup GPUS="$small"$'\n'"$large" ENGINE_BUDGET="$large_budget" --
check "and it stays off" "off||" "$limits"
set_env_value GPU_MEMORY_LIMIT_GB 9 "$env_file"
setup GPUS="$small"$'\n'"$large" --
check "a cap somebody set without a reservation is kept" "off|9|" "$limits"
setup GPUS="$small"$'\n'"$large" LISTEN_LAYOUT=auto ENGINE_BUDGET="$large_budget" --
check "auto lets setup decide again" "shared|11|11264" "$limits"
check_contains "it says that the cap is replaced" "GPU_MEMORY_LIMIT_GB in .env is replaced" "$output"
setup GPUS="$small"$'\n'"$large" GPU_DEVICE_ID=none --
check "without a card there is no layout" "0 ||" "$status $limits"
rm -f "$env_file"
setup GPUS="$small"$'\n'"$large" ENGINE_GPU_DEVICE_ID=1 LISTEN_GPU_DEVICE_ID=0 --
check "two cards named at once need no third answer" "0 own|| 1" "$status $limits $(get_env_value GPU_DEVICE_ID "$env_file")"
rm -f "$env_file"
setup GPUS="$large" -- --env-only
check "a new .env alone cannot know what the engine needs" "off_need_unknown||" "$limits"
check_contains "and says how to find out" "without --env-only" "$output"

# A start. The .env is one of two cards, each its own.
rm -f "$env_file"
setup GPUS="$small"$'\n'"$large" ENGINE_GPU_DEVICE_ID=1 LISTEN_GPU_DEVICE_ID=0 --
mkdir -p "$project/engine_models"
echo '{}' > "$project/engine_models/engine-provision.json"
cp "$env_file" "$tmp/env"
start() {
    : > "$DOCKER_LOG"
    status=0
    output="$(env GPUS="$small"$'\n'"$large" "$@" "$project/openaudio.sh" start 2>&1 < /dev/null)" || status=$?
    ups="$(grep -c '^compose up' "$DOCKER_LOG" || true)"
}
start
check "two cards: it starts" "0 1" "$status $ups"
start GPU_APPS="GPU-aaaa, 4242, python train.py, 9000 MiB"
check "a program on the GPU worker's card stops it" "1 0" "$status $ups"
check_contains "and is named" "python train.py" "$output"
start GPU_APPS="GPU-bbbb, 4243, python other.py, 9000 MiB"
check "so does one on the engine's" "1 0" "$status $ups"
start LISTEN_GPU_DEVICE_ID=GPU-bbbb
check "one card where setup found two is refused" "1 0" "$status $ups"
check_contains "with what to do" "run ./setup-openaudio.sh" "$output"
start LISTEN_GPU_DEVICE_ID=none
check "a setting for a card is no switch" "1 0" "$status $ups"
check_contains "it names the switch" "LISTEN_LAYOUT=off" "$output"
start LISTEN_LAYOUT=shared GPU_MEMORY_LIMIT_GB=11
check "a cap without its reservation is refused" "1 0" "$status $ups"
start LISTEN_LAYOUT=shared GPU_MEMORY_LIMIT_GB=11 ENGINE_RESERVED_EXTERNAL_MB=11264 LISTEN_GPU_DEVICE_ID=1
check "both together start" "0 1" "$status $ups"
start LISTEN_LAYOUT=on
check "an unknown layout is refused" "1 0" "$status $ups"
# An .env from before the layouts: one setting for the card, and it starts as it did.
sed -i -e '/^LISTEN_/d' -e '/^ENGINE_GPU_DEVICE_ID/d' -e '/^ENGINE_RESERVED/d' "$env_file"
start
check "an .env without a layout starts" "0 1" "$status $ups"
check_contains "with a warning" "Nothing keeps audio questions (Voxtral) and the audio engine apart" "$output"
finish
