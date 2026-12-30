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
  python3 tools/factory_core.py --list [--json]
  python3 tools/factory_core.py --eval-all [--json]
  python3 tools/factory_core.py --qa-gate --target-dir <dir> --referee anthropic=ACCEPT --referee openai=ACCEPT [--json]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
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

# Canonical lab family mapping so same-lab aliases (e.g. "claude" + "claude-2") cannot pass as 2 labs.
LAB_FAMILY_PATTERNS: Tuple[Tuple[str, str], ...] = (
    ("anthropic", r"\b(anthropic|claude|opus|sonnet|haiku)\b"),
    ("openai", r"\b(openai|codex|gpt|astra|o1|o3|o4)\b"),
    ("google", r"\b(google|gemini|deepmind|carbon|neon|hydrogen|argon)\b"),
    ("xai", r"\b(xai|x\.ai|grok)\b"),
    ("meta", r"\b(meta|llama|muse)\b"),
    ("deepseek", r"\b(deepseek)\b"),
    ("alibaba", r"\b(alibaba|qwen)\b"),
    ("mistral", r"\b(mistral)\b"),
    ("moonshot", r"\b(moonshot|kimi)\b"),
    ("minimax", r"\b(minimax)\b"),
    ("zhipu", r"\b(zhipu|glm)\b"),
)


def parse_strict_bool(val: Any) -> Optional[bool]:
    """Return val if it is an actual Python bool, else None (rejects 'false', 0, 1, None)."""
    return val if isinstance(val, bool) else None


def parse_strict_int(val: Any) -> Optional[int]:
    """Return int if val is an exact non-bool integer, else None (rejects bool, float, None, str)."""
    if isinstance(val, bool) or not isinstance(val, int):
        return None
    return val


def parse_strict_float(val: Any) -> Optional[float]:
    """Return finite float if val is a non-bool int/float, else None (rejects bool, NaN, Inf, None, str)."""
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    f = float(val)
    return f if math.isfinite(f) else None


def normalize_lab_id(name: Any) -> str:
    """Map a referee label to its canonical lab family (empty string if blank/invalid)."""
    if not isinstance(name, str):
        return ""
    cleaned = re.sub(r"[^a-z0-9.]+", " ", name.strip().lower()).strip()
    if not cleaned:
        return ""
    for family, pat in LAB_FAMILY_PATTERNS:
        if re.search(pat, cleaned):
            return family
    # Strip trailing numeric copy suffixes like "lab-2", "lab_1", "lab 2" so duplicates collapse
    base = re.sub(r"(?:\s+\d+)+$", "", cleaned).strip()
    return base


def check_referee_consensus(verdicts: Any) -> Tuple[bool, str, List[str]]:
    """Verify >= 2 distinct independent labs with unanimous ACCEPT."""
    if not isinstance(verdicts, dict) or not verdicts:
        return False, "missing_or_invalid_referee_verdicts", []
    distinct_labs: Dict[str, List[str]] = {}
    non_accept: Dict[str, str] = {}
    invalid_keys: List[str] = []
    for raw_k, raw_v in verdicts.items():
        lab = normalize_lab_id(raw_k)
        if not lab:
            invalid_keys.append(repr(raw_k))
            continue
        verdict = str(raw_v).strip().upper() if isinstance(raw_v, str) else ""
        distinct_labs.setdefault(lab, []).append(str(raw_k))
        if verdict != "ACCEPT":
            non_accept[str(raw_k)] = str(raw_v)
    if invalid_keys:
        return False, f"invalid_referee_lab_names:{invalid_keys}", sorted(distinct_labs)
    if non_accept:
        return False, f"referee_not_unanimous_accept:{non_accept}", sorted(distinct_labs)
    if len(distinct_labs) < 2:
        return False, f"requires_at_least_2_distinct_labs:got={sorted(distinct_labs)}", sorted(distinct_labs)
    return True, f"{len(distinct_labs)} distinct labs ACCEPT ({', '.join(sorted(distinct_labs))})", sorted(distinct_labs)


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
        """Atomically persist receipt JSON via temp file + os.replace()."""
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        return path


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_threshold(val: Any, name: str) -> float:
    f = parse_strict_float(val)
    if f is None or not (0.01 <= f <= 1.0):
        raise ValueError(f"{name} must be a finite float in [0.01, 1.0]; got {val!r}")
    return f


