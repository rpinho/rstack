#!/usr/bin/env python3
"""Standard factory_core.py --eval-all entrypoint wrapping eval_recall_precision.py --self-test."""
import json, subprocess, sys
from pathlib import Path

script = Path(__file__).with_name("eval_recall_precision.py")
proc = subprocess.run([sys.executable, str(script), "--self-test", "--json"], capture_output=True, text=True)
if proc.returncode != 0:
    print(proc.stdout)
    print(proc.stderr, file=sys.stderr)
    sys.exit(proc.returncode)
d = json.loads(proc.stdout.strip())
out = {
    "factory": "literature-audit-factory",
    "status": "PASS" if (d.get("recall", 0) >= 1.0 and d.get("precision", 0) >= 0.95) else "HILL_CLIMB",
    "tp": d.get("tp", 0),
    "fp": d.get("fp", 0),
    "fn": d.get("fn", 0),
    "tn": d.get("tn", 0),
    "precision": d.get("precision", 0.0),
    "recall": d.get("recall", 0.0),
    "f1": d.get("f1", 0.0),
}
print(json.dumps(out))
