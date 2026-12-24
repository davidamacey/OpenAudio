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

# Not through a pipe: nobody reads it, and pipefail would report the writer's SIGPIPE.
answer="$(ASSUME_YES=true prompt_user "Name? " fallback 2> "$tmp/err" <<< "from stdin")"
check "no prompt when told not to ask: default" "fallback" "$answer"
check "no prompt when told not to ask: silent" "" "$(cat "$tmp/err")"

# No terminal at all (CI, cron): nothing is read and nothing is asked.
answer="$(setsid -w bash "$tmp/ask_without_tty.sh" "$ROOT/scripts/common.sh" 2> "$tmp/err" <<< "piped")"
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
printf '%s\n' 'GONE=1' ' GONE : two' 'export GONE=5' $' export\t GONE = "six"' '# GONE=3' 'GONE_NOT=4' >> "$env_file"
remove_env_value GONE "$env_file"
check "a removed setting is gone, however it was written" "" "$(get_env_value GONE "$env_file")"
check "with export too" "" "$(grep -E 'export.*GONE' "$env_file" || true)"
check "a comment and a longer name stay" "# GONE=3|GONE_NOT=4" "$(tail -n 2 "$env_file" | paste -sd'|')"
check "and the file is still private" "600" "$(stat -c %a "$env_file")"
printf 'Q="quoted value"\n' >> "$env_file"
check "surrounding quotes are removed" "quoted value" "$(get_env_value Q "$env_file")"
# Compose's .env rules: https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/
compose_env="$tmp/compose.env"
cat > "$compose_env" << 'ENV'
SINGLE='oa2'
SINGLE_HASH='a # b'
SINGLE_ESCAPED='Let\'s go!'
SINGLE_LITERAL='${OTHER} \t'
DOUBLE="a # b" # a comment after the quote
DOUBLE_ESCAPED="say \"hi\" \\ done"
DOUBLE_TAB="a\tb"
INLINE=value # a comment
NOT_COMMENT=value# not a comment
COLON: by colon
  INDENTED=yes
EMPTY_COMMENT= # only a comment
HASH_START=#kept
NAME=first
NAME=last
NAME_LONGER=other
ENV
printf 'SPACED = padded value   \n' >> "$compose_env"
env_value() { get_env_value "$1" "$compose_env"; }
check "single quotes are removed" "oa2" "$(env_value SINGLE)"
check "a # inside single quotes is kept" "a # b" "$(env_value SINGLE_HASH)"
check "an escaped single quote" "Let's go!" "$(env_value SINGLE_ESCAPED)"
check "single quotes are literal" '${OTHER} \t' "$(env_value SINGLE_LITERAL)"
check "a comment after double quotes is dropped" "a # b" "$(env_value DOUBLE)"
check "escapes in double quotes" 'say "hi" \ done' "$(env_value DOUBLE_ESCAPED)"
check "a tab in double quotes" $'a\tb' "$(env_value DOUBLE_TAB)"
check "an inline comment on an unquoted value is dropped" "value" "$(env_value INLINE)"
check "a # without a space before it is part of the value" "value# not a comment" "$(env_value NOT_COMMENT)"
check "spaces around the value are dropped" "padded value" "$(env_value SPACED)"
check "a colon separates too" "by colon" "$(env_value COLON)"
check "an indented line is read" "yes" "$(env_value INDENTED)"
check "a value that is only a comment is empty" "" "$(env_value EMPTY_COMMENT)"
check "a # at the start of a value is kept" "#kept" "$(env_value HASH_START)"
check "the last line wins" "last" "$(env_value NAME)"
check "a missing key is empty" "" "$(env_value MISSING)"

# A quoted instance name names the volumes that db reset and purge remove.
printf "COMPOSE_PROJECT_NAME='oa2'\n" > "$tmp/project.env"
check "a single-quoted project name" "oa2" \
    "$(cd "$tmp" && cp project.env .env && unset COMPOSE_PROJECT_NAME && project_name)"

status=0
(set_env_value A $'two\nlines' "$env_file") 2> /dev/null || status=$?
check "a value with a newline is refused" 1 "$status"

# A host folder as compose reads it.
host() { (cd "$tmp" && HOME=/home/someone && host_path "$1"); }
check "the home folder" "/home/someone/models" "$(host "$TILDE/models")"
check "alone too" "/home/someone" "$(host "$TILDE")"
check "a relative path starts at the project" "$tmp/models" "$(host ./models)"
check "also without ./, which compose would take for a volume's name" "$tmp/models" "$(host models)"
check "an absolute one stays" "/srv/models" "$(host /srv/models)"

password="$(generate_password)"
check "a password is 48 hex characters" yes "$([[ "$password" =~ ^[0-9a-f]{48}$ ]] && echo yes)"
finish
