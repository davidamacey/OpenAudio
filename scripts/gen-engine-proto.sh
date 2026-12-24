#!/bin/bash
# The engine's contract in this repository: engine-contract/engine.proto is an exact copy of the engine's
# file, engine-contract/VERSION says which engine it came from, and backend/app/engine/_gen holds the
# Python code generated from it.
#
#   scripts/gen-engine-proto.sh --from <OpenTranscribe checkout>   take the contract again, then generate
#   scripts/gen-engine-proto.sh                                    generate from the copy
#   scripts/gen-engine-proto.sh --check                            exit 1 when the copy is not the one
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

sha_of() { sha256sum "$1" | cut -d' ' -f1; }

pinned="$(sed -n 's/^grpcio-tools==\([^[:space:]#;]*\).*/\1/p' "$ROOT/backend/requirements/dev.in")"
[[ -n "$pinned" ]] || fail 2 "no grpcio-tools pin in backend/requirements/dev.in"
found="$("$PYTHON" -c 'from importlib.metadata import version; print(version("grpcio-tools"))' 2> /dev/null || true)"
[[ "$found" == "$pinned" ]] \
    || fail 2 "$PYTHON has grpcio-tools '${found:-none}', $pinned is needed: install backend/requirements/dev.lock"

if [[ -n "$FROM" ]]; then
    proto="$FROM/engine/proto/ot_engine/v1/engine.proto"
    [[ -f "$proto" ]] || fail 2 "no contract at $proto"
    engine="$(sed -n '/^\[workspace\.package\]/,/^\[/s/^version = "\(.*\)"$/\1/p' "$FROM/engine/Cargo.toml")"
    contract="$(sed -n 's/^pub const CONTRACT_VERSION: (u32, u32) = (\([0-9]*\), \([0-9]*\));$/\1.\2/p' \
        "$FROM/engine/crates/ot-engine-proto/src/lib.rs")"
    [[ -n "$engine" && -n "$contract" ]] || fail 2 "cannot read the engine's version from $FROM/engine"
    mkdir -p "$CONTRACT"
    cp "$proto" "$CONTRACT/engine.proto"
    printf 'engine=%s\ncontract=%s\nsha256=%s\n' "$engine" "$contract" "$(sha_of "$proto")" > "$CONTRACT/VERSION"
fi

recorded="$(sed -n 's/^sha256=//p' "$CONTRACT/VERSION")"
[[ "$(sha_of "$CONTRACT/engine.proto")" == "$recorded" ]] \
    || fail 1 "engine-contract/engine.proto is not the file VERSION names; copy it again with --from, never edit it"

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
