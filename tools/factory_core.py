#!/usr/bin/env python3
"""factory_core.py — Shared Universal Factory Chassis for rstack.

Provides the standard 6-stage industrial-engineering chassis shared across all
modular `skills/*-factory/` workflows:
  1. Intake
  2. Domain Line
  3. Ground-Truth Precision/Recall Calibration
  4. Universal QA Gate (cross-lab referee + egress-gate + editorial gate + backlog ranker)
  5. Compliance / Right-of-Reply
  6. Shipping Dock / Release Queue

Zero external dependencies (Python 3 stdlib only).

CLI usage:
  python3 tools/factory_core.py --list
  python3 tools/factory_core.py --eval-all [--json]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

STAGES: Tuple[str, ...] = (
    "intake",
    "domain_line",
    "calibration",
    "qa_gate",
    "compliance",
    "shipping_dock",
)

REPO_ROOT = Path(os.environ.get("RSTACK_ROOT", Path(__file__).resolve().parent.parent))
TOOLS_DIR = REPO_ROOT / "tools"
SKILLS_DIR = REPO_ROOT / "skills"


@dataclass
class FactoryManifest:
    """Declarative metadata for a modular `skills/<id>-factory/` workflow."""

    factory_id: str
    name: str
    domain: str
    version: str = "1.0.0"
    description: str = ""
    intake_sources: List[str] = field(default_factory=list)
    domain_tools: List[str] = field(default_factory=list)
    gold_set_path: str = "gold_set.json"
    eval_script_path: str = "scripts/eval_factory.py"
    qa_gates: List[str] = field(
        default_factory=lambda: [
            "cross_lab_referee",
            "egress_gate",
            "editorial_review_gate",
            "backlog_ranker_register",
        ]
    )
    compliance_rules: List[str] = field(default_factory=list)
    shipping_targets: List[str] = field(default_factory=list)
    target_precision: float = 0.90
    target_recall: float = 0.85
    hill_climb_metric: str = "f1"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PrecisionRecallResult:
    """Standard calibration output for ground-truth hill-climbing."""

    tp: int
    fp: int
    fn: int
    tn: int
    precision: float
    recall: float
    f1: float
    specificity: float
    accuracy: float
    false_positives: List[str]
    false_negatives: List[str]
    support_pos: int
    support_neg: int
    target_precision: float = 0.90
    target_recall: float = 0.85
    meets_targets: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class QAGateCheck:
    """Result of a single universal QA gate check."""

    gate_name: str
    passed: bool
    exit_code: int
    detail: str
    command: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class FactoryRunReceipt:
    """Auditable receipt emitted at the end of a factory run or calibration pass."""

    factory_id: str
    run_id: str
    timestamp_utc: str
    stage: str
    status: str  # "PASS", "FAIL", "HOLD", "DRY_RUN"
    calibration: Optional[Dict[str, Any]] = None
    qa_checks: List[Dict[str, Any]] = field(default_factory=list)
    artifacts: List[str] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        return path


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def eval_precision_recall(
    gold_positives: Iterable[str],
    gold_negatives: Iterable[str],
    predicted_ids: Iterable[str],
    *,
    target_precision: float = 0.90,
    target_recall: float = 0.85,
) -> PrecisionRecallResult:
    """Evaluate binary detection/classification against a disjoint gold set.

    Parameters
    ----------
    gold_positives:
        IDs of confirmed true positives (e.g., verified discoveries, confirmed
        defects, or ship-ready ground-truth hits).
    gold_negatives:
        IDs of confirmed clean controls / non-hits / rejected items.
    predicted_ids:
        IDs flagged as positive by the factory's detector or scorer.
    target_precision, target_recall:
        Minimum thresholds required for `meets_targets=True`.

    Returns
    -------
    PrecisionRecallResult with exact TP/FP/FN/TN, Precision, Recall, F1,
    Specificity, Accuracy, and sorted lists of False Positives and False
    Negatives for hill-climbing.
    """
    pos_set: Set[str] = {str(x) for x in gold_positives}
    neg_set: Set[str] = {str(x) for x in gold_negatives}
    overlap = pos_set & neg_set
    if overlap:
        raise ValueError(f"gold_positives and gold_negatives overlap on: {sorted(overlap)}")

    pred_set: Set[str] = {str(x) for x in predicted_ids}
    known_universe = pos_set | neg_set
    unknown_preds = sorted(pred_set - known_universe)

    tp_ids = sorted(pos_set & pred_set)
    fn_ids = sorted(pos_set - pred_set)
    fp_ids = sorted((neg_set & pred_set) | set(unknown_preds))
    tn_ids = sorted(neg_set - pred_set)

    tp = len(tp_ids)
    fp = len(fp_ids)
    fn = len(fn_ids)
    tn = len(tn_ids)

    precision = (tp / (tp + fp)) if (tp + fp) > 0 else 0.0
    recall = (tp / (tp + fn)) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    specificity = (tn / (tn + fp)) if (tn + fp) > 0 else 0.0
    total = tp + fp + fn + tn
    accuracy = ((tp + tn) / total) if total > 0 else 0.0

    meets = (precision >= target_precision) and (recall >= target_recall)

    return PrecisionRecallResult(
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
        precision=round(precision, 4),
        recall=round(recall, 4),
        f1=round(f1, 4),
        specificity=round(specificity, 4),
        accuracy=round(accuracy, 4),
        false_positives=fp_ids,
        false_negatives=fn_ids,
        support_pos=len(pos_set),
        support_neg=len(neg_set),
        target_precision=target_precision,
        target_recall=target_recall,
        meets_targets=meets,
    )


def load_gold_set(path: Path | str) -> Dict[str, Any]:
    """Load and validate a factory `gold_set.json` file."""
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    for req in ("factory_id", "positives", "negatives"):
        if req not in data:
            raise ValueError(f"{p}: missing required key '{req}'")
    if not isinstance(data["positives"], list) or not isinstance(data["negatives"], list):
        raise ValueError(f"{p}: 'positives' and 'negatives' must be JSON lists")
    return data


def format_pr_summary(factory_id: str, res: PrecisionRecallResult) -> str:
    """Format a compact diagnostic summary for terminal or hill-climb logs."""
    badge = "PASS" if res.meets_targets else "NEEDS_HILL_CLIMB"
    lines = [
        f"[{factory_id}] {badge} | "
        f"P={res.precision:.3f} (target {res.target_precision:.2f}) | "
        f"R={res.recall:.3f} (target {res.target_recall:.2f}) | "
        f"F1={res.f1:.3f} | "
        f"TP={res.tp} FP={res.fp} FN={res.fn} TN={res.tn}",
    ]
    if res.false_negatives:
        lines.append(f"  False Negatives ({len(res.false_negatives)}): {', '.join(res.false_negatives)}")
    if res.false_positives:
        lines.append(f"  False Positives ({len(res.false_positives)}): {', '.join(res.false_positives)}")
    return "\n".join(lines)


def _run_cmd(cmd: Sequence[str], timeout: int = 60) -> Tuple[int, str]:
    try:
        proc = subprocess.run(
            list(cmd),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
        return proc.returncode, out.strip()
    except FileNotFoundError:
        return 127, f"Command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"Command timed out after {timeout}s: {' '.join(cmd)}"


def qa_gate(
    *,
    target_dir: Optional[Path | str] = None,
    post1_path: Optional[Path | str] = None,
    vo_script_path: Optional[Path | str] = None,
    study_json_path: Optional[Path | str] = None,
    check_preempt: bool = False,
    run_egress: bool = True,
    run_editorial: bool = False,
    run_register: bool = False,
    deterministic_only: bool = True,
    referee_verdicts: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Run the Universal QA Gate hooks across any factory output bundle.

    Hooks:
      1. Cross-lab blind referee check (requires >= 2 independent labs with ACCEPT)
      2. `egress-gate scan <target_dir>` (zero private paths/secrets)
      3. `tools/editorial_review_gate.py` (Lede/Nut-Graf/ELI/anti-slop)
      4. `tools/backlog_ranker.py --register` (auto-TAM + preemption handoff)
    """
    checks: List[QAGateCheck] = []

    # 1. Cross-lab blind referee verification
    if referee_verdicts is not None:
        labs = list(referee_verdicts.keys())
        non_accept = {k: v for k, v in referee_verdicts.items() if str(v).strip().upper() != "ACCEPT"}
        ok = len(labs) >= 2 and not non_accept
        detail = (
            f"{len(labs)} labs ACCEPT ({', '.join(labs)})"
            if ok
            else f"Requires >=2 independent labs with ACCEPT; got {referee_verdicts}"
        )
        checks.append(QAGateCheck("cross_lab_referee", ok, 0 if ok else 1, detail))

    # 2. Egress gate scan
    if run_egress and target_dir is not None:
        egress_bin = shutil.which("egress-gate") or str(Path.home() / ".local/bin/egress-gate")
        if Path(egress_bin).exists():
            cmd = [egress_bin, "scan", str(target_dir)]
            rc, out = _run_cmd(cmd, timeout=60)
            checks.append(
                QAGateCheck(
                    "egress_gate",
                    rc == 0,
                    rc,
                    out[:400] if out else ("PASS" if rc == 0 else f"exit {rc}"),
                    command=" ".join(cmd),
                )
            )
        else:
            checks.append(
                QAGateCheck(
                    "egress_gate",
                    False,
                    127,
                    "egress-gate binary not found on PATH or ~/.local/bin/egress-gate",
                )
            )

    # 3. Editorial review gate
    if run_editorial and post1_path is not None:
        gate_script = TOOLS_DIR / "editorial_review_gate.py"
        cmd = [sys.executable, str(gate_script), "--post1", str(post1_path)]
        if vo_script_path is not None:
            cmd.extend(["--vo-script", str(vo_script_path)])
        if deterministic_only:
            cmd.append("--deterministic-only")
        rc, out = _run_cmd(cmd, timeout=120)
        checks.append(
            QAGateCheck(
                "editorial_review_gate",
                rc == 0,
                rc,
                out[:400] if out else ("PASS" if rc == 0 else f"exit {rc}"),
                command=" ".join(cmd),
            )
        )

    # 4. Backlog ranker registration handoff
    if run_register and study_json_path is not None:
        ranker_script = TOOLS_DIR / "backlog_ranker.py"
        cmd = [sys.executable, str(ranker_script), "--register", str(study_json_path)]
        if check_preempt:
            cmd.append("--check-preempt")
        rc, out = _run_cmd(cmd, timeout=60)
        checks.append(
            QAGateCheck(
                "backlog_ranker_register",
                rc == 0,
                rc,
                out[:400] if out else ("PASS" if rc == 0 else f"exit {rc}"),
                command=" ".join(cmd),
            )
        )

    overall_pass = all(c.passed for c in checks) if checks else True
    return {
        "timestamp_utc": utc_now_iso(),
        "overall_pass": overall_pass,
        "checks": [c.to_dict() for c in checks],
    }


