#!/usr/bin/env python3
"""24/7 Autonomous Literature-Audit Worker (5-stage stateless, file-locked CLI).

Stages executed on each tick (`--once`):
  1. Ingest: Pull verified Major/Fatal findings from Factory 101 runs
     (`~/.local/state/disease-rct-factory/runs/*.json`) AND rotate through
     high-value EuropePMC / PMC open-access shards into `work_queue.sqlite`.
  2. Deterministic Screen: Lease items, fetch JATS XML when needed, run
     `skills/literature-audit-factory/scripts/screen_paper.py --json`, and check
     Crossref for existing errata/retractions.
  3. Verify (Dual Cross-Lab Referee): For Major/Fatal candidates with 0 Crossref
     errata, dispatch blind cross-lab verification (`claude -p` + `codex exec`,
     $0 native CLIs, `timeout=300`, `codex-net-preflight`). Only dual-confirmed
     Major/Fatal findings advance.
  4. Ledger + Polite Author Outreach: Append verified findings (ZERO email
     addresses) to `audit_ledger.json` + `AUDIT_LEDGER.md`, validate draft via
     `tools/email-voice-gate.py --academic`, and invoke `tools/author_notify.py`
     reading `--from` from `~/.config/rstack/audit_from_email`.
  5. Confirmation Watcher & Release-Packet Draft: Check
     `gmail readonly search 'label:"Open Science" newer_than:2d -from:me'`
     for new human author confirmations, record them in `confirmations.json`,
     and emit a Claim-vs-Reality draft bundle in `drafts/` (never auto-posting).

Pure Python 3.10+ standard library only (zero external dependencies).
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

REPO_ROOT = Path(os.environ.get("RSTACK_ROOT", str(Path(__file__).resolve().parent.parent)))
sys.path.insert(0, str(REPO_ROOT / "tools"))

from work_queue import WorkQueue  # noqa: E402
from publish_queue import enqueue_verified_artifact  # noqa: E402

DEFAULT_STATE_DIR = Path(
    os.environ.get(
        "AUDIT_WORKER_STATE_DIR",
        str(Path.home() / ".local" / "state" / "audit-worker"),
    )
)
DEFAULT_FACTORY101_DIR = Path(
    os.environ.get(
        "FACTORY101_RUNS_DIR",
        str(Path.home() / ".local" / "state" / "disease-rct-factory" / "runs"),
    )
)
SCREEN_PAPER_SCRIPT = (
    REPO_ROOT / "skills" / "literature-audit-factory" / "scripts" / "screen_paper.py"
)
AUTHOR_NOTIFY_SCRIPT = REPO_ROOT / "tools" / "author_notify.py"
EMAIL_VOICE_GATE_SCRIPT = REPO_ROOT / "tools" / "email-voice-gate.py"
CODEX_NET_PREFLIGHT_SCRIPT = REPO_ROOT / "tools" / "codex-net-preflight"
AUDIT_FROM_EMAIL_CFG = Path.home() / ".config" / "rstack" / "audit_from_email"

CLAUDE_REFEREE_MODEL = os.environ.get("AUDIT_CLAUDE_MODEL", "claude-opus-5-6")
CODEX_REFEREE_MODEL = os.environ.get("AUDIT_CODEX_MODEL", "gpt-6.3-astra")
REFEREE_TIMEOUT_S = int(os.environ.get("AUDIT_REFEREE_TIMEOUT", "300"))
HTTP_TIMEOUT_S = 30
USER_AGENT = "rstack-audit-worker/1.0 (mailto:open-science@example.org)"

PMC_OA_SHARDS: list[dict[str, str]] = [
    {
        "slug": "rct-open-access-recent",
        "query": 'OPEN_ACCESS:y AND PUB_TYPE:"Randomized Controlled Trial" AND FIRST_PDATE:[2024-01-01 TO 2026-12-31]',
    },
    {
        "slug": "nature-medicine-oa",
        "query": 'OPEN_ACCESS:y AND JOURNAL:"Nature Medicine" AND FIRST_PDATE:[2023-01-01 TO 2026-12-31]',
    },
    {
        "slug": "jama-network-open-rct",
        "query": 'OPEN_ACCESS:y AND JOURNAL:"JAMA Network Open" AND PUB_TYPE:"Randomized Controlled Trial"',
    },
    {
        "slug": "bmj-oa-rct",
        "query": 'OPEN_ACCESS:y AND JOURNAL:"BMJ" AND PUB_TYPE:"Randomized Controlled Trial"',
    },
    {
        "slug": "plos-medicine-oa",
        "query": 'OPEN_ACCESS:y AND JOURNAL:"PLoS Medicine" AND FIRST_PDATE:[2023-01-01 TO 2026-12-31]',
    },
    {
        "slug": "nature-communications-clinical",
        "query": 'OPEN_ACCESS:y AND JOURNAL:"Nature Communications" AND ("randomized" OR "clinical trial")',
    },
    {
        "slug": "elife-oa-recent",
        "query": 'OPEN_ACCESS:y AND JOURNAL:"eLife" AND FIRST_PDATE:[2024-01-01 TO 2026-12-31]',
    },
    {
        "slug": "lancet-open-oa",
        "query": 'OPEN_ACCESS:y AND JOURNAL:"eClinicalMedicine" AND PUB_TYPE:"Randomized Controlled Trial"',
    },
]

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
PMCID_RE = re.compile(r"\b(PMC\d+)\b", re.IGNORECASE)
AUTO_REPLY_RE = re.compile(
    r"(mailer-daemon|postmaster|no-?reply|out of office|automatic reply|auto-reply|delivery status notification|undeliverable)",
    re.IGNORECASE,
)


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_doi(raw: str | None) -> str:
    if not raw:
        return ""
    s = str(raw).strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^doi:\s*", "", s, flags=re.IGNORECASE)
    return s.strip().rstrip(".").lower()


def safe_slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("_")[:120] or "item"


def strip_em_dashes(text: str) -> str:
    return text.replace("\u2014", " - ").replace("\u2013", "-")


def scrub_emails(text: str) -> str:
    return EMAIL_RE.sub("[redacted-email]", text)


def resolve_ledger_dir(explicit: str | Path | None = None) -> Path:
    if explicit:
        return Path(explicit)
    env_dir = os.environ.get("AUDIT_LEDGER_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    candidates = [
        Path.home() / "dev" / "rpinho-science",
        Path.home() / "dev" / "open-science" / "science",
    ]
    for cand in candidates:
        if (cand / "audit_ledger.json").exists() or cand.is_dir():
            return cand
    return DEFAULT_STATE_DIR / "ledger"


def load_audit_from_email() -> str:
    env_val = os.environ.get("SCIENCE_AUDIT_FROM_EMAIL", "").strip()
    if env_val:
        return env_val
    if AUDIT_FROM_EMAIL_CFG.is_file():
        return AUDIT_FROM_EMAIL_CFG.read_text(encoding="utf-8").strip()
    return ""


def ensure_claude_oauth_env() -> None:
    if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return
    tok_path = Path.home() / ".config" / "claude" / "oauth-token"
    try:
        if tok_path.is_file():
            tok = tok_path.read_text(encoding="utf-8").strip()
            if tok:
                os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = tok
    except OSError:
        pass


def http_get_text(url: str, timeout: int = HTTP_TIMEOUT_S) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def http_get_json(url: str, timeout: int = HTTP_TIMEOUT_S) -> dict[str, Any]:
    return json.loads(http_get_text(url, timeout=timeout))


def load_existing_ledger_dois(ledger_dir: Path) -> set[str]:
    ledger_json = ledger_dir / "audit_ledger.json"
    if not ledger_json.is_file():
        return set()
    try:
        data = json.loads(ledger_json.read_text(encoding="utf-8"))
        entries = data.get("verified_major_plus_ledger", [])
        return {
            normalize_doi(row.get("doi"))
            for row in entries
            if isinstance(row, dict) and row.get("doi")
        }
    except Exception:
        return set()


def extract_pmcid_from_urls(urls: list[str] | None) -> str:
    for u in urls or []:
        m = PMCID_RE.search(str(u))
        if m:
            return m.group(1).upper()
    return ""


# ---------------------------------------------------------------------------
# Stage 1: Ingest (Factory 101 + PMC / EuropePMC OA shard rotation)
# ---------------------------------------------------------------------------


def ingest_factory101(
    wq: WorkQueue,
    factory101_dir: Path,
    ledger_dois: set[str],
    dry_run: bool = False,
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "files_scanned": 0,
        "candidates_found": 0,
        "enqueued": 0,
        "skipped_existing_queue": 0,
        "skipped_in_ledger": 0,
        "would_enqueue": [],
    }
    if not factory101_dir.is_dir():
        return summary

    for path in sorted(factory101_dir.glob("*.json")):
        if path.name.endswith(".register.json"):
            continue
        summary["files_scanned"] += 1
        try:
            run_data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        parsed = run_data.get("parsed_result") or {}
        findings = parsed.get("findings") or []
        for f in findings:
            if not isinstance(f, dict):
                continue
            sev = str(f.get("severity", "")).strip()
            if sev not in ("Major", "Fatal"):
                continue
            if not bool(f.get("verified")):
                continue
            doi = normalize_doi(f.get("doi"))
            if not doi:
                continue
            summary["candidates_found"] += 1
            if doi in ledger_dois:
                summary["skipped_in_ledger"] += 1
                continue
            key = f"doi:{doi}"
            priority = 100 if sev == "Fatal" else 80
            payload = {
                "source": "factory101",
                "run_file": path.name,
                "slice_slug": run_data.get("slice_slug", ""),
                "finding_id": f.get("id", ""),
                "title": str(f.get("title", "")).strip(),
                "doi": doi,
                "pmid": str(f.get("pmid", "")).strip(),
                "pmcid": extract_pmcid_from_urls(f.get("evidence_urls")),
                "nct_id": str(f.get("nct_id", "")).strip(),
                "journal": str(f.get("journal", "")).strip(),
                "year": f.get("year"),
                "severity": sev,
                "conclusion_reversal": bool(f.get("conclusion_reversal", False)),
                "issue_type": str(f.get("issue_type", "")).strip(),
                "reported_claim": str(f.get("reported_claim", "")).strip(),
                "recomputed_result": str(f.get("recomputed_result", "")).strip(),
                "evidence_urls": list(f.get("evidence_urls") or []),
            }
            if dry_run:
                existing = wq.get_by_key(key)
                if existing is not None:
                    summary["skipped_existing_queue"] += 1
                else:
                    summary["would_enqueue"].append({"key": key, "severity": sev, "journal": payload["journal"]})
                continue
            res = wq.enqueue("factory101_finding", key, payload, priority=priority)
            if res["inserted"]:
                summary["enqueued"] += 1
            else:
                summary["skipped_existing_queue"] += 1
    return summary


def ingest_pmc_shard(
    wq: WorkQueue,
    state_dir: Path,
    ledger_dois: set[str],
    page_size: int = 10,
    dry_run: bool = False,
) -> dict[str, Any]:
    cursor_path = state_dir / "shard_cursor.json"
    idx = 0
    if cursor_path.is_file():
        try:
            idx = int(json.loads(cursor_path.read_text(encoding="utf-8")).get("next_index", 0))
        except Exception:
            idx = 0
    shard = PMC_OA_SHARDS[idx % len(PMC_OA_SHARDS)]
    summary: dict[str, Any] = {
        "shard_slug": shard["slug"],
        "fetched": 0,
        "enqueued": 0,
        "skipped_existing": 0,
        "error": None,
    }
    if dry_run:
        summary["note"] = "dry_run: skipped live EuropePMC HTTP query"
        return summary

    params = urllib.parse.urlencode(
        {
            "query": shard["query"],
            "format": "json",
            "pageSize": str(page_size),
            "resultType": "core",
            "sort": "P_PDATE_D desc",
        }
    )
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?{params}"
    try:
        data = http_get_json(url, timeout=HTTP_TIMEOUT_S)
        results = (data.get("resultList") or {}).get("result") or []
        summary["fetched"] = len(results)
        for rec in results:
            doi = normalize_doi(rec.get("doi"))
            pmcid = str(rec.get("pmcid") or "").strip().upper()
            if not doi or not pmcid:
                continue
            if doi in ledger_dois:
                summary["skipped_existing"] += 1
                continue
            key = f"doi:{doi}"
            payload = {
                "source": "europepmc_shard",
                "shard_slug": shard["slug"],
                "doi": doi,
                "pmid": str(rec.get("pmid") or "").strip(),
                "pmcid": pmcid,
                "title": str(rec.get("title") or "").strip(),
                "journal": str(rec.get("journalTitle") or "").strip(),
                "year": rec.get("pubYear"),
                "evidence_urls": [
                    f"https://doi.org/{doi}",
                    f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
                ],
            }
            res = wq.enqueue("pmc_doi", key, payload, priority=50)
            if res["inserted"]:
                summary["enqueued"] += 1
            else:
                summary["skipped_existing"] += 1
    except Exception as exc:
        summary["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        state_dir.mkdir(parents=True, exist_ok=True)
        cursor_path.write_text(
            json.dumps(
                {
                    "next_index": (idx + 1) % len(PMC_OA_SHARDS),
                    "last_shard": shard["slug"],
                    "updated_utc": utc_now_iso(),
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    return summary


# ---------------------------------------------------------------------------
# Stage 2: Deterministic Screen + Crossref Erratum Check
# ---------------------------------------------------------------------------


def resolve_pmcid_via_europepmc(doi: str) -> str:
    params = urllib.parse.urlencode({"query": f'DOI:"{doi}"', "format": "json", "pageSize": "1"})
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?{params}"
    try:
        data = http_get_json(url, timeout=HTTP_TIMEOUT_S)
        results = (data.get("resultList") or {}).get("result") or []
        if results and results[0].get("pmcid"):
            return str(results[0]["pmcid"]).strip().upper()
    except Exception:
        pass
    return ""


def fetch_jats_xml(doi: str, pmcid: str, cache_dir: Path) -> Path | None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    xml_path = cache_dir / f"{safe_slug(doi)}.xml"
    if xml_path.is_file() and xml_path.stat().st_size > 200:
        return xml_path
    cid = pmcid.strip().upper() if pmcid else resolve_pmcid_via_europepmc(doi)
    if not cid:
        return None
    url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{cid}/fullTextXML"
    try:
        xml_text = http_get_text(url, timeout=HTTP_TIMEOUT_S)
        if "<article" in xml_text or "<?xml" in xml_text:
            xml_path.write_text(xml_text, encoding="utf-8")
            return xml_path
    except Exception:
        return None
    return None


def extract_corresp_emails_from_xml(xml_path: Path | None) -> list[str]:
    if xml_path is None or not xml_path.is_file():
        return []
    found: list[str] = []
    try:
        root = ET.fromstring(xml_path.read_text(encoding="utf-8", errors="ignore"))
        for elem in root.iter():
            tag = elem.tag.split("}")[-1].lower()
            if tag == "email" and elem.text:
                for addr in EMAIL_RE.findall(elem.text):
                    low = addr.lower()
                    if low not in found:
                        found.append(low)
    except Exception:
        pass
    return found[:3]


def check_crossref_errata(doi: str) -> dict[str, Any]:
    url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='')}"
    try:
        data = http_get_json(url, timeout=20)
        msg = data.get("message") or {}
        updates: list[str] = []
        for u in msg.get("update-to") or []:
            if isinstance(u, dict) and u.get("type"):
                updates.append(str(u["type"]))
        rel = msg.get("relation") or {}
        for rel_key in ("is-updated-by", "has-correction", "is-retracted-by"):
            if rel.get(rel_key):
                updates.append(rel_key)
        return {"ok": True, "errata_count": len(updates), "updates": updates}
    except Exception as exc:
        return {"ok": False, "errata_count": 0, "error": f"{type(exc).__name__}: {exc}"}


def run_deterministic_screen(xml_path: Path) -> dict[str, Any]:
    if not SCREEN_PAPER_SCRIPT.is_file():
        return {"ok": False, "error": f"screen_paper.py missing: {SCREEN_PAPER_SCRIPT}", "flags": []}
    proc = subprocess.run(
        [sys.executable, str(SCREEN_PAPER_SCRIPT), str(xml_path), "--json"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        return {
            "ok": False,
            "returncode": proc.returncode,
            "error": (proc.stderr or proc.stdout).strip()[:500],
            "flags": [],
        }
    try:
        parsed = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"invalid json from screen_paper.py: {exc}", "flags": []}

    flags: list[dict[str, Any]] = []
    if isinstance(parsed, dict):
        flags = list(parsed.get("flags") or parsed.get("findings") or [])
        if not flags and isinstance(parsed.get("files"), list):
            for fobj in parsed["files"]:
                if isinstance(fobj, dict):
                    flags.extend(fobj.get("flags") or fobj.get("findings") or [])
    elif isinstance(parsed, list):
        for elem in parsed:
            if isinstance(elem, dict):
                flags.extend(elem.get("flags") or elem.get("findings") or [elem])
    return {"ok": True, "flag_count": len(flags), "flags": flags[:25], "raw_summary": str(parsed)[:1000]}


# ---------------------------------------------------------------------------
# Stage 3: Dual Cross-Lab Referee Verification ($0 native CLIs)
# ---------------------------------------------------------------------------


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    text = raw_text.strip()
    if not text:
        return None
    # Strip markdown code fences if present
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            pass
    return None


def build_referee_prompt(payload: dict[str, Any], screen_res: dict[str, Any]) -> str:
    compact = {
        "doi": payload.get("doi"),
        "pmcid": payload.get("pmcid"),
        "journal": payload.get("journal"),
        "year": payload.get("year"),
        "title": payload.get("title"),
        "source": payload.get("source"),
        "reported_claim": payload.get("reported_claim", ""),
        "recomputed_result": payload.get("recomputed_result", ""),
        "deterministic_flags": screen_res.get("flags", [])[:10],
    }
    return (
        "You are an independent blind scientific referee auditing a candidate numerical or "
        "statistical discrepancy under the ERROR (error.reviews) severity taxonomy "
        "(Not an error, Minor, Major, Fatal). Evaluate ONLY the objective mathematical "
        "evidence below. Do not speculate on author intent.\n\n"
        f"CANDIDATE DATA:\n{json.dumps(compact, indent=2, ensure_ascii=False)}\n\n"
        "Respond with ONLY a single JSON object matching this exact schema:\n"
        '{"verdict": "CONFIRMED" | "REJECTED", '
        '"severity": "Not an error" | "Minor" | "Major" | "Fatal", '
        '"conclusion_reversal": true | false, '
        '"claim_vs_reality": {"claim": "plain-English summary of paper claim", '
        '"reality": "plain-English summary of what exact recomputation shows"}, '
        '"rationale": "concise technical justification"}'
    )


def run_codex_preflight(cwd: Path) -> bool:
    if not CODEX_NET_PREFLIGHT_SCRIPT.is_file():
        return True
    try:
        proc = subprocess.run(
            [sys.executable, str(CODEX_NET_PREFLIGHT_SCRIPT), "--cwd", str(cwd)],
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def call_claude_referee(prompt: str, timeout: int = REFEREE_TIMEOUT_S) -> dict[str, Any]:
    ensure_claude_oauth_env()
    claude_bin = shutil.which("claude")
    if not claude_bin:
        return {"ok": False, "error": "claude CLI not found on PATH"}
    cmd = [
        claude_bin,
        "-p",
        "--model",
        CLAUDE_REFEREE_MODEL,
        "--output-format",
        "text",
        prompt,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        if proc.returncode != 0:
            return {"ok": False, "error": (proc.stderr or proc.stdout).strip()[:400]}
        parsed = _extract_json_object(proc.stdout)
        if not parsed:
            return {"ok": False, "error": "unparseable JSON from claude referee"}
        return {"ok": True, "referee": CLAUDE_REFEREE_MODEL, "result": parsed}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def call_codex_referee(prompt: str, workdir: Path, timeout: int = REFEREE_TIMEOUT_S) -> dict[str, Any]:
    codex_bin = shutil.which("codex") or str(Path.home() / ".local" / "bin" / "codex")
    if not Path(codex_bin).exists():
        return {"ok": False, "error": "codex CLI not found"}
    cmd = [
        codex_bin,
        "exec",
        "-m",
        CODEX_REFEREE_MODEL,
        "-c",
        'model_reasoning_effort="high"',
        "-s",
        "workspace-write",
        "-c",
        "sandbox_workspace_write.network_access=true",
        "--skip-git-repo-check",
        "-C",
        str(workdir),
        prompt,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if "CODEX_SANDBOX_NETWORK_DISABLED" in combined:
            return {"ok": False, "error": "CODEX_SANDBOX_NETWORK_DISABLED"}
        if proc.returncode != 0:
            return {"ok": False, "error": combined.strip()[:400]}
        parsed = _extract_json_object(proc.stdout)
        if not parsed:
            return {"ok": False, "error": "unparseable JSON from codex referee"}
        return {"ok": True, "referee": CODEX_REFEREE_MODEL, "result": parsed}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def run_dual_referee(
    payload: dict[str, Any],
    screen_res: dict[str, Any],
    workdir: Path,
    preflight_ok: bool,
) -> dict[str, Any]:
    prompt = build_referee_prompt(payload, screen_res)
    claude_res = call_claude_referee(prompt)
    if not preflight_ok:
        codex_res = {"ok": False, "error": "CODEX_NET_PREFLIGHT_FAIL"}
    else:
        codex_res = call_codex_referee(prompt, workdir)

    confirmed = False
    agreed_severity = "Not an error"
    if claude_res.get("ok") and codex_res.get("ok"):
        c = claude_res["result"]
        x = codex_res["result"]
        c_ok = c.get("verdict") == "CONFIRMED" and c.get("severity") in ("Major", "Fatal")
        x_ok = x.get("verdict") == "CONFIRMED" and x.get("severity") in ("Major", "Fatal")
        if c_ok and x_ok:
            confirmed = True
            # Conservative severity: Fatal only if both agree Fatal, else Major
            agreed_severity = "Fatal" if (c.get("severity") == "Fatal" and x.get("severity") == "Fatal") else "Major"

    return {
        "dual_confirmed": confirmed,
        "severity": agreed_severity,
        "claude": claude_res,
        "codex": codex_res,
    }


# ---------------------------------------------------------------------------
# Stage 4: Public Ledger Append (ZERO emails) + Polite Author Outreach
# ---------------------------------------------------------------------------


def append_to_ledger(
    ledger_dir: Path,
    entry: dict[str, Any],
    dry_run: bool = False,
) -> dict[str, Any]:
    ledger_json = ledger_dir / "audit_ledger.json"
    ledger_md = ledger_dir / "AUDIT_LEDGER.md"
    doi = normalize_doi(entry.get("doi"))
    if not doi:
        return {"appended": False, "reason": "missing_doi"}

    clean_entry = {
        "doi": doi,
        "pmcid": str(entry.get("pmcid") or "-").strip() or "-",
        "journal": scrub_emails(strip_em_dashes(str(entry.get("journal") or "-").strip())),
        "year": entry.get("year") if isinstance(entry.get("year"), int) else "-",
        "severity": str(entry.get("severity", "Major")).strip(),
        "short_finding": scrub_emails(
            strip_em_dashes(str(entry.get("short_finding") or "").strip())
        )[:400],
        "author_status": str(entry.get("author_status") or "verified_not_yet_contacted").strip(),
    }

    if dry_run:
        return {"appended": False, "dry_run": True, "entry": clean_entry}

    ledger_dir.mkdir(parents=True, exist_ok=True)
    if ledger_json.is_file():
        data = json.loads(ledger_json.read_text(encoding="utf-8"))
    else:
        data = {
            "schema_version": "1.0.0",
            "updated_utc": utc_now_iso(),
            "aggregate_tally": {
                "dual_refereed_major_plus_active_ledger_papers": 0,
                "dual_refereed_fatal_count": 0,
                "dual_refereed_major_count": 0,
                "author_status_breakdown": {},
            },
            "verified_major_plus_ledger": [],
        }

    rows = data.setdefault("verified_major_plus_ledger", [])
    existing_dois = {normalize_doi(r.get("doi")) for r in rows if isinstance(r, dict)}
    if doi in existing_dois:
        return {"appended": False, "reason": "already_in_ledger"}

    rows.append(clean_entry)
    data["updated_utc"] = utc_now_iso()
    tally = data.setdefault("aggregate_tally", {})
    tally["dual_refereed_major_plus_active_ledger_papers"] = len(rows)
    tally["dual_refereed_fatal_count"] = sum(1 for r in rows if r.get("severity") == "Fatal")
    tally["dual_refereed_major_count"] = sum(1 for r in rows if r.get("severity") == "Major")
    breakdown: dict[str, int] = {}
    for r in rows:
        st = str(r.get("author_status") or "verified_not_yet_contacted")
        breakdown[st] = breakdown.get(st, 0) + 1
    tally["author_status_breakdown"] = breakdown

    tmp_json = ledger_json.with_suffix(".json.tmp")
    tmp_json.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp_json, ledger_json)

    idx_num = len(rows)
    md_row = (
        f"| {idx_num} | [{doi}](https://doi.org/{doi}) | `{clean_entry['pmcid']}` "
        f"| {clean_entry['journal']} | {clean_entry['year']} "
        f"| **{clean_entry['severity']}** | {clean_entry['short_finding'].replace('|', '/')} "
        f"| `{clean_entry['author_status']}` |\n"
    )
    if ledger_md.is_file():
        with ledger_md.open("a", encoding="utf-8") as mf:
            mf.write(md_row)
    else:
        header = (
            "# Open-Science Literature Audit Ledger\n\n"
            "| # | DOI | PMCID | Journal | Year | Severity | Finding | Author Status |\n"
            "|---:|---|---|---|---:|---|---|---|\n"
        )
        ledger_md.write_text(header + md_row, encoding="utf-8")
    return {"appended": True, "index": idx_num, "doi": doi}


def send_polite_author_outreach(
    payload: dict[str, Any],
    recipients: list[str],
    summary_text: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    if not recipients:
        return {"sent": False, "reason": "no_corresponding_email_found"}
    from_email = load_audit_from_email()
    if not from_email and not dry_run:
        return {"sent": False, "reason": "audit_from_email_not_configured"}

    clean_summary = strip_em_dashes(summary_text).strip()
    doi = normalize_doi(payload.get("doi"))
    title = strip_em_dashes(str(payload.get("title") or doi))
    journal = strip_em_dashes(str(payload.get("journal") or "your journal"))
    backlog_id = f"audit-worker-{safe_slug(doi)}"
    zenodo_url = "https://doi.org/10.5281/zenodo.25312212"

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        tf.write(clean_summary + "\n")
        summary_path = tf.name

    try:
        # First preview via author_notify.py --dry-run and pass through email-voice-gate.py --academic
        preview_cmd = [
            sys.executable,
            str(AUTHOR_NOTIFY_SCRIPT),
            "--backlog-id",
            backlog_id,
            "--doi",
            doi,
            "--to",
            ",".join(recipients),
            "--paper-title",
            title,
            "--journal",
            journal,
            "--summary-file",
            summary_path,
            "--zenodo-url",
            zenodo_url,
            "--wait-days",
            "2",
            "--dry-run",
        ]
        prev = subprocess.run(preview_cmd, capture_output=True, text=True, timeout=30, check=False)
        if prev.returncode != 0:
            return {"sent": False, "reason": "author_notify_preview_failed", "stderr": prev.stderr[:300]}

        if "\u2014" in prev.stdout:
            return {"sent": False, "reason": "em_dash_detected_in_draft"}

        if EMAIL_VOICE_GATE_SCRIPT.is_file():
            gate = subprocess.run(
                [sys.executable, str(EMAIL_VOICE_GATE_SCRIPT), "--academic"],
                input=prev.stdout,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if gate.returncode != 0:
                return {
                    "sent": False,
                    "reason": "email_voice_gate_failed",
                    "detail": (gate.stderr or gate.stdout).strip()[:300],
                }

        if dry_run:
            return {"sent": False, "dry_run": True, "voice_gate": "PASS", "recipient_count": len(recipients)}

        send_cmd = preview_cmd[:-1] + ["--from-email", from_email]
        sent = subprocess.run(send_cmd, capture_output=True, text=True, timeout=45, check=False)
        if sent.returncode != 0:
            return {"sent": False, "reason": "author_notify_send_failed", "detail": (sent.stderr or sent.stdout).strip()[:300]}
        return {"sent": True, "stdout": sent.stdout.strip()[:300]}
    finally:
        try:
            os.unlink(summary_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Stage 5: Confirmation Watcher & Claim-vs-Reality Draft Emitter
# ---------------------------------------------------------------------------


def emit_claim_vs_reality_draft(
    drafts_dir: Path,
    doi: str,
    confirmation: dict[str, Any],
    ledger_entry: dict[str, Any] | None = None,
) -> Path:
    drafts_dir.mkdir(parents=True, exist_ok=True)
    out_path = drafts_dir / f"{safe_slug(doi)}_draft.md"
    journal = (ledger_entry or {}).get("journal", "Unknown Journal")
    severity = (ledger_entry or {}).get("severity", "Major")
    finding = (ledger_entry or {}).get("short_finding", "See verified audit notes.")
    subject = strip_em_dashes(str(confirmation.get("subject", "")))
    snippet = strip_em_dashes(scrub_emails(str(confirmation.get("snippet", ""))))
    content = (
        f"# Release-Packet Draft (Review Required - Do Not Auto-Post)\n\n"
        f"- **DOI:** https://doi.org/{doi}\n"
        f"- **Journal:** {journal}\n"
        f"- **Severity (ERROR taxonomy):** {severity}\n"
        f"- **Author Reply Received (UTC):** {confirmation.get('detected_at', utc_now_iso())}\n"
        f"- **Thread Subject:** {subject}\n\n"
        f"## Claim vs. Reality\n\n"
        f"- **What the paper claimed:** *(Fill plain-English headline claim from primary source)*\n"
        f"- **What the exact recomputation showed:** {strip_em_dashes(scrub_emails(finding))}\n"
        f"- **Author response excerpt (sanitized):** {snippet}\n\n"
        f"## Approval Gate\n\n"
        f"Draft only. Run `xlint.py` and `editorial_review_gate.py`, then obtain explicit approval before posting.\n"
    )
    out_path.write_text(content, encoding="utf-8")
    return out_path


def _enqueue_confirmed_audit_draft(
    draft_path: Path,
    doi: str,
    confirmation: dict[str, Any],
    ledger_entry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run egress-gate + enqueue a verified author-confirmed audit into publish_queue."""
    entry = ledger_entry or {}
    journal = strip_em_dashes(str(entry.get("journal") or "a peer-reviewed journal")).strip()
    severity = strip_em_dashes(str(entry.get("severity") or "Major")).strip()
    finding = strip_em_dashes(scrub_emails(str(entry.get("short_finding") or ""))).strip()
    if not finding:
        finding = "exact recomputation uncovered a verifiable numerical discrepancy in the published table"
    github_url = str(
        entry.get("github_url")
        or entry.get("study_url")
        or "https://github.com/rpinho/science/blob/main/AUDIT_LEDGER.md"
    ).strip()
    zenodo_doi = str(entry.get("zenodo_doi") or "").strip()
    post1 = (
        f"Authors of a published paper in {journal} just confirmed a {severity.lower()} "
        f"numerical error we flagged on independent recomputation: {finding}."
    )
    reply_parts = [
        f"Verified paper DOI: https://doi.org/{doi}",
        f"Ledger and reproduction code: {github_url}",
    ]
    if zenodo_doi and not zenodo_doi.upper().startswith("PENDING"):
        doi_url = f"https://doi.org/{zenodo_doi}" if zenodo_doi.startswith("10.5281/") else zenodo_doi
        reply_parts.append(f"Zenodo archive: {doi_url}")
    reply1 = "\n".join(reply_parts)
    try:
        return enqueue_verified_artifact(
            packet_id=f"audit-confirmed-{safe_slug(doi)}",
            title=f"Confirmed {severity} Audit Fix ({journal}, {doi})",
            source_factory="audit_worker",
            post1_text=post1,
            reply1_text=reply1,
            artifact_path=draft_path,
            github_url=github_url,
            zenodo_doi=zenodo_doi,
            platforms=["x"],
            priority=75 if severity.lower() == "fatal" else 60,
            no_zenodo=not bool(zenodo_doi and not zenodo_doi.upper().startswith("PENDING")),
            replace=True,
        )
    except Exception as exc:
        return {"ok": False, "id": f"audit-confirmed-{safe_slug(doi)}", "errors": [f"{type(exc).__name__}: {exc}"]}


