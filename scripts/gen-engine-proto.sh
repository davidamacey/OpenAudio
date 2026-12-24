#!/bin/bash
# The engine's contract in this repository: engine-contract/engine.proto and event-vectors.json (what a client
# must find in a table of scores) are exact copies of the engine's files, engine-contract/VERSION says which
# engine they came from, and backend/app/engine/_gen holds the Python code generated from the first.
#
#   scripts/gen-engine-proto.sh --from <OpenTranscribe checkout>   take the contract again, then generate
#   scripts/gen-engine-proto.sh                                    generate from the copy
#   scripts/gen-engine-proto.sh --check                            exit 1 when a copy is not the one
#                                                                  VERSION names or the code is not its own
#   --python EXE   an interpreter with the pinned grpcio-tools (default: .venv/bin/python)
#
# Exit codes: 0 ok, 1 drift, 2 usage or environment.
#
# protoc writes an absolute import named after the proto's path (grpc/grpc#9575). `-I<virtual>=<disk>` maps
# the file to app/engine/_gen, so that import resolves in the backend and generated code is never edited.
# The generator must not be newer than the installed protobuf
# (https://protobuf.dev/support/cross-version-runtime-guarantee/); dev.in and api.in pin the pair.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTRACT="$ROOT/engine-contract"
PKG="app/engine/_gen"
GENERATED=(engine_pb2.py engine_pb2.pyi engine_pb2_grpc.py)
PYTHON="$ROOT/.venv/bin/python"
CHECK=0
FROM=""

fail() {
    echo "gen-engine-proto: $2" >&2
    exit "$1"
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --check) CHECK=1 && shift ;;
        --from) FROM="${2:?--from needs an OpenTranscribe checkout}" && shift 2 ;;
        --python) PYTHON="${2:?--python needs a value}" && shift 2 ;;
        *) fail 2 "unknown argument: $1" ;;
    esac
done
[[ -z "$FROM" || "$CHECK" -eq 0 ]] || fail 2 "--from and --check exclude each other"

# The copied files, and the line of VERSION with the hash of each.
declare -A COPIES=(["engine.proto"]=sha256 ["event-vectors.json"]=vectors_sha256)

sha_of() { sha256sum "$1" | cut -d' ' -f1; }

pinned="$(sed -n 's/^grpcio-tools==\([^[:space:]#;]*\).*/\1/p' "$ROOT/backend/requirements/dev.in")"
[[ -n "$pinned" ]] || fail 2 "no grpcio-tools pin in backend/requirements/dev.in"
found="$("$PYTHON" -c 'from importlib.metadata import version; print(version("grpcio-tools"))' 2> /dev/null || true)"
[[ "$found" == "$pinned" ]] \
    || fail 2 "$PYTHON has grpcio-tools '${found:-none}', $pinned is needed: install backend/requirements/dev.lock"

if [[ -n "$FROM" ]]; then
    source="$FROM/engine/proto/ot_engine/v1"
    for name in "${!COPIES[@]}"; do
        [[ -f "$source/$name" ]] || fail 2 "no $name in $source"
    done
    engine="$(sed -n '/^\[workspace\.package\]/,/^\[/s/^version = "\(.*\)"$/\1/p' "$FROM/engine/Cargo.toml")"
    contract="$(sed -n 's/^pub const CONTRACT_VERSION: (u32, u32) = (\([0-9]*\), \([0-9]*\));$/\1.\2/p' \
        "$FROM/engine/crates/ot-engine-proto/src/lib.rs")"
    [[ -n "$engine" && -n "$contract" ]] || fail 2 "cannot read the engine's version from $FROM/engine"
    mkdir -p "$CONTRACT"
    printf 'engine=%s\ncontract=%s\n' "$engine" "$contract" > "$CONTRACT/VERSION"
    for name in engine.proto event-vectors.json; do
        cp "$source/$name" "$CONTRACT/$name"
        printf '%s=%s\n' "${COPIES[$name]}" "$(sha_of "$source/$name")" >> "$CONTRACT/VERSION"
    done
fi

for name in "${!COPIES[@]}"; do
    recorded="$(sed -n "s/^${COPIES[$name]}=//p" "$CONTRACT/VERSION")"
    [[ -n "$recorded" && -f "$CONTRACT/$name" && "$(sha_of "$CONTRACT/$name")" == "$recorded" ]] \
        || fail 1 "engine-contract/$name is not the file VERSION names; copy it again with --from, never edit it"
done

out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
"$PYTHON" -m grpc_tools.protoc "-I$PKG=$CONTRACT" \
    "--python_out=$out" "--pyi_out=$out" "--grpc_python_out=$out" "$CONTRACT/engine.proto"

for name in "${GENERATED[@]}"; do
    if [[ "$CHECK" -eq 0 ]]; then
        cp "$out/$PKG/$name" "$ROOT/backend/$PKG/$name"
    elif ! cmp -s "$out/$PKG/$name" "$ROOT/backend/$PKG/$name"; then
        fail 1 "backend/$PKG/$name is not what the contract generates; run scripts/gen-engine-proto.sh"
    fi
done
