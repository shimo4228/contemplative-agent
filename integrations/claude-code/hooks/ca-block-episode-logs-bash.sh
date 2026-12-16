#!/usr/bin/env bash
# ca-block-episode-logs-bash.sh -- PreToolUse hook for the Bash tool.
# Heuristic, and stated as one: it blocks a command that both NAMES the blocked
# set (logs/episodes, agent-launchd.log) and uses a content-reading verb or
# redirection. Metadata (`ls`, `wc -l`, `stat`) passes. A shell can always
# assemble a path this pattern cannot see; the structural guarantee for
# unattended sessions is the Read deny list, not this hook.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_ca-episode-log-common.sh
# shellcheck disable=SC1091  # the common file is linted on its own
source "$HERE/_ca-episode-log-common.sh"

INPUT=$(cat)
COMMAND=$(echo "$INPUT" | jq -r '.tool_input.command // empty')
[[ -z "$COMMAND" ]] && exit 0

READERS='(^|[;&|(`[:space:]])(cat|head|tail|less|more|grep|egrep|fgrep|rg|ag|awk|sed|python3?|ruby|perl|node|jq|xxd|od|strings|base64|sort|uniq|cut|tr|nl|bat|tee|cp|mv|diff|source)[[:space:]]|<[[:space:]]*[^<[:space:]]'

# Every test reads "$COMMAND" through a here-string, not `printf | grep -q`:
# under pipefail an early grep -q exit SIGPIPEs printf on a long command and the
# failed pipeline reads as "no match" (SC2337; tests/test_episode_log_hooks.py).

# Names the blocked set directly.
if grep -qE 'logs/episodes|agent-launchd\.log' <<< "$COMMAND"; then
  if grep -qE "$READERS" <<< "$COMMAND"; then
    emit_block
  fi
  exit 0
fi

# Wildcard segment directly under logs/ (`logs/*/x.jsonl`, `logs/epi*/x`):
# any reader can expand it into logs/episodes, so a reader alone suffices.
if grep -qE '/logs/[^/[:space:]]*[*?[][^/[:space:]]*/' <<< "$COMMAND"; then
  if grep -qE "$READERS" <<< "$COMMAND"; then
    emit_block
    exit 0
  fi
fi

# Recursive reach: a reader aimed at the logs directory with a recursive or
# wildcard-over-directories form descends into logs/episodes.
if grep -qE '(\.config/moltbook|MOLTBOOK_HOME\}?)/logs(/?\*\*|/\*/|[[:space:]]|/?$|/?["'"'"'])' <<< "$COMMAND"; then
  if grep -qE "$READERS" <<< "$COMMAND" \
     && grep -qE '(grep|rg|ag|find|sed|awk)[^|;&]*(-[a-zA-Z]*[rR]|--recursive|\*\*|/\*/|-exec)' <<< "$COMMAND"; then
    emit_block
  fi
fi
exit 0
