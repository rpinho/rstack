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
import tempfile
from pathlib import Path

REPO_ROOT = Path(os.environ.get("RSTACK_ROOT", Path(__file__).resolve().parents[3]))
SKILLS_DIR = REPO_ROOT / "skills"

RESERVED_FACTORIES = {"create-factory", "research-factory"}
VALID_FACTORY_ID_RE = re.compile(r"^[a-z][a-z0-9-]*-factory$")


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9-]+", "-", name.strip().lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    if not slug:
        raise ValueError(f"Invalid factory name {name!r}: must contain alphanumeric characters")
    if not slug.endswith("-factory"):
        slug = f"{slug}-factory"
    if slug in RESERVED_FACTORIES:
        raise ValueError(f"Reserved factory name {slug!r} cannot be scaffolded or overwritten")
    if not VALID_FACTORY_ID_RE.match(slug):
        raise ValueError(f"Invalid factory_id {slug!r}: must start with [a-z] and end with '-factory'")
    return slug


def _validate_domain(domain: str) -> str:
    if any(ord(ch) < 32 or ch in ("\n", "\r") for ch in domain):
        raise ValueError("Domain label must be a single-line string without control characters")
    cleaned = domain.strip()
    if not cleaned:
        raise ValueError("Domain label must be non-empty")
    return cleaned


def build_skill_md(factory_id: str, domain: str) -> str:
    clean_domain = _validate_domain(domain)
    desc = (
        f"Modular {clean_domain} factory on the Universal Factory Chassis (tools/factory_core.py). "
        f"Make sure to use this skill whenever the user wants to run deterministic {clean_domain} intake, "
        f"verification, ground-truth Precision/Recall calibration, Universal QA gating, or Release Queue handoff. "
        f"Don't use for unrelated domains (specify concrete neighbor exclusions here)."
    )
    # JSON string quoting is valid YAML 1.2 and safely escapes colons, quotes, and special chars.
    yaml_desc = json.dumps(desc, ensure_ascii=False)
    return f"""---
name: {factory_id}
description: {yaml_desc}
---

# `{factory_id}`: {clean_domain} Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`).

## 1. Intake
- Document primary data sources, archives, or upstream queues here.

## 2. Domain Line (Code > Prose)
- Document the exact deterministic scripts and verification checks run on each candidate.

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
```bash
python3 skills/{factory_id}/scripts/eval_factory.py
python3 skills/{factory_id}/scripts/eval_factory.py --item candidate.json
```
- Seed `gold_set.json` with confirmed historical hits/defects (`positives`) and verified clean controls (`negatives`).
- Replace the stub `predict_positive()` in `scripts/eval_factory.py` with real deterministic rules (untouched scaffolds fail closed).
- Hill-climb general rules until Precision and Recall exceed target thresholds.

## 4. Universal QA Gate
- Cross-lab blind referee (`>= 2` distinct independent labs `ACCEPT`)
- `egress-gate scan <bundle_dir>` -> `PASS`
- `tools/editorial_review_gate.py` (when publishing public posts/videos)

## 5. Compliance & Right-of-Reply
- Enforce neutral scientific naming, provenance manifests, and any domain-specific embargoes or right-of-reply clocks.

## 6. Shipping Dock / Release Queue
- Register verified outputs via `python3 tools/backlog_ranker.py --register <study.json> --check-preempt`.
"""


def build_gold_set(factory_id: str, domain: str) -> dict:
    clean_domain = _validate_domain(domain)
    return {
        "factory_id": factory_id,
        "version": "1.0.0",
        "domain": clean_domain,
        "scaffold_placeholder": True,
        "positive_class_definition": "Replace with exact definition of a true positive (verified discovery or confirmed defect).",
        "target_precision": 0.90,
        "target_recall": 0.85,
        "positives": [
            {
                "id": "REPLACE-positive-1",
                "title": "Replace with confirmed historical hit or defect",
            }
        ],
        "negatives": [
            {
                "id": "REPLACE-negative-1",
                "title": "Replace with verified clean control or rejected candidate",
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
    """Replace with real domain-specific deterministic scoring/gating rules.

    Untouched scaffolds fail closed so an uncalibrated factory can never report PASS.
    """
    raise NotImplementedError(
        f"{{FACTORY_ID}}: implement real deterministic domain rules in predict_positive() "
        "and replace placeholder fixtures in gold_set.json before calibrating."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Evaluate {{FACTORY_ID}} against gold_set.json or a single --item")
    parser.add_argument("--item", type=Path, help="Evaluate a single candidate JSON file (exit 0=accept, 1=reject)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    if args.item is not None:
        item = json.loads(args.item.read_text(encoding="utf-8"))
        flag, reasons = predict_positive(item)
        out = {{"factory_id": FACTORY_ID, "accepted": flag, "reasons": reasons}}
        print(json.dumps(out, indent=2) if args.json else f"[{{FACTORY_ID}}] {{'ACCEPT' if flag else 'REJECT'}}: {{reasons}}")
        return 0 if flag else 1

    gold = fc.load_gold_set(GOLD_SET_PATH, expected_factory_id=FACTORY_ID)
    if gold.get("scaffold_placeholder"):
        msg = f"{{FACTORY_ID}}: gold_set.json still contains scaffold placeholders; seed real fixtures first."
        if args.json:
            print(json.dumps({{"factory_id": FACTORY_ID, "status": "SCAFFOLD_UNIMPLEMENTED", "error": msg}}, indent=2))
        else:
            print(f"ERROR: {{msg}}", file=sys.stderr)
        return 1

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
        target_precision=gold.get("target_precision", 0.90),
        target_recall=gold.get("target_recall", 0.85),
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


def _atomic_write(path: Path, content: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        if executable:
            os.chmod(tmp_name, 0o755)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description="Scaffold a new modular *-factory skill")
    parser.add_argument("--name", required=True, help="Factory base name (e.g., ideas, astronomy-earth)")
    parser.add_argument("--domain", required=True, help="Human-readable domain label")
    parser.add_argument("--dry-run", action="store_true", help="Preview files without writing")
    parser.add_argument("--force", action="store_true", help="Overwrite existing files")
    args = parser.parse_args()

    try:
        factory_id = _slugify(args.name)
        clean_domain = _validate_domain(args.domain)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    skills_root = SKILLS_DIR.resolve()
    out_dir = (skills_root / factory_id).resolve()
    if out_dir.parent != skills_root:
        print(f"ERROR: resolved output dir {out_dir} escapes {skills_root}", file=sys.stderr)
        return 2

    files = {
        out_dir / "SKILL.md": build_skill_md(factory_id, clean_domain),
        out_dir / "gold_set.json": json.dumps(build_gold_set(factory_id, clean_domain), indent=2) + "\n",
        out_dir / "scripts" / "eval_factory.py": build_eval_py(factory_id),
    }

    # Preflight ALL collisions before any write (shared between --dry-run and real run)
    conflicts = [p for p in files if p.exists()]
    if conflicts and not args.force:
        for p in conflicts:
            print(f"ERROR: {p} already exists (use --force to overwrite)", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"[DRY-RUN] Would scaffold {factory_id} at {out_dir}:")
        for p in files:
            print(f"  - {p.relative_to(REPO_ROOT.resolve())}")
        return 0

    for path, content in files.items():
        _atomic_write(path, content, executable=(path.suffix == ".py"))
        print(f"Wrote {path.relative_to(REPO_ROOT.resolve())}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
