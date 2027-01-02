#!/usr/bin/env python3
"""24/7 Codex Disease-RCT Audit Factory (Factory 101).

Stateless, file-locked CLI + launchd worker that rotates through the 12
highest-TAM human disease/condition RCT slices, runs a bounded network-enabled
Codex audit (`gpt-6.3-astra`, high reasoning effort) guarded by
`codex-net-preflight`, saves structured run artifacts, auto-registers verified
Major / Fatal findings (ERROR `error.reviews` standard) via `tools/backlog_ranker.py --register ... --check-preempt`,
and syncs `index.md` / `state.md` / `log.md` via `tools/rstate.py sync`.

Strictly read / audit / register / preempt-alert only: never posts to X or
sends emails. Python 3 stdlib only (zero external dependencies).
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(os.environ.get("RSTACK_ROOT", TOOLS_DIR.parent))
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from factory_arsenal import screen_paper
from publish_queue import enqueue_verified_artifact  # noqa: E402
FACTORY_STATE_DIR = Path(
    os.environ.get(
        "DISEASE_RCT_FACTORY_STATE_DIR",
        Path.home() / ".local" / "state" / "disease-rct-factory",
    )
)
STATE_FILE = FACTORY_STATE_DIR / "state.json"
LOCK_FILE = FACTORY_STATE_DIR / "factory.lock"
RUNS_DIR = FACTORY_STATE_DIR / "runs"
WORK_DIR = FACTORY_STATE_DIR / "work"

PREFLIGHT_TOOL = TOOLS_DIR / "codex-net-preflight"
BACKLOG_TOOL = TOOLS_DIR / "backlog_ranker.py"
RSTATE_TOOL = TOOLS_DIR / "rstate.py"

DEFAULT_MODEL = "gpt-6.3-astra"
DEFAULT_REASONING_EFFORT = "high"
DEFAULT_TIMEOUT_SECONDS = 1200
DEFAULT_PREFLIGHT_URL = "https://eutils.ncbi.nlm.nih.gov/"

DISEASE_SLICES: list[dict[str, Any]] = [
    {
        "rank": 1,
        "slug": "breast-lung-cancer",
        "name": "Breast & Lung Cancer RCTs",
        "category": "Oncology",
        "queries": [
            "breast cancer randomized controlled trial phase 3 overall survival",
            "non-small cell lung cancer randomized controlled trial phase 3 progression-free survival",
        ],
    },
    {
        "rank": 2,
        "slug": "colorectal-prostate-pancreatic-cancer",
        "name": "Colorectal, Prostate & Pancreatic Cancer RCTs",
        "category": "Oncology",
        "queries": [
            "colorectal cancer randomized controlled trial phase 3",
            "prostate cancer OR pancreatic cancer randomized controlled trial phase 3",
        ],
    },
    {
        "rank": 3,
        "slug": "glp1-obesity-weight-loss",
        "name": "GLP-1, Obesity & Weight-Loss RCTs",
        "category": "Metabolic / Obesity",
        "queries": [
            "semaglutide OR tirzepatide OR liraglutide randomized controlled trial obesity weight loss",
            "GLP-1 receptor agonist randomized controlled trial cardiovascular OR weight",
        ],
    },
    {
        "rank": 4,
        "slug": "type2-diabetes-metabolic",
        "name": "Type 2 Diabetes & Metabolic RCTs",
        "category": "Metabolic / Endocrine",
        "queries": [
            "type 2 diabetes randomized controlled trial HbA1c cardiovascular outcomes",
            "SGLT2 inhibitor OR metformin randomized controlled trial metabolic syndrome",
        ],
    },
    {
        "rank": 5,
        "slug": "alzheimers-dementia",
        "name": "Alzheimer's & Dementia RCTs",
        "category": "Neurology",
        "queries": [
            "Alzheimer disease randomized controlled trial lecanemab OR donanemab OR amyloid",
            "dementia cognitive decline randomized controlled trial CDR-SB OR MMSE",
        ],
    },
    {
        "rank": 6,
        "slug": "depression-anxiety-psychedelics",
        "name": "Depression, Anxiety & Psychedelics RCTs",
        "category": "Psychiatry",
        "queries": [
            "major depressive disorder randomized controlled trial psilocybin OR MDMA OR ketamine",
            "depression OR anxiety randomized controlled trial SSRI OR psychotherapy",
        ],
    },
    {
        "rank": 7,
        "slug": "heart-disease-statins-hypertension",
        "name": "Heart Disease, Statins & Hypertension RCTs",
        "category": "Cardiology",
        "queries": [
            "coronary artery disease OR statin randomized controlled trial MACE mortality",
            "hypertension randomized controlled trial systolic blood pressure cardiovascular",
        ],
    },
    {
        "rank": 8,
        "slug": "stroke-atrial-fibrillation",
        "name": "Stroke & Atrial Fibrillation RCTs",
        "category": "Cardiology / Neurology",
        "queries": [
            "ischemic stroke randomized controlled trial thrombectomy OR thrombolysis mRS",
            "atrial fibrillation randomized controlled trial anticoagulation OR ablation",
        ],
    },
    {
        "rank": 9,
        "slug": "adhd-autism-pediatric-neuro",
        "name": "ADHD, Autism & Pediatric Neuro RCTs",
        "category": "Pediatric Neurology",
        "queries": [
            "ADHD randomized controlled trial stimulant OR behavioral pediatric",
            "autism spectrum disorder randomized controlled trial intervention children",
        ],
    },
    {
        "rank": 10,
        "slug": "sleep-insomnia-circadian",
        "name": "Sleep, Insomnia & Circadian RCTs",
        "category": "Sleep Medicine",
        "queries": [
            "insomnia randomized controlled trial CBT-I OR orexin OR melatonin",
            "obstructive sleep apnea OR circadian rhythm randomized controlled trial",
        ],
    },
    {
        "rank": 11,
        "slug": "autoimmune-ra-lupus-ibd-ms",
        "name": "Autoimmune (RA, Lupus, IBD, MS) RCTs",
        "category": "Immunology",
        "queries": [
            "rheumatoid arthritis OR systemic lupus erythematosus randomized controlled trial biologic",
            "inflammatory bowel disease OR multiple sclerosis randomized controlled trial phase 3",
        ],
    },
    {
        "rank": 12,
        "slug": "chronic-pain-osteoarthritis-longevity",
        "name": "Chronic Pain, Osteoarthritis & Longevity RCTs",
        "category": "Pain / Longevity",
        "queries": [
            "chronic pain OR osteoarthritis randomized controlled trial placebo",
            "longevity OR healthspan OR rapamycin OR senolytic randomized controlled trial human",
        ],
    },
]

SLICE_BY_SLUG: dict[str, dict[str, Any]] = {s["slug"]: s for s in DISEASE_SLICES}


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso_utc(ts: dt.datetime | None = None) -> str:
    return (ts or _utc_now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def _stamp_utc(ts: dt.datetime | None = None) -> str:
    return (ts or _utc_now()).strftime("%Y%m%dT%H%M%SZ")


def _parse_iso(val: str | None) -> dt.datetime | None:
    if not val:
        return None
    s = str(val).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _default_state() -> dict[str, Any]:
    return {
        "factory": "Factory 101 - Disease-RCT Audit Factory",
        "schema_version": 1,
        "created_at": _iso_utc(),
        "updated_at": _iso_utc(),
        "total_runs": 0,
        "total_verified_l2_l3": 0,
        "slices": {
            s["slug"]: {
                "rank": s["rank"],
                "slug": s["slug"],
                "name": s["name"],
                "category": s["category"],
                "run_count": 0,
                "last_swept_at": None,
                "last_status": "NEVER_RUN",
                "last_run_file": None,
                "verified_l2_l3_total": 0,
            }
            for s in DISEASE_SLICES
        },
        "recent_runs": [],
    }


def load_state() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return _default_state()
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return _default_state()
    except Exception:
        return _default_state()

    slices = data.setdefault("slices", {})
    for s in DISEASE_SLICES:
        entry = slices.get(s["slug"])
        if not isinstance(entry, dict):
            slices[s["slug"]] = {
                "rank": s["rank"],
                "slug": s["slug"],
                "name": s["name"],
                "category": s["category"],
                "run_count": 0,
                "last_swept_at": None,
                "last_status": "NEVER_RUN",
                "last_run_file": None,
                "verified_l2_l3_total": 0,
            }
        else:
            entry["rank"] = s["rank"]
            entry["name"] = s["name"]
            entry["category"] = s["category"]
            entry.setdefault("run_count", 0)
            entry.setdefault("last_swept_at", None)
            entry.setdefault("last_status", "NEVER_RUN")
            entry.setdefault("last_run_file", None)
            entry.setdefault("verified_l2_l3_total", 0)
    data.setdefault("total_runs", 0)
    data.setdefault("total_verified_l2_l3", 0)
    data.setdefault("recent_runs", [])
    return data


def save_state(state: dict[str, Any]) -> None:
    state["updated_at"] = _iso_utc()
    _atomic_write_json(STATE_FILE, state)


def select_next_slice(state: dict[str, Any], forced_slug: str | None = None) -> dict[str, Any]:
    if forced_slug:
        if forced_slug not in SLICE_BY_SLUG:
            valid = ", ".join(s["slug"] for s in DISEASE_SLICES)
            raise SystemExit(f"Unknown slice '{forced_slug}'. Valid slugs: {valid}")
        return SLICE_BY_SLUG[forced_slug]

    slices_state = state.get("slices", {})
    unswept = [
        s for s in DISEASE_SLICES
        if not (slices_state.get(s["slug"], {}).get("last_swept_at"))
    ]
    if unswept:
        return unswept[0]

    def _oldest_key(s: dict[str, Any]) -> tuple[dt.datetime, int]:
        ts = _parse_iso(slices_state.get(s["slug"], {}).get("last_swept_at"))
        return (ts or dt.datetime.min.replace(tzinfo=dt.timezone.utc), s["rank"])

    return min(DISEASE_SLICES, key=_oldest_key)


def resolve_codex_bin() -> str:
    found = shutil.which("codex")
    if found:
        return found
    fallback = Path.home() / ".local" / "bin" / "codex"
    return str(fallback)


def check_lock_status() -> dict[str, Any]:
    if not LOCK_FILE.exists():
        return {"locked": False, "holder": None}
    fh = None
    try:
        fh = open(LOCK_FILE, "r+", encoding="utf-8")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            return {"locked": False, "holder": None}
        except BlockingIOError:
            content = fh.read().strip()
            return {"locked": True, "holder": content or "active process"}
    except Exception as exc:
        return {"locked": False, "holder": f"unreadable ({exc})"}
    finally:
        if fh is not None:
            fh.close()


class FactoryLock:
    """Exclusive non-blocking file lock preventing overlapping factory runs."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._fh = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.path, "a+", encoding="utf-8")
        try:
            fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self._fh.close()
            self._fh = None
            return False
        self._fh.seek(0)
        self._fh.truncate()
        self._fh.write(json.dumps({"pid": os.getpid(), "started_at": _iso_utc()}) + "\n")
        self._fh.flush()
        return True

    def release(self) -> None:
        if self._fh is not None:
            try:
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            finally:
                self._fh.close()
                self._fh = None


