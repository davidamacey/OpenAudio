#!/bin/bash
# Small assertions shared by the shell tests, a fake `docker` that records its arguments, and a copy of the
# project so no test touches the checkout.

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export ROOT
FAILURES=0

check() {
    local name="$1" expected="$2" actual="$3"
    if [[ "$expected" == "$actual" ]]; then
        echo "ok   $name"
    else
        echo "FAIL $name: expected [$expected] got [$actual]"
        FAILURES=$((FAILURES + 1))
    fi
}

check_contains() {
    local name="$1" needle="$2" haystack="$3"
    if [[ "$haystack" == *"$needle"* ]]; then
        echo "ok   $name"
    else
        echo "FAIL $name: [$needle] not in [$haystack]"
        FAILURES=$((FAILURES + 1))
    fi
}

# fake_docker DIR: put a `docker` on PATH that appends its arguments to $DOCKER_LOG and answers `ps` with
# $DOCKER_PS.
fake_docker() {
    mkdir -p "$1"
    cat > "$1/docker" << 'FAKE'
#!/bin/bash
echo "$*" >> "$DOCKER_LOG"
case "$*" in
    "compose ps"*) printf '%s\n' "${DOCKER_PS:-}" ;;
esac
FAKE
    chmod +x "$1/docker"
    PATH="$1:$PATH"
    export PATH
}

project_copy() {
    mkdir -p "$1/scripts"
    cp "$ROOT/openaudio.sh" "$ROOT/setup-openaudio.sh" "$ROOT/.env.example" "$ROOT/docker-compose.yml" "$1/"
    cp "$ROOT/scripts/common.sh" "$1/scripts/"
}

finish() {
    if ((FAILURES > 0)); then
        echo "$FAILURES check(s) failed"
        exit 1
    fi
}
