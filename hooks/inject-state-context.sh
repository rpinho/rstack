#!/usr/bin/env bash
# SessionStart hook — auto-inject compact live state.md + index.md snapshot into every session.
# Ported from agent-kb/.claude/hooks/inject-title-index.sh (poteto's hierarchy: architecture > prose).
# Fails open (exit 0) so a broken hook never blocks a session.
set -uo pipefail
REPO_DIR="${CLAUDE_PROJECT_DIR:-$HOME/dev/ai-research-tools}"
RSTATE="$REPO_DIR/tools/rstate.py"
[ -f "$RSTATE" ] || exit 0
body=$(python3 "$RSTATE" context 2>/dev/null) || exit 0
[ -z "$body" ] && exit 0
python3 - "$body" <<'PY' 2>/dev/null || exit 0
import json, sys
print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": sys.argv[1]}}))
PY