def _validate_id_list(ids: Iterable[Any], label: str) -> Set[str]:
    seen: Set[str] = set()
    dupes: List[str] = []
    for raw in ids:
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError(f"{label} contains non-string or empty ID: {raw!r}")
        cid = raw.strip()
        if cid in seen:
            dupes.append(cid)
        seen.add(cid)
    if dupes:
        raise ValueError(f"{label} contains duplicate IDs: {sorted(set(dupes))}")
    if not seen:
        raise ValueError(f"{label} must be non-empty")
    return seen


def eval_precision_recall(
    gold_positives: Iterable[str],
    gold_negatives: Iterable[str],
    predicted_ids: Iterable[str],
    *,
    target_precision: float = 0.90,
    target_recall: float = 0.85,
) -> PrecisionRecallResult:
    """Evaluate binary detection/classification against a disjoint gold set."""
    tp_thresh = _validate_threshold(target_precision, "target_precision")
    tr_thresh = _validate_threshold(target_recall, "target_recall")

    pos_set = _validate_id_list(gold_positives, "gold_positives")
    neg_set = _validate_id_list(gold_negatives, "gold_negatives")
    overlap = pos_set & neg_set
    if overlap:
        raise ValueError(f"gold_positives and gold_negatives overlap on: {sorted(overlap)}")

    pred_set: Set[str] = set()
    for raw in predicted_ids:
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError(f"predicted_ids contains non-string or empty ID: {raw!r}")
        pred_set.add(raw.strip())

    known_universe = pos_set | neg_set
    unknown_preds = sorted(pred_set - known_universe)
    if unknown_preds:
        raise ValueError(f"predicted_ids contain unknown IDs outside gold set: {unknown_preds}")

    tp_ids = sorted(pos_set & pred_set)
    fn_ids = sorted(pos_set - pred_set)
    fp_ids = sorted(neg_set & pred_set)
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

    meets = (precision >= tp_thresh) and (recall >= tr_thresh)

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
        target_precision=tp_thresh,
        target_recall=tr_thresh,
        meets_targets=meets,
    )


def load_gold_set(path: Path | str, *, expected_factory_id: Optional[str] = None) -> Dict[str, Any]:
    """Load and strictly validate a factory `gold_set.json` file."""
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{p}: root must be a JSON object")
    for req in ("factory_id", "positives", "negatives"):
        if req not in data:
            raise ValueError(f"{p}: missing required key '{req}'")
    if not isinstance(data["factory_id"], str) or not data["factory_id"].strip():
        raise ValueError(f"{p}: 'factory_id' must be a non-empty string")
    if expected_factory_id is not None and data["factory_id"] != expected_factory_id:
        raise ValueError(f"{p}: factory_id={data['factory_id']!r} != expected {expected_factory_id!r}")
    if not isinstance(data["positives"], list) or not isinstance(data["negatives"], list):
        raise ValueError(f"{p}: 'positives' and 'negatives' must be JSON lists")
    if not data["positives"] or not data["negatives"]:
        raise ValueError(f"{p}: 'positives' and 'negatives' must both be non-empty")

    seen: Set[str] = set()
    for bucket in ("positives", "negatives"):
        for idx, item in enumerate(data[bucket]):
            if not isinstance(item, dict):
                raise ValueError(f"{p}: {bucket}[{idx}] must be a JSON object")
            cid = item.get("id")
            if not isinstance(cid, str) or not cid.strip():
                raise ValueError(f"{p}: {bucket}[{idx}] missing non-empty string 'id'")
            if cid.strip() in seen:
                raise ValueError(f"{p}: duplicate id '{cid.strip()}' across gold_set")
            seen.add(cid.strip())

    if "target_precision" in data:
        _validate_threshold(data["target_precision"], "target_precision")
    if "target_recall" in data:
        _validate_threshold(data["target_recall"], "target_recall")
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