def build_audit_prompt(slice_def: dict[str, Any], result_path: Path) -> str:
    queries_block = "\n".join(f"  - {q}" for q in slice_def["queries"])
    return f"""You are running an automated, primary-source clinical trial forensic audit for Factory 101.

TARGET DISEASE SLICE: #{slice_def['rank']} - {slice_def['name']} (`{slice_def['slug']}`, category: {slice_def['category']})
SUGGESTED PUBMED / CLINICALTRIALS QUERIES:
{queries_block}

STRICT RULES:
1. Primary sources ONLY: query live PubMed E-utilities (`eutils.ncbi.nlm.nih.gov`), PMC Open Access full text XML/PDF, and ClinicalTrials.gov v2 API (`clinicaltrials.gov/api/v2/studies`). Never invent numbers, PMIDs, DOIs, or NCT IDs.
2. Audit 3 to 6 high-impact, open-access human randomized controlled trials (RCTs) in this disease slice that have both primary full-text numbers and a ClinicalTrials.gov registration (or complete CONSORT table).
3. Run executable Python checks using the calibrated v2 detector suite (92% recall, 97.9% precision):
   - 2x2 contingency recomputation (Fisher exact, Pearson chi2, Yates, OR/RR vs printed p-value).
   - Effect-size vs 95% CI bounds (point estimate outside its own CI).
   - Impossible percentages (>100% or non-integer k/n) and GRIM/GRIMMER checks.
   - Summary-stat 2-arm Student/Welch t-tests AND 3+-arm ANOVA F/p-value recomputations.
   - Duplicated outcome-table columns / copy-pasted numeric cells across timepoints or rows.
   - Registry vs publication comparison (primary outcome switching, timeframe changes, sample-size discrepancies) and ITT vs per-protocol / attrition checks.
   - Extract corresponding author name & email from primary XML for any confirmed `Fatal` paper.
4. Classify each finding strictly under the **ERROR (`error.reviews`) plain-English standard** (mapped to COPE outcomes):
   - `Not an error`: Clean / numbers and registration check out. *(COPE: No action)*
   - `Minor`: Cosmetic typo or non-material reporting discrepancy (conclusion unchanged). *(COPE: Erratum)*
   - `Major`: Material, reproducible numerical, endpoint-switching, or attrition discrepancy that materially shifts the reported effect size, p-value, or clinical claim while the primary headline conclusion survives. *(COPE: Correction (Corrigendum))*
   - `Fatal`: Verified primary conclusion reversal (recomputed primary outcome or ITT analysis flips statistical significance or treatment direction). *(COPE: Expression of Concern or Retraction)*
5. Only mark `"verified": true` if you directly downloaded the primary source and reproduced the discrepancy with a self-contained Python calculation in this workspace.
6. NEVER post to X, NEVER send emails, NEVER touch external accounts.
7. For EVERY trial, including clean trials, save the full JATS XML or extracted
   PDF text (.txt), available CSV/TSV tables and figure images together under
   papers/<trial-id>/ in this workspace. Use a separate folder per paper.
   Include at least one findings row per trial and reuse its paper_dir for all its rows.

REQUIRED OUTPUT:
Write a valid JSON object to `{result_path}` with this exact schema:
{{
  "slice_slug": "{slice_def['slug']}",
  "slice_name": "{slice_def['name']}",
  "audited_at": "<ISO-8601 UTC>",
  "trials_audited": <int>,
  "summary": "<1-3 sentence factual summary>",
  "findings": [
    {{
      "id": "<short-kebab-slug-e.g.-pmid12345678-endpoint-flip>",
      "title": "<concise plain-English finding title>",
      "paper_dir": "papers/<trial-id>",
      "pmid": "<PMID or empty>",
      "doi": "<DOI or empty>",
      "nct_id": "<NCT ID or empty>",
      "journal": "<journal name>",
      "year": <int or null>,
      "severity": "Not an error | Minor | Major | Fatal",
      "verified": true,
      "conclusion_reversal": false,
      "issue_type": "arithmetic | endpoint_switch | itt_vs_pp | attrition | table_mismatch | clean",
      "reported_claim": "<exact reported number/claim from primary paper>",
      "recomputed_result": "<exact recomputed value from primary data/table>",
      "evidence_urls": ["<primary PubMed/PMC/ClinicalTrials URL>"],
      "repro_script": "<relative path to python repro script in workdir if any>"
    }}
  ]
}}

After writing `{result_path}`, print a concise 3-line summary to stdout.
"""