META_FACTORY_SKILLS: Set[str] = {"create-factory", "research-factory"}


def discover_factories(
    skills_dir: Path = SKILLS_DIR,
    *,
    include_meta: bool = False,
) -> List[Dict[str, Any]]:
    """Discover all `skills/*-factory/` domain directories in sorted order."""
    found: List[Dict[str, Any]] = []
    if not skills_dir.exists():
        return found
    for entry in sorted(skills_dir.iterdir()):
        if not entry.is_dir() or not entry.name.endswith("-factory"):
            continue
        if not include_meta and entry.name in META_FACTORY_SKILLS:
            continue
        skill_md = entry / "SKILL.md"
        gold_set = entry / "gold_set.json"
        eval_py = entry / "scripts" / "eval_factory.py"
        found.append(
            {
                "factory_id": entry.name,
                "path": str(entry),
                "has_skill_md": skill_md.exists(),
                "has_gold_set": gold_set.exists(),
                "has_eval_script": eval_py.exists(),
            }
        )
    return found


def run_all_factory_evals(skills_dir: Path = SKILLS_DIR) -> List[Dict[str, Any]]:
    """Execute `scripts/eval_factory.py --json` for every factory that provides one."""
    results: List[Dict[str, Any]] = []
    for f in discover_factories(skills_dir):
        if not f["has_eval_script"]:
            results.append(
                {
                    "factory_id": f["factory_id"],
                    "status": "NO_EVAL_SCRIPT",
                    "precision": None,
                    "recall": None,
                    "f1": None,
                }
            )
            continue
        eval_py = Path(f["path"]) / "scripts" / "eval_factory.py"
        rc, out = _run_cmd([sys.executable, str(eval_py), "--json"], timeout=60)
        try:
            payload = json.loads(out)
            payload["exit_code"] = rc
            results.append(payload)
        except json.JSONDecodeError:
            results.append(
                {
                    "factory_id": f["factory_id"],
                    "status": "PARSE_ERROR",
                    "exit_code": rc,
                    "raw_output": out[:400],
                }
            )
    return results


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Universal Factory Chassis CLI")
    parser.add_argument("--list", action="store_true", help="List all discovered *-factory skills")
    parser.add_argument("--eval-all", action="store_true", help="Run eval_factory.py across all factories")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    if args.list:
        factories = discover_factories()
        if args.json:
            print(json.dumps(factories, indent=2))
        else:
            print(f"{'Factory':30s} {'SKILL.md':9s} {'gold_set':9s} {'eval_py':8s}")
            print("-" * 60)
            for f in factories:
                print(
                    f"{f['factory_id']:30s} "
                    f"{'YES' if f['has_skill_md'] else 'no':9s} "
                    f"{'YES' if f['has_gold_set'] else 'no':9s} "
                    f"{'YES' if f['has_eval_script'] else 'no':8s}"
                )
        return 0

    if args.eval_all:
        rows = run_all_factory_evals()
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            print("| Factory | Status | TP | FP | FN | TN | Precision | Recall | F1 |")
            print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
            for r in rows:
                cal = r.get("calibration") or r
                if cal.get("precision") is None:
                    print(f"| `{r.get('factory_id')}` | `{r.get('status')}` | - | - | - | - | - | - | - |")
                else:
                    status = "PASS" if cal.get("meets_targets") else "HILL_CLIMB"
                    print(
                        f"| `{r.get('factory_id')}` | `{status}` | "
                        f"{cal['tp']} | {cal['fp']} | {cal['fn']} | {cal['tn']} | "
                        f"{cal['precision']:.3f} | {cal['recall']:.3f} | {cal['f1']:.3f} |"
                    )
        any_fail = any(
            (r.get("exit_code", 0) != 0) or (r.get("status") in {"PARSE_ERROR", "FAIL"})
            for r in rows
        )
        return 1 if any_fail else 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
