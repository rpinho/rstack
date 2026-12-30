#!/usr/bin/env python3
"""scaffold_factory.py — Scaffold a new modular `skills/<name>-factory/` skill.

Creates:
  - skills/<name>-factory/SKILL.md
  - skills/<name>-factory/gold_set.json
  - skills/<name>-factory/scripts/eval_factory.py

Usage:
  python3 skills/create-factory/scripts/scaffold_factory.py --name my-domain --domain "My Domain" [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(os.environ.get("RSTACK_ROOT", Path(__file__).resolve().parents[3]))
SKILLS_DIR = REPO_ROOT / "skills"


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9-]+", "-", name.strip().lower()).strip("-")
    if not slug.endswith("-factory"):
        slug = f"{slug}-factory"
    return slug


def build_skill_md(factory_id: str, domain: str) -> str:
    return f"""---
name: {factory_id}
description: Modular {domain} factory on the Universal Factory Chassis (`tools/factory_core.py`). Make sure to use this skill whenever the user wants to run deterministic {domain} intake, verification, ground-truth Precision/Recall calibration, Universal QA gating, or Release Queue handoff. Don't use for unrelated domains (specify concrete neighbor exclusions here).
---

# `{factory_id}`: {domain} Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`).

## 1. Intake
- Document primary data sources, archives, or upstream queues here.

## 2. Domain Line (Code > Prose)
- Document the exact deterministic scripts and verification checks run on each candidate.

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
```bash
python3 skills/{factory_id}/scripts/eval_factory.py
```
- Seed `gold_set.json` with confirmed historical hits/defects (`positives`) and verified clean controls (`negatives`).
- Hill-climb general rules until Precision and Recall exceed target thresholds.

## 4. Universal QA Gate
- Cross-lab blind referee (`>= 2` independent labs `ACCEPT`)
- `egress-gate scan <bundle_dir>` -> `PASS`
- `tools/editorial_review_gate.py` (when publishing public posts/videos)

## 5. Compliance & Right-of-Reply
- Enforce neutral scientific naming, provenance manifests, and any domain-specific embargoes or right-of-reply clocks.

## 6. Shipping Dock / Release Queue
- Register verified outputs via `python3 tools/backlog_ranker.py --register <study.json> --check-preempt`.
"""


def build_gold_set(factory_id: str, domain: str) -> dict:
    return {
        "factory_id": factory_id,
        "version": "1.0.0",
        "domain": domain,
        "positive_class_definition": "Describe what counts as a true positive (verified discovery or confirmed defect).",
        "target_precision": 0.90,
        "target_recall": 0.85,
        "positives": [
            {
                "id": "example-positive-1",
                "title": "Replace with confirmed historical hit or defect",
                "primary_source_verified": True,
                "signal_score": 0.95,
            }
        ],
        "negatives": [
            {
                "id": "example-negative-1",
                "title": "Replace with verified clean control or rejected candidate",
                "primary_source_verified": False,
                "signal_score": 0.15,
            }
        ],
    }


def build_eval_py(factory_id: str) -> str:
    return f'''#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `{factory_id}`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import factory_core as fc  # noqa: E402

FACTORY_ID = "{factory_id}"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"


def predict_positive(item: Dict) -> Tuple[bool, List[str]]:
    """Replace with real domain-specific deterministic scoring/gating rules."""
    reasons: List[str] = []
    if item.get("primary_source_verified") and float(item.get("signal_score", 0.0)) >= 0.70:
        reasons.append("primary_source_verified_and_high_signal")
        return True, reasons
    return False, reasons


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Evaluate {{FACTORY_ID}} against gold_set.json")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    gold = fc.load_gold_set(GOLD_SET_PATH)
    pos_items = gold["positives"]
    neg_items = gold["negatives"]

    predicted: List[str] = []
    diagnostics: Dict[str, List[str]] = {{}}
    for item in pos_items + neg_items:
        flag, reasons = predict_positive(item)
        diagnostics[item["id"]] = reasons
        if flag:
            predicted.append(item["id"])

    res = fc.eval_precision_recall(
        [x["id"] for x in pos_items],
        [x["id"] for x in neg_items],
        predicted,
        target_precision=float(gold.get("target_precision", 0.90)),
        target_recall=float(gold.get("target_recall", 0.85)),
    )

    payload = {{
        "factory_id": FACTORY_ID,
        "status": "PASS" if res.meets_targets else "NEEDS_HILL_CLIMB",
        "calibration": res.to_dict(),
        "diagnostics": diagnostics,
    }}

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(fc.format_pr_summary(FACTORY_ID, res))
    return 0 if res.meets_targets else 1


if __name__ == "__main__":
    raise SystemExit(main())
'''


def main() -> int:
    parser = argparse.ArgumentParser(description="Scaffold a new modular *-factory skill")
    parser.add_argument("--name", required=True, help="Factory base name (e.g., ideas, astronomy-earth)")
    parser.add_argument("--domain", required=True, help="Human-readable domain label")
    parser.add_argument("--dry-run", action="store_true", help="Preview files without writing")
    parser.add_argument("--force", action="store_true", help="Overwrite existing files")
    args = parser.parse_args()

    factory_id = _slugify(args.name)
    out_dir = SKILLS_DIR / factory_id
    files = {
        out_dir / "SKILL.md": build_skill_md(factory_id, args.domain),
        out_dir / "gold_set.json": json.dumps(build_gold_set(factory_id, args.domain), indent=2) + "\n",
        out_dir / "scripts" / "eval_factory.py": build_eval_py(factory_id),
    }

    if args.dry_run:
        print(f"[DRY-RUN] Would scaffold {factory_id} at {out_dir}:")
        for p in files:
            print(f"  - {p.relative_to(REPO_ROOT)}")
        return 0

    for path, content in files.items():
        if path.exists() and not args.force:
            print(f"ERROR: {path} already exists (use --force to overwrite)", file=sys.stderr)
            return 1
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        if path.suffix == ".py":
            path.chmod(0o755)
        print(f"Wrote {path.relative_to(REPO_ROOT)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