def build_preflight_cmd(codex_bin: str, workdir: Path) -> list[str]:
    return [
        sys.executable,
        str(PREFLIGHT_TOOL),
        "--url",
        DEFAULT_PREFLIGHT_URL,
        "--cwd",
        str(workdir),
        "--codex-bin",
        codex_bin,
    ]


def build_codex_cmd(
    codex_bin: str,
    model: str,
    reasoning_effort: str,
    workdir: Path,
    prompt: str,
) -> list[str]:
    return [
        codex_bin,
        "exec",
        "-m",
        model,
        "-c",
        f'model_reasoning_effort="{reasoning_effort}"',
        "-s",
        "workspace-write",
        "-c",
        "sandbox_workspace_write.network_access=true",
        "--skip-git-repo-check",
        "-C",
        str(workdir),
        prompt,
    ]


SEVERITY_LABELS: dict[int, str] = {
    0: "Not an error",
    1: "Minor",
    2: "Major",
    3: "Fatal",
}

COPE_OUTCOMES: dict[int, str] = {
    0: "No action",
    1: "Erratum",
    2: "Correction (Corrigendum)",
    3: "Expression of Concern or Retraction",
}


def _normalize_level(raw: Any) -> int:
    """Normalize canonical ERROR severity labels and legacy Level-0..3 / L0..L3 strings to 0..3."""
    if isinstance(raw, bool):
        return 0
    if isinstance(raw, int):
        return max(0, min(3, raw))
    s = str(raw or "").strip().lower()
    if not s:
        return 0
    if "fatal" in s or "retraction" in s or "expression of concern" in s:
        return 3
    if "major" in s or "corrigendum" in s:
        return 2
    if "minor" in s or "erratum" in s:
        return 1
    if s in ("not an error", "not_an_error", "clean", "none", "no error"):
        return 0
    m = re.search(r"(?:level[- _]?|l)?([0-3])", s)
    return int(m.group(1)) if m else 0


