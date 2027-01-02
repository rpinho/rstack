#!/usr/bin/env bash
# SessionStart hook — auto-inject compact live state.md + index.md snapshot into every session.
# Ported from agent-kb/.claude/hooks/inject-title-index.sh (poteto's hierarchy: architecture > prose).
# Fails open (exit 0) so a broken hook never blocks a session.
set -uo pipefail
REPO_DIR="${CLAUDE_PROJECT_DIR:-$HOME/dev/ai-research-tools}"
RSTATE="$REPO_DIR/tools/rstate.py"
[ -f "$RSTATE" ] || exit 0
body=$(python3 "$RSTATE" context 2>/dev/null) || exit 0
ALERT_FILE="$HOME/.local/state/rstack/daemon_alerts.json"
if [ -f "$ALERT_FILE" ]; then
  alert_line=$(python3 - "$ALERT_FILE" <<'PY' 2>/dev/null || true
import json, sys
d = json.load(open(sys.argv[1]))
print(f"\n[DAEMON_ALERT] {d.get('summary')} | failing={d.get('failing_daemons')}")
PY
  )
  body="${body}${alert_line}"
fi
[ -z "$body" ] && exit 0
python3 - "$body" <<'PY' 2>/dev/null || exit 0
import json, sys
print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": sys.argv[1]}}))
PY
