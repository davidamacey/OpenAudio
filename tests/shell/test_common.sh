#!/bin/bash
# The prompt and the .env writer of scripts/common.sh.
set -euo pipefail
# shellcheck source=tests/shell/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
# shellcheck source=scripts/common.sh
source "$ROOT/scripts/common.sh"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# A terminal on stdin: `script` runs the command on a pseudo-terminal and feeds it our input.
cat > "$tmp/ask.sh" << EOS
source "$ROOT/scripts/common.sh"
answer="\$(prompt_user "Name? " fallback 2> "$tmp/err")"
printf '%s' "\$answer" > "$tmp/out"
EOS
cat > "$tmp/ask_without_tty.sh" << 'EOS'
source "$1"
prompt_user "Name? " fallback
EOS
ask() {
    printf '%s\n' "$1" | timeout 30 script -qec "bash $tmp/ask.sh" /dev/null > /dev/null
}

ask "typed"
check "the answer is only what was typed" "typed" "$(cat "$tmp/out")"
check "the prompt goes to stderr" "Name? " "$(cat "$tmp/err")"

ask ""
check "an empty answer gives the default" "fallback" "$(cat "$tmp/out")"

answer="$(echo "from a pipe" | ASSUME_YES=true prompt_user "Name? " fallback 2> "$tmp/err")"
check "no prompt when told not to ask: default" "fallback" "$answer"
check "no prompt when told not to ask: silent" "" "$(cat "$tmp/err")"

# No terminal at all (CI, cron): nothing is read and nothing is asked.
answer="$(echo "piped" | setsid -w bash "$tmp/ask_without_tty.sh" "$ROOT/scripts/common.sh" 2> "$tmp/err")"
check "without a terminal: default" "fallback" "$answer"
check "without a terminal: no prompt" "" "$(cat "$tmp/err")"

env_file="$tmp/.env"
printf '# comment\nA=1\nTOKEN=old\nZ=26\n' > "$env_file"
dollar='$'
odd="p&ss|w\\nrd=${dollar}x end"
set_env_value TOKEN "$odd" "$env_file"
check "special characters are written literally" "TOKEN=$odd" "$(grep '^TOKEN=' "$env_file")"
check "other lines are kept in place" "# comment|A=1|Z=26" "$(grep -v '^TOKEN=' "$env_file" | paste -sd'|')"
check "a value is read back" "$odd" "$(get_env_value TOKEN "$env_file")"
set_env_value NEW value "$env_file"
check "a missing key is appended" "NEW=value" "$(tail -n 1 "$env_file")"
check "the file is private" "600" "$(stat -c %a "$env_file")"
printf 'Q="quoted value"\n' >> "$env_file"
check "surrounding quotes are removed" "quoted value" "$(get_env_value Q "$env_file")"
status=0
(set_env_value A $'two\nlines' "$env_file") 2> /dev/null || status=$?
check "a value with a newline is refused" 1 "$status"

password="$(generate_password)"
check "a password is 48 hex characters" yes "$([[ "$password" =~ ^[0-9a-f]{48}$ ]] && echo yes)"
finish