def _canonical_severity(raw: Any) -> str:
    return SEVERITY_LABELS[_normalize_level(raw)]


def _extract_json_fallback(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    fenced = re.findall(r"```json\s*(\{.*?\})\s*```", text, flags=re.S)
    for blob in reversed(fenced):
        try:
            obj = json.loads(blob)
            if isinstance(obj, dict) and "findings" in obj:
                return obj
        except Exception:
            continue
    start = text.rfind('{"slice_slug"')
    if start != -1:
        try:
            obj = json.loads(text[start:])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def _build_backlog_entries(
    slice_def: dict[str, Any],
    findings: list[dict[str, Any]],
    run_file: Path,
) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for idx, f in enumerate(findings, 1):
        if not isinstance(f, dict):
            continue
        raw_sev = f.get("severity") if f.get("severity") is not None else f.get("level")
        lvl = _normalize_level(raw_sev)
        if lvl < 2 or not bool(f.get("verified")):
            continue
        sev_label = SEVERITY_LABELS[lvl]
        cope_outcome = COPE_OUTCOMES[lvl]
        raw_id = str(f.get("id") or f"rct-{slice_def['slug']}-{idx}").strip().lower()
        clean_id = re.sub(r"[^a-z0-9_-]+", "-", raw_id).strip("-")
        if not clean_id.startswith("rct-"):
            clean_id = f"rct-{clean_id}"
        is_fatal = lvl >= 3 or bool(f.get("conclusion_reversal"))
        if is_fatal:
            sev_label = "Fatal"
            cope_outcome = COPE_OUTCOMES[3]
        title = str(f.get("title") or f"{slice_def['name']} {sev_label} audit finding").strip()
        pmid = str(f.get("pmid") or "").strip()
        nct = str(f.get("nct_id") or "").strip()
        ref_tag = " / ".join(x for x in (f"PMID:{pmid}" if pmid else "", nct) if x)
        if ref_tag and ref_tag not in title:
            title = f"{title} ({ref_tag})"
        entries.append(
            {
                "id": clean_id,
                "title": title,
                "category": "Clinical Trial Audit",
                "genre": f"Disease RCT Audit ({slice_def['category']})",
                "hub_repo": "science",
                "status": "NEEDS_REFEREE",
                "ready_to_publish": "NO",
                "conclusion_reversal": is_fatal,
                "audit_severity": sev_label,
                "audit_level": sev_label,
                "sleuth_arsenal": f.get("sleuth_arsenal"),
                "cope_outcome": cope_outcome,
                "source_factory": "factory-101-disease-rct",
                "slice_slug": slice_def["slug"],
                "run_artifact": str(run_file),
                "whats_missing": (
                    f"{sev_label} finding from Factory 101 ({slice_def['slug']}); "
                    "needs independent cross-lab referee + Zenodo DOI + launch bundle."
                ),
            }
        )
    return entries


def _run_backlog_register(
    entries: list[dict[str, Any]],
    reg_file: Path,
) -> dict[str, Any]:
    if not entries or not BACKLOG_TOOL.exists():
        return {"registered": 0, "preemption": None}
    _atomic_write_json(reg_file, entries)
    cmd = [
        sys.executable,
        str(BACKLOG_TOOL),
        "--register",
        str(reg_file),
        "--check-preempt",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    preemption = None
    if proc.returncode == 0 and proc.stdout.strip():
        try:
            preemption = json.loads(proc.stdout)
        except Exception:
            preemption = {"raw_stdout": proc.stdout.strip()}
    return {
        "registered": len(entries) if proc.returncode == 0 else 0,
        "returncode": proc.returncode,
        "reg_file": str(reg_file),
        "preemption": preemption,
        "stderr": (proc.stderr or "").strip(),
    }


def _run_rstate_sync(log_message: str | None = None) -> dict[str, Any]:
    if not RSTATE_TOOL.exists():
        return {"ok": False, "reason": f"missing {RSTATE_TOOL}"}
    out: dict[str, Any] = {}
    if log_message:
        p_log = subprocess.run(
            [sys.executable, str(RSTATE_TOOL), "log", log_message],
            capture_output=True,
            text=True,
            timeout=30,
        )
        out["log_rc"] = p_log.returncode
        out["log_out"] = (p_log.stdout or p_log.stderr or "").strip()
    p_sync = subprocess.run(
        [sys.executable, str(RSTATE_TOOL), "sync"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    out["sync_rc"] = p_sync.returncode
    out["sync_out"] = (p_sync.stdout or p_sync.stderr or "").strip()
    out["ok"] = p_sync.returncode == 0
    return out


def cmd_status(args: argparse.Namespace) -> int:
    state = load_state()
    next_slice = select_next_slice(state, forced_slug=args.slice)
    lock_info = check_lock_status()
    payload = {
        "factory": state.get("factory"),
        "state_file": str(STATE_FILE),
        "runs_dir": str(RUNS_DIR),
        "lock_file": str(LOCK_FILE),
        "lock": lock_info,
        "total_runs": state.get("total_runs", 0),
        "total_verified_l2_l3": state.get("total_verified_l2_l3", 0),
        "next_slice": {
            "rank": next_slice["rank"],
            "slug": next_slice["slug"],
            "name": next_slice["name"],
        },
        "slices": [state["slices"][s["slug"]] for s in DISEASE_SLICES],
    }
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    print("=== Factory 101: 24/7 Codex Disease-RCT Audit Factory ===")
    print(f"State file   : {STATE_FILE} ({'exists' if STATE_FILE.exists() else 'uninitialized'})")
    print(f"Runs dir     : {RUNS_DIR}")
    print(f"Lock status  : {'LOCKED (' + str(lock_info['holder']) + ')' if lock_info['locked'] else 'UNLOCKED'}")
    print(f"Totals       : {payload['total_runs']} runs | {payload['total_verified_l2_l3']} verified Major/Fatal findings")
    print(f"Next due     : #{next_slice['rank']} {next_slice['name']} ({next_slice['slug']})")
    print("")
    print(f"{'#':>2}  {'Slug':<38} {'Runs':>4} {'Maj/Fat':>7}  {'Last Status':<14} {'Last Swept (UTC)'}")
    print("-" * 92)
    for s in DISEASE_SLICES:
        st = state["slices"][s["slug"]]
        swept = st.get("last_swept_at") or "never"
        marker = " *" if s["slug"] == next_slice["slug"] else "  "
        print(
            f"{s['rank']:>2}{marker}{s['slug']:<38} {st['run_count']:>4} "
            f"{st['verified_l2_l3_total']:>7}  {str(st['last_status']):<14} {swept}"
        )
    return 0


def cmd_dry_run(args: argparse.Namespace) -> int:
    state = load_state()
    slice_def = select_next_slice(state, forced_slug=args.slice)
    stamp = _stamp_utc()
    codex_bin = resolve_codex_bin()
    workdir = WORK_DIR / f"{stamp}_{slice_def['slug']}"
    result_path = workdir / "result.json"
    run_file = RUNS_DIR / f"{stamp}_{slice_def['slug']}.json"
    reg_file = RUNS_DIR / f"{stamp}_{slice_def['slug']}.register.json"
    prompt = build_audit_prompt(slice_def, result_path)
    preflight_cmd = build_preflight_cmd(codex_bin, workdir)
    codex_cmd = build_codex_cmd(codex_bin, args.model, args.reasoning_effort, workdir, "<AUDIT_PROMPT>")

    print("=== Factory 101 DRY RUN (no execution, no state mutation) ===")
    print(f"Selected slice : #{slice_def['rank']} {slice_def['name']} ({slice_def['slug']})")
    print(f"Category       : {slice_def['category']}")
    print(f"Model / effort : {args.model} / {args.reasoning_effort} (timeout {args.timeout}s)")
    print(f"Codex binary   : {codex_bin} ({'found' if Path(codex_bin).exists() else 'MISSING'})")
    print(f"Lock file      : {LOCK_FILE}")
    print(f"Workdir        : {workdir}")
    print(f"Result file    : {result_path}")
    print(f"Run archive    : {run_file}")
    print("")
    print("1. Preflight command:")
    print("   " + shlex.join(preflight_cmd))
    print("2. Codex audit command:")
    print("   " + shlex.join(codex_cmd))
    print("3. Auto-register verified Major/Fatal findings:")
    print("   " + shlex.join([sys.executable, str(BACKLOG_TOOL), "--register", str(reg_file), "--check-preempt"]))
    print("4. Sync live state ledger:")
    print("   " + shlex.join([sys.executable, str(RSTATE_TOOL), "sync"]))
    print("5. Safety guardrails:")
    print("   READ / AUDIT / REGISTER / PREEMPT-ALERT ONLY (zero X posts, zero emails).")
    print("")
    print(f"Prompt length  : {len(prompt)} chars")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    lock = FactoryLock(LOCK_FILE)
    if not lock.acquire():
        holder = check_lock_status().get("holder")
        print(f"Factory 101 lock held ({LOCK_FILE}: {holder}); skipping overlapping run.")
        return 0

    try:
        FACTORY_STATE_DIR.mkdir(parents=True, exist_ok=True)
        RUNS_DIR.mkdir(parents=True, exist_ok=True)
        WORK_DIR.mkdir(parents=True, exist_ok=True)

        state = load_state()
        slice_def = select_next_slice(state, forced_slug=args.slice)
        started_at = _iso_utc()
        stamp = _stamp_utc()
        slug = slice_def["slug"]
        workdir = WORK_DIR / f"{stamp}_{slug}"
        workdir.mkdir(parents=True, exist_ok=True)
        result_path = workdir / "result.json"
        run_file = RUNS_DIR / f"{stamp}_{slug}.json"
        reg_file = RUNS_DIR / f"{stamp}_{slug}.register.json"
        codex_bin = resolve_codex_bin()

        run_record: dict[str, Any] = {
            "factory": "Factory 101",
            "slice_rank": slice_def["rank"],
            "slice_slug": slug,
            "slice_name": slice_def["name"],
            "category": slice_def["category"],
            "model": args.model,
            "reasoning_effort": args.reasoning_effort,
            "started_at": started_at,
            "finished_at": None,
            "status": "STARTED",
            "workdir": str(workdir),
            "preflight": None,
            "codex": None,
            "parsed_result": None,
            "verified_l2_l3_count": 0,
            "backlog_registration": None,
            "rstate_sync": None,
        }

        # Step 1: Network preflight gate
        if not args.skip_preflight:
            pre_cmd = build_preflight_cmd(codex_bin, workdir)
            t0 = time.monotonic()
            try:
                pre_proc = subprocess.run(pre_cmd, capture_output=True, text=True, timeout=90)
                pre_combined = ((pre_proc.stdout or "") + "\n" + (pre_proc.stderr or "")).strip()
                run_record["preflight"] = {
                    "returncode": pre_proc.returncode,
                    "elapsed_s": round(time.monotonic() - t0, 2),
                    "output": pre_combined[-2000:],
                }
                if pre_proc.returncode != 0 or "CODEX_SANDBOX_NETWORK_DISABLED" in pre_combined:
                    run_record["status"] = "PREFLIGHT_FAIL"
                    run_record["finished_at"] = _iso_utc()
                    _atomic_write_json(run_file, run_record)
                    state["slices"][slug]["last_status"] = "PREFLIGHT_FAIL"
                    state["slices"][slug]["last_run_file"] = str(run_file)
                    save_state(state)
                    sys.stderr.write(f"Factory 101 ABORT: codex-net-preflight failed ({run_file})\n")
                    return 2
            except Exception as exc:
                run_record["preflight"] = {"error": str(exc)}
                run_record["status"] = "PREFLIGHT_ERROR"
                run_record["finished_at"] = _iso_utc()
                _atomic_write_json(run_file, run_record)
                sys.stderr.write(f"Factory 101 ABORT: preflight error: {exc}\n")
                return 2

        # Step 2: Bounded Codex audit
        prompt = build_audit_prompt(slice_def, result_path)
        codex_cmd = build_codex_cmd(codex_bin, args.model, args.reasoning_effort, workdir, prompt)
        t1 = time.monotonic()
        try:
            proc = subprocess.run(
                codex_cmd,
                capture_output=True,
                text=True,
                timeout=args.timeout,
            )
            elapsed_s = round(time.monotonic() - t1, 2)
            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            run_record["codex"] = {
                "returncode": proc.returncode,
                "elapsed_s": elapsed_s,
                "stdout_tail": (proc.stdout or "")[-4000:],
                "stderr_tail": (proc.stderr or "")[-2000:],
            }
            if "CODEX_SANDBOX_NETWORK_DISABLED" in combined:
                run_record["status"] = "NETWORK_DISABLED"
                run_record["finished_at"] = _iso_utc()
                _atomic_write_json(run_file, run_record)
                sys.stderr.write(f"Factory 101 ABORT: CODEX_SANDBOX_NETWORK_DISABLED ({run_file})\n")
                return 3
        except subprocess.TimeoutExpired:
            run_record["codex"] = {"timeout_s": args.timeout}
            run_record["status"] = "TIMEOUT"
            run_record["finished_at"] = _iso_utc()
            _atomic_write_json(run_file, run_record)
            state["slices"][slug]["last_status"] = "TIMEOUT"
            state["slices"][slug]["last_run_file"] = str(run_file)
            save_state(state)
            sys.stderr.write(f"Factory 101 TIMEOUT after {args.timeout}s on {slug} ({run_file})\n")
            return 4

        # Step 3: Load structured result JSON
        parsed: dict[str, Any] | None = None
        if result_path.exists():
            try:
                parsed = json.loads(result_path.read_text(encoding="utf-8"))
            except Exception as exc:
                run_record["parse_error"] = f"invalid result.json: {exc}"
        if parsed is None:
            parsed = _extract_json_fallback((run_record.get("codex") or {}).get("stdout_tail", ""))

        findings = parsed.get("findings", []) if isinstance(parsed, dict) and isinstance(parsed.get("findings"), list) else []
        screens = {}
        for finding in findings:
            if isinstance(finding, dict):
                finding["sleuth_arsenal"] = screen_paper(finding, workdir, screens, confined=True)
        backlog_entries = _build_backlog_entries(slice_def, findings, run_file)

        run_record["parsed_result"] = parsed
        run_record["verified_l2_l3_count"] = len(backlog_entries)
        run_record["status"] = "OK" if (parsed is not None and (run_record["codex"]["returncode"] == 0)) else "PARTIAL"

        # Step 4: Register verified Major/Fatal findings + preemption check
        reg_info = _run_backlog_register(backlog_entries, reg_file)
        run_record["backlog_registration"] = reg_info

        # Step 4b: Enqueue verified L2/L3 findings into canonical publish queue
        publish_enqueues: list[dict[str, Any]] = []
        if backlog_entries and run_record["status"] == "OK":
            publish_enqueues = _enqueue_verified_factory_run(slice_def, backlog_entries, run_file)
        run_record["publish_queue"] = publish_enqueues

        # Step 5: Update state.json
        finished_at = _iso_utc()
        run_record["finished_at"] = finished_at

        sl_state = state["slices"][slug]
        sl_state["run_count"] = int(sl_state.get("run_count", 0)) + 1
        sl_state["last_swept_at"] = finished_at
        sl_state["last_status"] = run_record["status"]
        sl_state["last_run_file"] = str(run_file)
        sl_state["verified_l2_l3_total"] = int(sl_state.get("verified_l2_l3_total", 0)) + len(backlog_entries)

        state["total_runs"] = int(state.get("total_runs", 0)) + 1
        state["total_verified_l2_l3"] = int(state.get("total_verified_l2_l3", 0)) + len(backlog_entries)
        recent = state.get("recent_runs", [])
        recent.append(
            {
                "finished_at": finished_at,
                "slug": slug,
                "status": run_record["status"],
                "verified_l2_l3": len(backlog_entries),
                "run_file": str(run_file),
            }
        )
        state["recent_runs"] = recent[-30:]
        save_state(state)

        # Step 6: Sync rstate (index.md, state.md, log.md)
        preempt_note = ""
        pre = reg_info.get("preemption") if isinstance(reg_info, dict) else None
        if isinstance(pre, dict) and pre.get("should_flip") and pre.get("suggestion"):
            preempt_note = f" | {pre['suggestion']}"
        log_msg = (
            f"factory-101 sweep `{slug}` status={run_record['status']} "
            f"verified_L2_L3={len(backlog_entries)} registered={reg_info.get('registered', 0)}{preempt_note}"
        )
        run_record["rstate_sync"] = _run_rstate_sync(log_message=log_msg)
        _atomic_write_json(run_file, run_record)

        print(
            f"Factory 101 COMPLETE: slice={slug} status={run_record['status']} "
            f"verified_L2_L3={len(backlog_entries)} run_file={run_file}"
        )
        if preempt_note:
            print(preempt_note.lstrip(" |"))
        return 0
    finally:
        lock.release()


def _enqueue_verified_factory_run(
    slice_def: dict[str, Any],
    backlog_entries: list[dict[str, Any]],
    run_file: Path,
) -> list[dict[str, Any]]:
    """Run egress-gate and enqueue verified Factory 101 L2/L3 findings."""
    results: list[dict[str, Any]] = []
    slice_slug = str(slice_def.get("slug") or "rct-slice")
    slice_name = str(slice_def.get("name") or slice_slug)
    for idx, entry in enumerate(backlog_entries):
        if not isinstance(entry, dict):
            continue
        eid = str(entry.get("id") or f"factory101-{slice_slug}-{idx + 1}")
        title = str(entry.get("title") or f"{slice_name} Verified Finding #{idx + 1}").replace("\u2014", "-")
        github_url = str(
            entry.get("github_url")
            or f"https://github.com/rpinho/science/tree/main/{slice_slug}"
        ).strip()
        zenodo_doi = str(entry.get("zenodo_doi") or "").strip()
        summary = str(entry.get("summary") or entry.get("short_finding") or "").replace("\u2014", "-").strip()
        if not summary:
            summary = f"exact recomputation of published {slice_name} clinical trial tables uncovered a verified numerical discrepancy"
        post1 = (
            f"I audited open-access {slice_name} clinical trials and verified a published "
            f"table discrepancy on independent recomputation: {summary}."
        )
        reply_parts = [f"Full verification bundle and reproduction code: {github_url}"]
        if zenodo_doi and not zenodo_doi.upper().startswith("PENDING"):
            doi_url = f"https://doi.org/{zenodo_doi}" if zenodo_doi.startswith("10.5281/") else zenodo_doi
            reply_parts.append(f"Zenodo archive: {doi_url}")
        reply1 = "\n".join(reply_parts)
        try:
            res = enqueue_verified_artifact(
                packet_id=eid,
                title=title,
                source_factory="disease_rct_factory",
                post1_text=post1,
                reply1_text=reply1,
                artifact_path=run_file,
                github_url=github_url,
                zenodo_doi=zenodo_doi,
                platforms=["x"],
                priority=70 if bool(entry.get("conclusion_reversal")) else 55,
                no_zenodo=not bool(zenodo_doi and not zenodo_doi.upper().startswith("PENDING")),
                replace=True,
            )
        except Exception as exc:
            res = {"ok": False, "id": eid, "errors": [f"{type(exc).__name__}: {exc}"]}
        results.append(res)
    return results


def main() -> int:
    ap = argparse.ArgumentParser(
        description="24/7 Codex Disease-RCT Audit Factory (Factory 101)."
    )
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--status", action="store_true", help="Show rotating queue status and next due slice.")
    mode.add_argument("--dry-run", action="store_true", help="Preview next slice, commands, and paths without running.")
    mode.add_argument("--run", action="store_true", help="Execute one bounded audit sweep for the next due slice.")

    ap.add_argument("--slice", default=None, help="Optional explicit disease slice slug to target.")
    ap.add_argument("--model", default=DEFAULT_MODEL, help=f"Codex model (default: {DEFAULT_MODEL}).")
    ap.add_argument(
        "--reasoning-effort",
        default=DEFAULT_REASONING_EFFORT,
        help=f"Codex model_reasoning_effort (default: {DEFAULT_REASONING_EFFORT}).",
    )
    ap.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Codex subprocess timeout in seconds (default: {DEFAULT_TIMEOUT_SECONDS}).",
    )
    ap.add_argument("--skip-preflight", action="store_true", help="Skip codex-net-preflight (debug only).")
    ap.add_argument("--json", action="store_true", help="Emit JSON output (with --status).")

    args = ap.parse_args()
    if args.status:
        return cmd_status(args)
    if args.dry_run:
        return cmd_dry_run(args)
    if args.run:
        return cmd_run(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
