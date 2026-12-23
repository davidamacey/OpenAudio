#!/bin/bash
# trivy_gate.sh against a fake trivy that records its arguments: the scan gets time enough for the GPU image
# (Trivy's own 5 minute default timed out on it, release round 2026-12-23), and an allowlist line needs a reason.
set -uo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin"
cat > "$tmp/bin/trivy" << 'FAKE'
#!/bin/bash
echo "$*" > "$TRIVY_ARGS"
FAKE
chmod +x "$tmp/bin/trivy"
export PATH="$tmp/bin:$PATH" TRIVY_ARGS="$tmp/args"
printf 'CVE-2026-0001 # a reason\n' > "$tmp/allow.txt"

gate() { "$ROOT/scripts/release/trivy_gate.sh" --allowlist "$tmp/allow.txt" image some/image:1; }

unset TRIVY_TIMEOUT
gate
check "the gate passes when trivy does" 0 "$?"
check_contains "a scan may take 30 minutes by default" "--timeout 30m" "$(cat "$TRIVY_ARGS")"

TRIVY_TIMEOUT=45m gate
check_contains "TRIVY_TIMEOUT overrides it" "--timeout 45m" "$(cat "$TRIVY_ARGS")"

printf 'CVE-2026-0002\n' > "$tmp/allow.txt"
gate 2> /dev/null
check "an allowlist line with no reason is refused" 2 "$?"

exit $((FAILURES > 0))
