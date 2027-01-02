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
PENDING_FILE="$HOME/.local/state/rstack/pending_approvals.json"
if [ -f "$PENDING_FILE" ]; then
  pending_line=$(python3 - "$PENDING_FILE" <<'PY' 2>/dev/null || true
import json, sys
items = json.load(open(sys.argv[1]))
if isinstance(items, dict):
    items = items.get("items") or items.get("pending") or []
active = [
    x for x in (items if isinstance(items, list) else [])
    if isinstance(x, dict) and str(x.get("status", "PENDING_APPROVAL")).upper() in ("PENDING_APPROVAL", "PENDING", "")
]
if active:
    top = "; ".join(f"{x.get('id', '?')}: {str(x.get('title', ''))[:64]}" for x in active[:3])
    print(f"\n[PENDING_APPROVALS] {len(active)} item(s) awaiting approval: {top}")
PY
  )
  body="${body}${pending_line}"
fi
GMAIL_LEDGER="$HOME/.local/state/rstack/science_gmail_ledger.jsonl"
if [ -f "$GMAIL_LEDGER" ]; then
  gmail_line=$(python3 - "$GMAIL_LEDGER" <<'PY' 2>/dev/null || true
import datetime as dt, json, sys
cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=48)
confirmed = 0
needs_owner = 0
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line = line.strip()
    if not line:
        continue
    try:
        rec = json.loads(line)
        ts = dt.datetime.fromisoformat(str(rec.get("timestamp", "")).replace("Z", "+00:00"))
    except Exception:
        continue
    if ts < cutoff:
        continue
    if str(rec.get("label", "")).upper() == "CONFIRMED":
        confirmed += 1
    if isinstance(rec.get("decision"), dict) and rec["decision"].get("needs_owner_attention"):
        needs_owner += 1
if confirmed or needs_owner:
    print(f"\n[SCIENCE_GMAIL] 48h author replies needing ledger/owner attention: CONFIRMED={confirmed}, needs_owner={needs_owner}")
PY
  )
  body="${body}${gmail_line}"
fi
[ -z "$body" ] && exit 0
python3 - "$body" <<'PY' 2>/dev/null || exit 0
import json, sys
print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": sys.argv[1]}}))
PY