def _run_cmd(cmd: Sequence[str], timeout: int = 60) -> Tuple[int, str, str]:
    """Run a command and return (returncode, stdout, stderr) separately."""
    try:
        proc = subprocess.run(
            list(cmd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()
    except FileNotFoundError:
        return 127, "", f"Command not found: {cmd[0]}"
    except PermissionError as exc:
        return 126, "", f"Permission denied: {exc}"
    except subprocess.TimeoutExpired:
        return 124, "", f"Command timed out after {timeout}s: {' '.join(cmd)}"
    except OSError as exc:
        return 125, "", f"OS error running command: {exc}"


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
    """Run the Universal QA Gate hooks across any factory output bundle (fail-closed).

    Hooks:
      1. Cross-lab blind referee check (REQUIRED: >= 2 distinct labs with ACCEPT)
      2. `egress-gate scan <target_dir>` (REQUIRED when run_egress=True)
      3. `tools/editorial_review_gate.py` (REQUIRED when run_editorial=True)
      4. `tools/backlog_ranker.py --register` (ONLY runs if all prior checks PASSED)
    """
    checks: List[QAGateCheck] = []

    # 1. Cross-lab blind referee verification (fail-closed if omitted)
    if referee_verdicts is None:
        checks.append(QAGateCheck("cross_lab_referee", False, 1, "missing referee_verdicts (fail-closed)"))
    else:
        ok, detail, _labs = check_referee_consensus(referee_verdicts)
        checks.append(QAGateCheck("cross_lab_referee", ok, 0 if ok else 1, detail))

    # 2. Egress gate scan (fail-closed if run_egress=True and target_dir is omitted)
    if run_egress:
        if target_dir is None:
            checks.append(QAGateCheck("egress_gate", False, 2, "missing target_dir for egress_gate"))
        else:
            egress_bin = shutil.which("egress-gate") or str(Path.home() / ".local/bin/egress-gate")
            if Path(egress_bin).exists():
                cmd = [egress_bin, "scan", str(target_dir)]
                rc, out, err = _run_cmd(cmd, timeout=60)
                combined = "\n".join(x for x in (out, err) if x)
                checks.append(
                    QAGateCheck(
                        "egress_gate",
                        rc == 0,
                        rc,
                        combined[:400] if combined else ("PASS" if rc == 0 else f"exit {rc}"),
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

    # 3. Editorial review gate (fail-closed if run_editorial=True and post1_path is omitted)
    if run_editorial:
        gate_label = "editorial_review_gate_deterministic" if deterministic_only else "editorial_review_gate"
        if post1_path is None:
            checks.append(QAGateCheck(gate_label, False, 2, "missing post1_path for editorial_review_gate"))
        else:
            gate_script = TOOLS_DIR / "editorial_review_gate.py"
            cmd = [sys.executable, str(gate_script), "--post1", str(post1_path)]
            if vo_script_path is not None:
                cmd.extend(["--vo-script", str(vo_script_path)])
            if deterministic_only:
                cmd.append("--deterministic-only")
            timeout_s = 60 if deterministic_only else 240
            rc, out, err = _run_cmd(cmd, timeout=timeout_s)
            combined = "\n".join(x for x in (out, err) if x)
            checks.append(
                QAGateCheck(
                    gate_label,
                    rc == 0,
                    rc,
                    combined[:400] if combined else ("PASS" if rc == 0 else f"exit {rc}"),
                    command=" ".join(cmd),
                )
            )

    # 4. Backlog ranker registration handoff (NEVER mutates state if any prior QA check failed)
    if run_register:
        prior_ok = bool(checks) and all(c.passed for c in checks)
        if not prior_ok:
            checks.append(
                QAGateCheck(
                    "backlog_ranker_register",
                    False,
                    1,
                    "skipped: prior QA checks failed (refusing to register failed work)",
                )
            )
        elif study_json_path is None:
            checks.append(
                QAGateCheck(
                    "backlog_ranker_register",
                    False,
                    2,
                    "missing study_json_path for backlog_ranker_register",
                )
            )
        else:
            ranker_script = TOOLS_DIR / "backlog_ranker.py"
            cmd = [sys.executable, str(ranker_script), "--register", str(study_json_path)]
            if check_preempt:
                cmd.append("--check-preempt")
            rc, out, err = _run_cmd(cmd, timeout=60)
            combined = "\n".join(x for x in (out, err) if x)
            checks.append(
                QAGateCheck(
                    "backlog_ranker_register",
                    rc == 0,
                    rc,
                    combined[:400] if combined else ("PASS" if rc == 0 else f"exit {rc}"),
                    command=" ".join(cmd),
                )
            )

    overall_pass = bool(checks) and all(c.passed for c in checks)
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


def _validate_eval_payload(expected_id: str, payload: Any, rc: int) -> Dict[str, Any]:
    """Validate child eval_factory.py JSON payload schema and identity."""
    if not isinstance(payload, dict):
        return {
            "factory_id": expected_id,
            "status": "INVALID_SCHEMA",
            "exit_code": rc if rc != 0 else 1,
            "error": f"expected JSON object, got {type(payload).__name__}",
        }
    if payload.get("factory_id") != expected_id:
        return {
            "factory_id": expected_id,
            "status": "FACTORY_ID_MISMATCH",
            "exit_code": rc if rc != 0 else 1,
            "error": f"payload factory_id={payload.get('factory_id')!r} != {expected_id!r}",
        }
    cal = payload.get("calibration")
    if not isinstance(cal, dict):
        return {
            "factory_id": expected_id,
            "status": "INVALID_SCHEMA",
            "exit_code": rc if rc != 0 else 1,
            "error": "missing calibration object",
        }
    req_ints = ("tp", "fp", "fn", "tn")
    req_floats = ("precision", "recall", "f1")
    for k in req_ints:
        if parse_strict_int(cal.get(k)) is None or cal[k] < 0:
            return {
                "factory_id": expected_id,
                "status": "INVALID_SCHEMA",
                "exit_code": rc if rc != 0 else 1,
                "error": f"invalid calibration.{k}={cal.get(k)!r}",
            }
    for k in req_floats:
        f = parse_strict_float(cal.get(k))
        if f is None or not (0.0 <= f <= 1.0):
            return {
                "factory_id": expected_id,
                "status": "INVALID_SCHEMA",
                "exit_code": rc if rc != 0 else 1,
                "error": f"invalid calibration.{k}={cal.get(k)!r}",
            }
    if parse_strict_bool(cal.get("meets_targets")) is None:
        return {
            "factory_id": expected_id,
            "status": "INVALID_SCHEMA",
            "exit_code": rc if rc != 0 else 1,
            "error": f"invalid calibration.meets_targets={cal.get('meets_targets')!r}",
        }
    payload["exit_code"] = rc
    return payload


def run_all_factory_evals(skills_dir: Path = SKILLS_DIR) -> List[Dict[str, Any]]:
    """Execute `scripts/eval_factory.py --json` for every factory that provides one."""
    results: List[Dict[str, Any]] = []
    for f in discover_factories(skills_dir):
        if not f["has_eval_script"]:
            results.append(
                {
                    "factory_id": f["factory_id"],
                    "status": "NO_EVAL_SCRIPT",
                    "exit_code": 1,
                    "precision": None,
                    "recall": None,
                    "f1": None,
                }
            )
            continue
        eval_py = Path(f["path"]) / "scripts" / "eval_factory.py"
        rc, out, err = _run_cmd([sys.executable, str(eval_py), "--json"], timeout=60)
        try:
            parsed = json.loads(out)
        except json.JSONDecodeError:
            results.append(
                {
                    "factory_id": f["factory_id"],
                    "status": "PARSE_ERROR",
                    "exit_code": rc if rc != 0 else 1,
                    "raw_output": out[:400],
                    "stderr": err[:200],
                }
            )
            continue
        results.append(_validate_eval_payload(f["factory_id"], parsed, rc))
    return results


def _row_passed(row: Dict[str, Any]) -> bool:
    cal = row.get("calibration")
    return (
        row.get("exit_code") == 0
        and row.get("status") == "PASS"
        and isinstance(cal, dict)
        and cal.get("meets_targets") is True
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Universal Factory Chassis CLI")
    parser.add_argument("--list", action="store_true", help="List all discovered *-factory skills")
    parser.add_argument("--eval-all", action="store_true", help="Run eval_factory.py across all factories")
    parser.add_argument("--qa-gate", action="store_true", help="Run Universal QA Gate on a candidate bundle")
    parser.add_argument("--target-dir", help="Target directory for egress-gate scan")
    parser.add_argument("--referee", action="append", default=[], help="Lab referee verdict as lab=VERDICT (repeatable)")
    parser.add_argument("--post1", help="Post 1 text path for editorial_review_gate")
    parser.add_argument("--vo-script", help="Optional VO script path for editorial_review_gate")
    parser.add_argument("--full-editorial", action="store_true", help="Run full cross-lab editorial LLM review")
    parser.add_argument("--study-json", help="Study JSON path for backlog_ranker --register")
    parser.add_argument("--run-register", action="store_true", help="Register in backlog_ranker if all prior checks pass")
    parser.add_argument("--check-preempt", action="store_true", help="Pass --check-preempt to backlog_ranker")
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

    if args.qa_gate:
        verdicts: Optional[Dict[str, str]] = None
        if args.referee:
            verdicts = {}
            for entry in args.referee:
                if "=" not in entry:
                    print(f"ERROR: --referee must be lab=VERDICT, got {entry!r}", file=sys.stderr)
                    return 2
                k, v = entry.split("=", 1)
                verdicts[k.strip()] = v.strip()
        res = qa_gate(
            target_dir=args.target_dir,
            post1_path=args.post1,
            vo_script_path=args.vo_script,
            study_json_path=args.study_json,
            check_preempt=args.check_preempt,
            run_egress=True,
            run_editorial=bool(args.post1),
            run_register=bool(args.run_register),
            deterministic_only=not args.full_editorial,
            referee_verdicts=verdicts,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["overall_pass"] else 1

    if args.eval_all:
        rows = run_all_factory_evals()
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            print("| Factory | Status | TP | FP | FN | TN | Precision | Recall | F1 |")
            print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
            for r in rows:
                cal = r.get("calibration") if isinstance(r.get("calibration"), dict) else None
                if cal is None or cal.get("precision") is None:
                    print(f"| `{r.get('factory_id')}` | `{r.get('status')}` | - | - | - | - | - | - | - |")
                else:
                    status = "PASS" if _row_passed(r) else (r.get("status") or "HILL_CLIMB")
                    print(
                        f"| `{r.get('factory_id')}` | `{status}` | "
                        f"{cal['tp']} | {cal['fp']} | {cal['fn']} | {cal['tn']} | "
                        f"{cal['precision']:.3f} | {cal['recall']:.3f} | {cal['f1']:.3f} |"
                    )
        if not rows:
            return 1
        return 0 if all(_row_passed(r) for r in rows) else 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