def watch_confirmations(
    state_dir: Path,
    ledger_dir: Path,
    dry_run: bool = False,
) -> dict[str, Any]:
    conf_path = state_dir / "confirmations.json"
    drafts_dir = state_dir / "drafts"
    existing: dict[str, Any] = {"updated_utc": utc_now_iso(), "confirmations": []}
    if conf_path.is_file():
        try:
            existing = json.loads(conf_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    seen_ids = {str(c.get("message_id")) for c in existing.get("confirmations", []) if isinstance(c, dict)}

    gmail_bin = shutil.which("gmail")
    if not gmail_bin:
        return {"ok": False, "new_confirmations": 0, "reason": "gmail CLI not found on PATH"}

    query = 'label:"Open Science" newer_than:2d -from:me'
    try:
        proc = subprocess.run(
            [gmail_bin, "readonly", "search", query, "--max", "25", "--json"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except Exception as exc:
        return {"ok": False, "new_confirmations": 0, "reason": f"{type(exc).__name__}: {exc}"}

    if proc.returncode != 0:
        return {
            "ok": False,
            "new_confirmations": 0,
            "reason": (proc.stderr or proc.stdout).strip()[:300],
        }

    try:
        raw = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "new_confirmations": 0, "reason": "invalid JSON from gmail readonly search"}

    messages = raw if isinstance(raw, list) else (raw.get("messages") or raw.get("results") or [])
    ledger_by_doi: dict[str, dict[str, Any]] = {}
    ledger_json = ledger_dir / "audit_ledger.json"
    if ledger_json.is_file():
        try:
            for row in json.loads(ledger_json.read_text(encoding="utf-8")).get("verified_major_plus_ledger", []):
                if isinstance(row, dict) and row.get("doi"):
                    ledger_by_doi[normalize_doi(row["doi"])] = row
        except Exception:
            pass

    new_items: list[dict[str, Any]] = []
    drafts_written: list[str] = []
    enqueued_packets: list[dict[str, Any]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        msg_id = str(msg.get("id") or msg.get("messageId") or msg.get("threadId") or "")
        if not msg_id or msg_id in seen_ids:
            continue
        sender = str(msg.get("from") or msg.get("sender") or "")
        subject = str(msg.get("subject") or "")
        snippet = str(msg.get("snippet") or msg.get("body") or "")
        combined = f"{sender} {subject} {snippet}"
        if AUTO_REPLY_RE.search(combined):
            continue
        doi_match = DOI_RE.search(f"{subject} {snippet}")
        matched_doi = normalize_doi(doi_match.group(0)) if doi_match else ""
        rec = {
            "message_id": msg_id,
            "thread_id": str(msg.get("threadId") or ""),
            "detected_at": utc_now_iso(),
            "subject": strip_em_dashes(subject)[:200],
            "snippet": strip_em_dashes(scrub_emails(snippet))[:400],
            "matched_doi": matched_doi,
        }
        new_items.append(rec)
        seen_ids.add(msg_id)
        if not dry_run and matched_doi:
            ledger_entry = ledger_by_doi.get(matched_doi)
            dp = emit_claim_vs_reality_draft(
                drafts_dir, matched_doi, rec, ledger_entry
            )
            drafts_written.append(str(dp))
            enq_res = _enqueue_confirmed_audit_draft(dp, matched_doi, rec, ledger_entry)
            enqueued_packets.append(enq_res)

    if new_items and not dry_run:
        state_dir.mkdir(parents=True, exist_ok=True)
        existing["updated_utc"] = utc_now_iso()
        existing.setdefault("confirmations", []).extend(new_items)
        tmp = conf_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, conf_path)

    return {
        "ok": True,
        "messages_scanned": len(messages),
        "new_confirmations": len(new_items),
        "drafts_written": drafts_written,
        "enqueued_packets": enqueued_packets,
        "dry_run": dry_run,
    }


# ---------------------------------------------------------------------------
# Tick Orchestration + Status
# ---------------------------------------------------------------------------


def build_status(state_dir: Path, ledger_dir: Path) -> dict[str, Any]:
    wq = WorkQueue(state_dir / "work_queue.sqlite")
    conf_path = state_dir / "confirmations.json"
    conf_count = 0
    if conf_path.is_file():
        try:
            conf_count = len(json.loads(conf_path.read_text(encoding="utf-8")).get("confirmations", []))
        except Exception:
            conf_count = 0
    drafts_dir = state_dir / "drafts"
    draft_count = len(list(drafts_dir.glob("*_draft.md"))) if drafts_dir.is_dir() else 0
    ledger_dois = load_existing_ledger_dois(ledger_dir)
    return {
        "timestamp_utc": utc_now_iso(),
        "state_dir": str(state_dir),
        "ledger_dir": str(ledger_dir),
        "ledger_doi_count": len(ledger_dois),
        "from_email_configured": bool(load_audit_from_email()),
        "queue": wq.stats(),
        "confirmations_recorded": conf_count,
        "drafts_ready": draft_count,
    }


def run_tick(args: argparse.Namespace) -> dict[str, Any]:
    state_dir = Path(args.state_dir)
    ledger_dir = resolve_ledger_dir(args.ledger_dir)
    factory101_dir = Path(args.factory101_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    wq = WorkQueue(state_dir / "work_queue.sqlite")
    worker_id = args.worker_id or f"audit-worker-{socket.gethostname()}-{os.getpid()}"

    report: dict[str, Any] = {
        "timestamp_utc": utc_now_iso(),
        "worker_id": worker_id,
        "dry_run": bool(args.dry_run),
        "stages": {},
    }

    ledger_dois = load_existing_ledger_dois(ledger_dir)

    # Stage 1: Ingest
    f101_res = ingest_factory101(wq, factory101_dir, ledger_dois, dry_run=args.dry_run)
    pmc_res = (
        {"skipped": True}
        if args.skip_pmc_shard
        else ingest_pmc_shard(wq, state_dir, ledger_dois, dry_run=args.dry_run)
    )
    report["stages"]["ingest"] = {"factory101": f101_res, "pmc_shard": pmc_res}

    # Stages 2-4: Lease -> Screen -> Dual Verify -> Ledger & Author Outreach
    processed: list[dict[str, Any]] = []
    cache_dir = state_dir / "cache"
    preflight_checked = False
    preflight_ok = False

    if not args.dry_run:
        reclaimed = wq.requeue_expired()
        report["reclaimed_expired_leases"] = reclaimed
        for _ in range(max(0, int(args.max_items))):
            item = wq.lease(worker_id, lease_seconds=1800)
            if item is None:
                break
            item_id = int(item["id"])
            payload = item["payload"]
            doi = normalize_doi(payload.get("doi"))
            item_report: dict[str, Any] = {"id": item_id, "key": item["key"], "doi": doi}
            try:
                # Stage 2: Deterministic Screen + Crossref check
                xml_path = fetch_jats_xml(doi, str(payload.get("pmcid") or ""), cache_dir)
                screen_res = (
                    run_deterministic_screen(xml_path)
                    if xml_path is not None
                    else {"ok": False, "flag_count": 0, "flags": [], "reason": "no_oa_xml"}
                )
                crossref = check_crossref_errata(doi)
                wq.heartbeat(item_id, worker_id)

                is_factory_candidate = (
                    payload.get("source") == "factory101"
                    and payload.get("severity") in ("Major", "Fatal")
                )
                has_screen_flags = int(screen_res.get("flag_count", 0)) > 0
                errata_count = int(crossref.get("errata_count", 0))

                if errata_count > 0:
                    wq.complete(
                        item_id,
                        {"outcome": "already_corrected", "crossref": crossref},
                        worker_id=worker_id,
                    )
                    item_report["outcome"] = "already_corrected"
                    processed.append(item_report)
                    continue

                if not (is_factory_candidate or has_screen_flags):
                    wq.complete(
                        item_id,
                        {"outcome": "screened_clean", "screen": screen_res},
                        worker_id=worker_id,
                    )
                    item_report["outcome"] = "screened_clean"
                    processed.append(item_report)
                    continue

                # Stage 3: Dual Cross-Lab Referee Verification
                if not preflight_checked:
                    preflight_ok = run_codex_preflight(state_dir)
                    preflight_checked = True
                verify_res = run_dual_referee(payload, screen_res, state_dir, preflight_ok)
                wq.heartbeat(item_id, worker_id)

                if not verify_res["dual_confirmed"]:
                    wq.complete(
                        item_id,
                        {"outcome": "not_dual_confirmed", "verify": verify_res},
                        worker_id=worker_id,
                    )
                    item_report["outcome"] = "not_dual_confirmed"
                    processed.append(item_report)
                    continue

                # Stage 4: Ledger Append (ZERO emails) + Polite Author Outreach
                recipients = extract_corresp_emails_from_xml(xml_path)
                c_res = (verify_res["claude"].get("result") or {})
                cvr = c_res.get("claim_vs_reality") or {}
                short_finding = (
                    payload.get("recomputed_result")
                    or cvr.get("reality")
                    or c_res.get("rationale")
                    or "Dual-refereed statistical discrepancy."
                )
                outreach_res = send_polite_author_outreach(
                    payload, recipients, str(short_finding), dry_run=False
                )
                author_status = (
                    "contacted_pending"
                    if outreach_res.get("sent")
                    else "verified_not_yet_contacted"
                )
                ledger_res = append_to_ledger(
                    ledger_dir,
                    {
                        "doi": doi,
                        "pmcid": payload.get("pmcid") or "-",
                        "journal": payload.get("journal") or "-",
                        "year": payload.get("year"),
                        "severity": verify_res["severity"],
                        "short_finding": str(short_finding),
                        "author_status": author_status,
                    },
                    dry_run=False,
                )
                wq.complete(
                    item_id,
                    {
                        "outcome": "verified_and_recorded",
                        "severity": verify_res["severity"],
                        "ledger": ledger_res,
                        "outreach": outreach_res,
                    },
                    worker_id=worker_id,
                )
                item_report["outcome"] = "verified_and_recorded"
                item_report["severity"] = verify_res["severity"]
                processed.append(item_report)
            except Exception as exc:
                wq.fail(item_id, f"{type(exc).__name__}: {exc}", retry=True, worker_id=worker_id)
                item_report["outcome"] = "failed_requeued"
                item_report["error"] = f"{type(exc).__name__}: {exc}"
                processed.append(item_report)
    else:
        report["note"] = "dry_run: skipped leasing, CLI refereeing, ledger writes, and email sends"

    report["stages"]["process"] = processed

    # Stage 5: Confirmation Watcher & Draft Bundle
    if args.skip_gmail:
        report["stages"]["confirmations"] = {"skipped": True}
    else:
        report["stages"]["confirmations"] = watch_confirmations(
            state_dir, ledger_dir, dry_run=args.dry_run
        )

    report["queue_stats"] = wq.stats()
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="24/7 Autonomous Literature-Audit Worker")
    ap.add_argument("--once", action="store_true", help="Run one 5-stage audit tick and exit")
    ap.add_argument("--status", action="store_true", help="Print JSON status summary and exit")
    ap.add_argument("--dry-run", action="store_true", help="Preview tick without mutating external state")
    ap.add_argument(
        "--enqueue-from-factory101",
        action="store_true",
        help="Ingest verified Major/Fatal findings from Factory 101 runs and exit",
    )
    ap.add_argument("--max-items", type=int, default=3, help="Max queued items to process per tick")
    ap.add_argument("--skip-pmc-shard", action="store_true", help="Skip EuropePMC OA shard rotation")
    ap.add_argument("--skip-gmail", action="store_true", help="Skip Gmail confirmation watcher")
    ap.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR), help="Worker state directory")
    ap.add_argument("--ledger-dir", default="", help="Override public science ledger directory")
    ap.add_argument(
        "--factory101-dir",
        default=str(DEFAULT_FACTORY101_DIR),
        help="Factory 101 runs directory",
    )
    ap.add_argument("--worker-id", default="", help="Explicit worker ID")
    args = ap.parse_args(argv)

    state_dir = Path(args.state_dir)
    ledger_dir = resolve_ledger_dir(args.ledger_dir or None)

    if args.status:
        print(json.dumps(build_status(state_dir, ledger_dir), indent=2))
        return 0

    if args.enqueue_from_factory101:
        state_dir.mkdir(parents=True, exist_ok=True)
        wq = WorkQueue(state_dir / "work_queue.sqlite")
        ledger_dois = load_existing_ledger_dois(ledger_dir)
        res = ingest_factory101(wq, Path(args.factory101_dir), ledger_dois, dry_run=args.dry_run)
        print(json.dumps({"factory101_ingest": res, "queue_stats": wq.stats()}, indent=2))
        return 0

    if not args.once and not args.dry_run:
        ap.print_help()
        return 0

    # Non-blocking file lock so overlapping launchd invocations never collide
    state_dir.mkdir(parents=True, exist_ok=True)
    lock_path = state_dir / "worker.lock"
    with lock_path.open("a+", encoding="utf-8") as lf:
        try:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({"status": "skipped_locked", "lock_file": str(lock_path)}))
            return 0
        try:
            report = run_tick(args)
            print(json.dumps(report, indent=2))
            return 0
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


if __name__ == "__main__":
    raise SystemExit(main())
