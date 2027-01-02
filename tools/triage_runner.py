#!/usr/bin/env python3
"""Multi-Account Ideas Factory Triage Runner (pure Python stdlib, $0 only).

Replaces the legacy bookmark-count-only `ideas-runner` with a canonical 3-stage
deterministic triage pipeline:
  1. `ingest`       — Scans configured X accounts' local bookmark/feed JSONs,
                      research-harness `IDEAS.jsonl` lanes, `state/ideas_backlog.json`
                      (or `IDEAS_BACKLOG.md`), and `state/moonshots_backlog.json`
                      (or `MOONSHOTS.md`).
  2. `rank`         — Deterministically scores every candidate on Crispness /
                      Falsifiability (primary open dataset, deterministic verifier,
                      bounded runtime), TAM / Virality, and Novelty, separating
                      `crisp_autonomous` from `fuzzy_human_needed`.
  3. `select-pilot` — Promotes top N (default 2) `crisp_autonomous` candidates into
                      `~/.local/state/triage-runner/pilot_queue.json`, writes a
                      markdown summary report, optionally enqueues literature-audit
                      pilots into `work_queue.sqlite` if present, and optionally
                      syncs `rstate.py sync`.
  4. `run`          — Runs `ingest` -> `rank` -> `select-pilot` end-to-end.

Zero private handles, emails, or machine-specific paths are hardcoded here.
Per-machine account sources are configured via `~/.config/rstack/triage_accounts.json`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

DEFAULT_REPO_ROOT = Path(
    os.environ.get("RSTACK_ROOT", Path(__file__).resolve().parent.parent)
)
DEFAULT_STATE_DIR = Path(
    os.environ.get(
        "TRIAGE_STATE_DIR", Path.home() / ".local" / "state" / "triage-runner"
    )
)
DEFAULT_ACCOUNTS_CONFIG = Path(
    os.environ.get(
        "TRIAGE_ACCOUNTS_CONFIG",
        Path.home() / ".config" / "rstack" / "triage_accounts.json",
    )
)
DEFAULT_LANES_DIR = Path(
    os.environ.get(
        "RSTACK_LANES_DIR",
        Path.home() / ".local" / "share" / "research-harness" / "lanes",
    )
)
DEFAULT_WORK_QUEUE = Path(
    os.environ.get(
        "TRIAGE_WORK_QUEUE",
        Path.home() / ".local" / "state" / "triage-runner" / "work_queue.sqlite",
    )
)

RETIRED_LANES: Set[str] = {"lean-golf"}
DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\b")

DEFAULT_BOOKMARKS_DIR = os.environ.get(
    "TRIAGE_BOOKMARKS_DIR", "~/.local/share/rstack/bookmarks"
)

# Default account configuration used when ~/.config/rstack/triage_accounts.json
# does not exist. Generic labels & paths only — no private handles or paths.
DEFAULT_ACCOUNTS_SCHEMA: Dict[str, Any] = {
    "accounts": [
        {
            "name": "primary",
            "kind": "bookmarks",
            "path": DEFAULT_BOOKMARKS_DIR,
            "file_glob": "*.json",
            "exclude_substring": "-sci-",
        },
        {
            "name": "science",
            "kind": "bookmarks",
            "path": DEFAULT_BOOKMARKS_DIR,
            "file_glob": "*-sci-*.json",
            "exclude_substring": "",
        },
    ]
}

# Deterministic keyword rubrics for Crispness / Falsifiability (Anthropic 78% vs 14%).
PRIMARY_DATASET_PATTERNS: Tuple[str, ...] = (
    r"\bcdc\b",
    r"\bclinicaltrials\.gov\b",
    r"\bpubmed\b",
    r"\beurope\s*pmc\b",
    r"\barxiv\b",
    r"\bgaia(?:\s+dr\d)?\b",
    r"\btess\b",
    r"\bligo\b",
    r"\bnasa\b",
    r"\broman\b",
    r"\bnoaa\b",
    r"\bntsb\b",
    r"\blroc\b",
    r"\bneowise\b",
    r"\bapogee\b",
    r"\bpdb\b",
    r"\bafdb\b",
    r"\bchembl\b",
    r"\bmura\b",
    r"\bfracatlas\b",
    r"\bfcc\b",
    r"\bsec\s+filings?\b",
    r"\boperator\s+filings?\b",
    r"\bxml\b",
    r"\bfits\b",
    r"\bcsv\b",
    r"\bdataset(?:s)?\b",
    r"\blife[\s-]table(?:s)?\b",
    r"\bsupplementary\b",
    r"\bsource[\s-]data\b",
    r"\brct(?:s)?\b",
    r"\bconsort\b",
    r"\bregistry\b",
    r"\bsimulator\b",
    r"\bmarkov\b",
    r"\brubinstein\b",
    r"\bclohessy[\s-]wiltshire\b",
    r"\bfem\b",
    r"\bephemeris\b",
    r"\bx[\s-]ray(?:s)?\b",
    r"\bradiograph(?:s)?\b",
    r"\bgithub\.com/\S+",
    r"\bhuggingface\.co/\S+",
    r"\bzenodo\.org/\S+",
    r"\bopen[\s-]access\b",
    r"\bpublic\s+(?:data|archive|imaging|trials?|filings?|records?|catalog)\b",
    r"\bfft\b",
    r"\bgemm\b",
    r"\bopenblas\b",
    r"\bknapsack\b",
    r"\bgraph[\s-]coloring\b",
    r"\bm/m/c\b",
    r"\bkelly\s+criterion\b",
    r"\bbanister\b",
    r"\bborbely\b",
    r"\bsperner\b",
    r"\brankine\b",
    r"\badvection[\s-]diffusion\b",
    r"\blifting[\s-]line\b",
    r"\bastm\b",
    r"\blogbook\b",
    r"\bpreprint(?:s)?\b",
    r"\bhuman\s+trials?\b",
    r"\bmain[\s-]belt\b",
    r"\bfast\s+repeater\b",
    r"\brosetta\b",
)

DETERMINISTIC_VERIFIER_PATTERNS: Tuple[str, ...] = (
    r"\baudit\b",
    r"\bverif(?:y|ication|ier|ied)\b",
    r"\bcounterfactual(?:s)?\b",
    r"\bmonte\s+carlo\b",
    r"\bbootstrap\b",
    r"\bbenchmark\b",
    r"\b-bench\b",
    r"\bsensitivity\b",
    r"\bspecificity\b",
    r"\bdelta[\s-]v\b",
    r"\bconservation\b",
    r"\breproduc(?:e|ible|ibility)\b",
    r"\bforensic(?:s)?\b",
    r"\bscanner\b",
    r"\bcalibrat(?:e|ion|ing)\b",
    r"\bblind(?:ed)?\b",
    r"\bexact\b",
    r"\bcertificate(?:s)?\b",
    r"\bsolver(?:s)?\b",
    r"\bkernel(?:s)?\b",
    r"\bspeedup(?:s)?\b",
    r"\bgame\s+theory\b",
    r"\bstress\s+test\b",
    r"\bfingerprint(?:ing|s)?\b",
    r"\bp[\s-]value(?:s)?\b",
    r"\boutlier(?:s)?\b",
    r"\brefit\b",
    r"\blinkage\b",
    r"\bdropout(?:s)?\b",
    r"\bescalation\b",
    r"\bthermodynamics\b",
    r"\bequilibrium\b",
    r"\baerodynamic(?:s)?\b",
    r"\bshift[\s-]and[\s-]stack\b",
    r"\bnufft\b",
    r"\bperiodicity\b",
    r"\bground[\s-]truth\b",
    r"\bheld[\s-]out\b",
    r"\bscore(?:d|s)?\b",
    r"\bphysics\b",
    r"\bconstant(?:s)?\b",
    r"\bbound(?:s)?\b",
    r"\bproof\b",
    r"\bconjecture\b",
    r"\bclosed[\s-]loop\b",
    r"\bprecision\b",
    r"\brecall\b",
    r"\berror\s+rate\b",
)

NON_RESEARCH_OR_UNSAFE_PATTERNS: Tuple[str, ...] = (
    r"\bdox(?:x|ing)?\b",
    r"\bvigilantism\b",
    r"\bbetting\s+pool\b",
    r"\badvocating\s+for\s+(?:violence|fear)\b",
    r"\bviolent\s+criminals\b",
    r"\bprice\s+target\b",
    r"\bmeme\s*coin\b",
    r"\bsignal\s+group\b",
    r"\bairdrop\b",
    r"\bvoting\s+doesn't\b",
    r"\bpolitical\s+party\b",
)

UNBOUNDED_OR_BLOCKED_PATTERNS: Tuple[str, ...] = (
    r"\bwet\s+lab\b",
    r"\btelescope\s+time\b",
    r"\bneeds\s+human\b",
    r"\bsocial\s+embargo\b",
    r"\bblocked_needs_breakthrough\b",
    r"\bblocked_data_resolution\b",
    r"\b1000\s+gpu\b",
    r"\bclinical\s+trial\s+recruitment\b",
)

LITERATURE_AUDIT_PATTERNS: Tuple[str, ...] = (
    r"\bclinical\s+trial(?:s)?\b",
    r"\brct(?:s)?\b",
    r"\bconsort\b",
    r"\bpubmed\b",
    r"\beurope\s*pmc\b",
    r"\bghost[\s-]trial\b",
    r"\bsupplementary\s+source[\s-]data\b",
    r"\bpreprint\s+audit\b",
    r"\bpaper\s+audit\b",
    r"\bmedical\s+journal(?:s)?\b",
    r"\bopen-science-audits\b",
    r"\bforensic\s+scanner\b",
    r"\bliterature\s+audit\b",
    r"\boutcome[\s-]switching\b",
    r"\bretraction(?:s)?\b",
    r"\bpubpeer\b",
)


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _iso_now() -> str:
    return _utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return round(max(lo, min(hi, float(val))), 2)


def _slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].strip("-") or "idea"


def _stable_id(prefix: str, key: str) -> str:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


def _parse_iso_datetime(raw: Any) -> Optional[dt.datetime]:
    if not isinstance(raw, str) or not raw.strip():
        return None
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        m = DATE_PREFIX_RE.match(s)
        if m:
            try:
                return dt.datetime.strptime(m.group(1), "%Y-%m-%d").replace(
                    tzinfo=dt.timezone.utc
                )
            except ValueError:
                return None
        return None


def _file_is_within_days(path: Path, cutoff: dt.datetime) -> bool:
    m = DATE_PREFIX_RE.match(path.name)
    if m:
        try:
            file_dt = dt.datetime.strptime(m.group(1), "%Y-%m-%d").replace(
                tzinfo=dt.timezone.utc
            )
            # Give a 1-day buffer for timezone offsets on date-stamped filenames.
            return file_dt >= (cutoff - dt.timedelta(days=1))
        except ValueError:
            pass
    try:
        mtime = dt.datetime.fromtimestamp(path.stat().st_mtime, tz=dt.timezone.utc)
        return mtime >= cutoff
    except OSError:
        return False


def load_accounts_config(config_path: Optional[Path]) -> List[Dict[str, Any]]:
    """Load account source configs from JSON or return generic defaults."""
    if config_path and config_path.exists():
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
            accounts = data.get("accounts") if isinstance(data, dict) else data
            if isinstance(accounts, list) and accounts:
                return [a for a in accounts if isinstance(a, dict)]
        except (OSError, json.JSONDecodeError):
            pass
    return list(DEFAULT_ACCOUNTS_SCHEMA["accounts"])


def _extract_tweets_from_file(path: Path) -> List[Dict[str, Any]]:
    """Read tweet dicts from X API v2 JSON, JSON array, or JSONL file."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return []
    raw_stripped = raw.strip()
    if not raw_stripped:
        return []
    if path.suffix.lower() == ".jsonl":
        out: List[Dict[str, Any]] = []
        for line in raw_stripped.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    out.append(obj)
            except json.JSONDecodeError:
                continue
        return out
    try:
        obj = json.loads(raw_stripped)
    except json.JSONDecodeError:
        return []
    if isinstance(obj, dict):
        if isinstance(obj.get("data"), list):
            return [t for t in obj["data"] if isinstance(t, dict)]
        if isinstance(obj.get("tweets"), list):
            return [t for t in obj["tweets"] if isinstance(t, dict)]
        if isinstance(obj.get("items"), list):
            return [t for t in obj["items"] if isinstance(t, dict)]
        if "text" in obj or "note_tweet" in obj:
            return [obj]
    elif isinstance(obj, list):
        return [t for t in obj if isinstance(t, dict)]
    return []


def ingest_bookmarks(
    accounts: Sequence[Dict[str, Any]],
    days: int = 30,
    now: Optional[dt.datetime] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Scan local bookmark/feed sources for all configured accounts."""
    now = now or _utc_now()
    cutoff = now - dt.timedelta(days=days)
    by_tweet_id: Dict[str, Dict[str, Any]] = {}
    account_stats: Dict[str, Dict[str, int]] = {}

    for acct in accounts:
        acct_name = str(acct.get("name") or "account")
        acct_path = Path(str(acct.get("path") or "")).expanduser()
        file_glob = str(acct.get("file_glob") or "*.json")
        exclude_sub = str(acct.get("exclude_substring") or "")
        acct_days = int(acct.get("max_age_days") or days)
        acct_cutoff = now - dt.timedelta(days=acct_days)
        stats = {"files_scanned": 0, "tweets_seen": 0, "unique_added": 0}
        account_stats[acct_name] = stats

        if not acct_path.exists():
            continue

        candidate_files: List[Path] = []
        if acct_path.is_file():
            candidate_files = [acct_path]
        else:
            for p in sorted(acct_path.glob(file_glob)):
                if not p.is_file():
                    continue
                if exclude_sub and exclude_sub in p.name:
                    continue
                if not _file_is_within_days(p, acct_cutoff):
                    continue
                candidate_files.append(p)

        for fpath in candidate_files:
            stats["files_scanned"] += 1
            tweets = _extract_tweets_from_file(fpath)
            for tw in tweets:
                stats["tweets_seen"] += 1
                note = tw.get("note_tweet")
                text = ""
                if isinstance(note, dict) and isinstance(note.get("text"), str):
                    text = note["text"].strip()
                if not text and isinstance(tw.get("text"), str):
                    text = tw["text"].strip()
                if not text:
                    continue

                created_dt = _parse_iso_datetime(tw.get("created_at"))
                if created_dt and created_dt < cutoff - dt.timedelta(days=60):
                    # Very old bookmarked tweets can still be relevant if recently bookmarked,
                    # so we keep them if the bookmark batch file itself is recent.
                    pass

                tw_id = str(tw.get("id") or _stable_id("tw", text[:160]))
                source_acct = str(tw.get("_source_account") or acct_name)
                metrics = tw.get("public_metrics")
                if not isinstance(metrics, dict):
                    metrics = {}

                urls: List[str] = []
                entities = tw.get("entities")
                if isinstance(entities, dict) and isinstance(entities.get("urls"), list):
                    for u in entities["urls"]:
                        if isinstance(u, dict):
                            exp = u.get("expanded_url") or u.get("url")
                            if isinstance(exp, str) and exp:
                                urls.append(exp)

                if tw_id in by_tweet_id:
                    existing = by_tweet_id[tw_id]
                    if source_acct not in existing["accounts"]:
                        existing["accounts"].append(source_acct)
                    if acct_name not in existing["account_slots"]:
                        existing["account_slots"].append(acct_name)
                    for u in urls:
                        if u not in existing["urls"]:
                            existing["urls"].append(u)
                    continue

                first_line = text.splitlines()[0].strip()
                title = (
                    first_line[:110] + ("..." if len(first_line) > 110 else "")
                )
                by_tweet_id[tw_id] = {
                    "id": f"x-bm-{tw_id}",
                    "title": title,
                    "hook": text[:600],
                    "source_type": "x_bookmark",
                    "source_ref": fpath.name,
                    "accounts": [source_acct],
                    "account_slots": [acct_name],
                    "pillar": "x-bookmark",
                    "hub_repo": "",
                    "status": "UNSTARTED",
                    "effort": "Med",
                    "created_at": tw.get("created_at") or "",
                    "urls": urls,
                    "metrics": {
                        "likes": int(metrics.get("like_count") or 0),
                        "retweets": int(metrics.get("retweet_count") or 0),
                        "bookmarks": int(metrics.get("bookmark_count") or 0),
                        "impressions": int(metrics.get("impression_count") or 0),
                        "replies": int(metrics.get("reply_count") or 0),
                    },
                    "social_hold": False,
                    "data_tags": [],
                }
                stats["unique_added"] += 1

    return list(by_tweet_id.values()), account_stats


def _parse_ideas_backlog_md(md_path: Path) -> List[Dict[str, Any]]:
    """Fallback parser for state/IDEAS_BACKLOG.md markdown tables."""
    if not md_path.exists():
        return []
    items: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        # Section 1 table has 11 columns: Rank, X, IG/TT, RG Fit, TAM, Effort, Pillar, Status, Hub, ID, Title
        if len(cells) == 11 and cells[0].isdigit():
            item_id = cells[9].strip("`")
            if not item_id or item_id in seen:
                continue
            seen.add(item_id)

            def _num(s: str, default: float = 0.0) -> float:
                cleaned = re.sub(r"[^0-9.]", "", s)
                try:
                    return float(cleaned) if cleaned else default
                except ValueError:
                    return default

            items.append(
                {
                    "id": item_id,
                    "title": cells[10],
                    "hook": "",
                    "source_type": "ideas_backlog",
                    "source_ref": "IDEAS_BACKLOG.md",
                    "accounts": [],
                    "account_slots": [],
                    "pillar": cells[6].strip("`"),
                    "hub_repo": cells[8].strip("`"),
                    "status": cells[7].strip("`"),
                    "effort": cells[5].strip("`") or "Med",
                    "x_score": _num(cells[1]),
                    "ig_tiktok_score": _num(cells[2]),
                    "tam": _num(cells[4]),
                    "created_at": "",
                    "urls": [],
                    "metrics": {},
                    "social_hold": "SOCIAL EMBARGO" in cells[10].upper(),
                    "data_tags": [],
                }
            )
    return items


def ingest_ideas_backlog(repo_root: Path) -> List[Dict[str, Any]]:
    """Ingest structured ideas from state/ideas_backlog.json + state/IDEAS_BACKLOG.md."""
    state_dir = repo_root / "state"
    json_path = state_dir / "ideas_backlog.json"
    md_path = state_dir / "IDEAS_BACKLOG.md"
    by_id: Dict[str, Dict[str, Any]] = {}

    if json_path.exists():
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            raw_items = data.get("items", []) if isinstance(data, dict) else []
            for it in raw_items:
                if not isinstance(it, dict) or not it.get("id"):
                    continue
                item_id = str(it["id"])
                hook = str(it.get("hook") or "")
                title = str(it.get("title") or item_id)
                social_hold = bool(
                    it.get("social_hold")
                    or "SOCIAL EMBARGO" in hook.upper()
                    or "SOCIAL HOLD" in hook.upper()
                )
                by_id[item_id] = {
                    "id": item_id,
                    "title": title,
                    "hook": hook,
                    "source_type": "ideas_backlog",
                    "source_ref": "ideas_backlog.json",
                    "accounts": [],
                    "account_slots": [],
                    "pillar": str(it.get("pillar") or it.get("genre") or ""),
                    "hub_repo": str(it.get("hub_repo") or ""),
                    "status": str(it.get("status") or "UNSTARTED"),
                    "effort": str(it.get("effort") or "Med"),
                    "x_score": it.get("x_score"),
                    "ig_tiktok_score": it.get("ig_tiktok_score"),
                    "tam": it.get("tam"),
                    "created_at": str(it.get("created_at") or ""),
                    "urls": [],
                    "metrics": {},
                    "social_hold": social_hold,
                    "data_tags": [],
                }
        except (OSError, json.JSONDecodeError):
            pass

    for md_item in _parse_ideas_backlog_md(md_path):
        if md_item["id"] not in by_id:
            by_id[md_item["id"]] = md_item

    return list(by_id.values())


def ingest_moonshots(repo_root: Path) -> List[Dict[str, Any]]:
    """Ingest moonshots and their concrete next_angles from state/moonshots/MOONSHOTS.json (or legacy moonshots_backlog.json / MOONSHOTS.md)."""
    state_dir = repo_root / "state"
    canonical_json = state_dir / "moonshots" / "MOONSHOTS.json"
    json_path = canonical_json if canonical_json.exists() else (state_dir / "moonshots_backlog.json")
    canonical_md = state_dir / "moonshots" / "MOONSHOTS.md"
    md_path = canonical_md if canonical_md.exists() else (state_dir / "MOONSHOTS.md")
    out: List[Dict[str, Any]] = []

    if json_path.exists():
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            moonshots = data.get("moonshots", []) if isinstance(data, dict) else []
            for ms in moonshots:
                if not isinstance(ms, dict) or not ms.get("id"):
                    continue
                ms_id = str(ms["id"])
                status = str(ms.get("status") or "BLOCKED")
                social_hold = bool(ms.get("social_hold"))
                why_blocked = str(ms.get("why_blocked") or "")
                out.append(
                    {
                        "id": ms_id,
                        "title": str(ms.get("title") or ms_id),
                        "hook": why_blocked,
                        "source_type": "moonshots",
                        "source_ref": "moonshots_backlog.json",
                        "accounts": [],
                        "account_slots": [],
                        "pillar": str(ms.get("domain") or "moonshot"),
                        "hub_repo": str(ms.get("hub_repo") or ""),
                        "status": status,
                        "effort": "High",
                        "created_at": "",
                        "urls": [],
                        "metrics": {},
                        "social_hold": social_hold,
                        "data_tags": [],
                    }
                )
                for idx, angle in enumerate(ms.get("next_angles") or [], 1):
                    if not isinstance(angle, str) or not angle.strip():
                        continue
                    out.append(
                        {
                            "id": f"{ms_id}-angle-{idx}",
                            "title": angle.strip()[:120],
                            "hook": f"From {ms.get('title')}: {angle.strip()}",
                            "source_type": "moonshot_angle",
                            "source_ref": "moonshots_backlog.json",
                            "accounts": [],
                            "account_slots": [],
                            "pillar": str(ms.get("domain") or "moonshot"),
                            "hub_repo": str(ms.get("hub_repo") or ""),
                            "status": status,
                            "effort": "Med" if status in ("QUEUED_UPGRADE", "ACTIVE_HIGH_IMPACT") else "High",
                            "created_at": "",
                            "urls": [],
                            "metrics": {},
                            "social_hold": social_hold,
                            "data_tags": [],
                        }
                    )
            return out
        except (OSError, json.JSONDecodeError):
            pass

    if md_path.exists():
        pat = re.compile(r"^\d+\.\s+\*\*(.+?):\*\*\s+`([^`]+)`\s*(?:—|--|-)\s*(.+)$")
        for idx, line in enumerate(md_path.read_text(encoding="utf-8").splitlines(), 1):
            m = pat.match(line.strip())
            if not m:
                continue
            title, status, desc = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
            out.append(
                {
                    "id": f"moonshot-{idx}-{_slugify(title, 32)}",
                    "title": title,
                    "hook": desc,
                    "source_type": "moonshots",
                    "source_ref": "MOONSHOTS.md",
                    "accounts": [],
                    "account_slots": [],
                    "pillar": "moonshot",
                    "hub_repo": "",
                    "status": status,
                    "effort": "High",
                    "created_at": "",
                    "urls": [],
                    "metrics": {},
                    "social_hold": "social hold" in title.lower(),
                    "data_tags": [],
                }
            )
    return out


def ingest_ideas_loop_lanes(
    lanes_dir: Path,
    days: int = 30,
    now: Optional[dt.datetime] = None,
) -> List[Dict[str, Any]]:
    """Ingest open ideas from research-harness `*/IDEAS.jsonl` ledgers."""
    if not lanes_dir.exists():
        return []
    now = now or _utc_now()
    cutoff = now - dt.timedelta(days=days)
    out: List[Dict[str, Any]] = []

    for ledger in sorted(lanes_dir.glob("*/IDEAS.jsonl")):
        lane_dir = ledger.parent
        lane = lane_dir.name
        if lane_dir.is_symlink() or "." in lane or lane in RETIRED_LANES:
            continue
        merged: Dict[str, Dict[str, Any]] = {}
        try:
            lines = ledger.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(row, dict) or not row.get("id"):
                continue
            rid = str(row["id"])
            if rid not in merged:
                merged[rid] = dict(row)
            else:
                created_orig = merged[rid].get("created")
                merged[rid].update(row)
                if created_orig:
                    merged[rid]["created"] = created_orig

        for rid, idea in merged.items():
            created_dt = _parse_iso_datetime(idea.get("created"))
            if created_dt and created_dt < cutoff:
                continue
            status = str(idea.get("status") or "new").strip()
            claim = str(idea.get("claim") or "").strip()
            test_plan = str(idea.get("test") or "").strip()
            bar = str(idea.get("bar") or "").strip()
            if not claim:
                continue
            hook_parts = [p for p in (claim, test_plan, bar) if p]
            data_tags = idea.get("data_tags")
            if not isinstance(data_tags, list):
                data_tags = []
            out.append(
                {
                    "id": f"lane-{lane}-{rid[:12]}",
                    "title": f"[{lane}] {claim[:100]}",
                    "hook": " | ".join(hook_parts)[:600],
                    "source_type": "ideas_loop_lane",
                    "source_ref": f"{lane}/IDEAS.jsonl",
                    "accounts": [],
                    "account_slots": [],
                    "pillar": lane,
                    "hub_repo": "",
                    "status": "UNSTARTED" if status.lower() == "new" else status.upper(),
                    "effort": "Med",
                    "created_at": str(idea.get("created") or ""),
                    "urls": [idea["source_url"]] if idea.get("source_url") else [],
                    "metrics": {},
                    "social_hold": False,
                    "data_tags": [str(t) for t in data_tags],
                }
            )
    return out


def run_ingest(
    repo_root: Path,
    accounts_config: Optional[Path],
    lanes_dir: Path,
    days: int = 30,
    now: Optional[dt.datetime] = None,
) -> Dict[str, Any]:
    """Ingest candidates from all sources and deduplicate cleanly."""
    accounts = load_accounts_config(accounts_config)
    bm_items, account_stats = ingest_bookmarks(accounts, days=days, now=now)
    backlog_items = ingest_ideas_backlog(repo_root)
    moonshot_items = ingest_moonshots(repo_root)
    lane_items = ingest_ideas_loop_lanes(lanes_dir, days=days, now=now)

    all_items: List[Dict[str, Any]] = []
    seen_ids: Set[str] = set()
    for bucket in (backlog_items, bm_items, lane_items, moonshot_items):
        for item in bucket:
            cid = str(item["id"])
            if cid in seen_ids:
                continue
            seen_ids.add(cid)
            all_items.append(item)

    return {
        "schema_version": 1,
        "generated_at": _iso_now(),
        "days_window": days,
        "counts": {
            "total": len(all_items),
            "ideas_backlog": len(backlog_items),
            "x_bookmarks": len(bm_items),
            "ideas_loop_lanes": len(lane_items),
            "moonshots": len(moonshot_items),
        },
        "bookmark_accounts": account_stats,
        "candidates": all_items,
    }


def _count_pattern_hits(text: str, patterns: Sequence[str]) -> List[str]:
    hits: List[str] = []
    for pat in patterns:
        if re.search(pat, text, flags=re.IGNORECASE):
            hits.append(pat)
    return hits


def _estimate_tam_score(item: Dict[str, Any], hay: str) -> float:
    """Compute deterministic TAM / Virality score (0-100)."""
    tam = item.get("tam")
    x_score = item.get("x_score")
    ig_score = item.get("ig_tiktok_score")
    if isinstance(tam, (int, float)) and isinstance(x_score, (int, float)):
        ig_val = float(ig_score) if isinstance(ig_score, (int, float)) else float(x_score)
        return _clamp(0.50 * float(tam) + 0.35 * float(x_score) + 0.15 * ig_val)

    # Fallback topic priors calibrated to open-science / benchmark engagement.
    if re.search(r"\b(cancer|clinical|trial|rct|rcts|medical|x-ray|radiology|mortality|cdc|longevity|oncology)\b", hay):
        base = 86.0
    elif re.search(r"\b(fraud|forensic|audit|retract|pubpeer|supplementary|preprint|error)\b", hay):
        base = 84.0
    elif re.search(r"\b(bench|benchmark|llm|gpt|claude|gemini|grok|leaderboard|ai)\b", hay):
        base = 83.0
    elif re.search(r"\b(nasa|roman|gaia|tess|spacex|lunar|orbit|asteroid|frb|space|astronomy)\b", hay):
        base = 79.0
    elif re.search(r"\b(ocean|shipwreck|bermuda|quake|geoglyph|earth|history)\b", hay):
        base = 76.0
    elif re.search(r"\b(tao|erdos|talagrand|conjecture|theorem|constant|math|optimization)\b", hay):
        base = 72.0
    else:
        base = 64.0

    metrics = item.get("metrics") if isinstance(item.get("metrics"), dict) else {}
    likes = int(metrics.get("likes") or 0)
    bms = int(metrics.get("bookmarks") or 0)
    rts = int(metrics.get("retweets") or 0)
    engagement = likes + 4 * bms + 2 * rts
    if engagement > 0:
        base += min(14.0, 3.0 * math.log10(1.0 + engagement))
    if len(item.get("accounts") or []) >= 2:
        base += 6.0
    return _clamp(base)


def _estimate_novelty_score(
    item: Dict[str, Any], now: Optional[dt.datetime] = None
) -> float:
    """Compute deterministic Novelty score (0-100)."""
    now = now or _utc_now()
    status = str(item.get("status") or "UNSTARTED").upper()
    if status in ("UNSTARTED", "NEW"):
        base = 85.0
    elif status in ("QUEUED_UPGRADE", "ACTIVE_HIGH_IMPACT", "ACTIVE_RECURRING"):
        base = 76.0
    elif status in ("PILOTED", "HARDEN_TO_V2", "IN_PROGRESS", "TESTING"):
        base = 55.0
    elif status.startswith("BLOCKED"):
        base = 45.0
    elif status in ("CLOSED", "SHIPPED", "PUBLISHED", "RETIRED"):
        base = 10.0
    else:
        base = 70.0

    created_dt = _parse_iso_datetime(item.get("created_at"))
    if created_dt:
        age_days = max(0.0, (now - created_dt).total_seconds() / 86400.0)
        if age_days <= 7:
            base += 8.0
        elif age_days <= 14:
            base += 4.0

    if len(item.get("accounts") or []) >= 2:
        base += 5.0
    return _clamp(base)


def is_literature_audit(item: Dict[str, Any]) -> bool:
    """Return True if candidate is a literature/clinical-trial/paper audit suitable for work_queue."""
    hay = " ".join(
        str(item.get(k) or "")
        for k in ("id", "title", "hook", "pillar", "hub_repo")
    ).lower()
    if str(item.get("pillar") or "").lower() == "open-science-audits":
        return True
    return bool(_count_pattern_hits(hay, LITERATURE_AUDIT_PATTERNS))


def score_candidate(
    item: Dict[str, Any], now: Optional[dt.datetime] = None
) -> Dict[str, Any]:
    """Deterministically score a single candidate on Crispness, TAM, and Novelty."""
    title = str(item.get("title") or "")
    hook = str(item.get("hook") or "")
    pillar = str(item.get("pillar") or "")
    urls_str = " ".join(str(u) for u in (item.get("urls") or []))
    hay = f"{title} {hook} {pillar} {urls_str}".lower()

    status = str(item.get("status") or "UNSTARTED").upper()
    effort = str(item.get("effort") or "Med").strip().lower()
    social_hold = bool(item.get("social_hold"))
    data_tags = [str(t).lower() for t in (item.get("data_tags") or [])]

    data_hits = _count_pattern_hits(hay, PRIMARY_DATASET_PATTERNS)
    verifier_hits = _count_pattern_hits(hay, DETERMINISTIC_VERIFIER_PATTERNS)
    unsafe_hits = _count_pattern_hits(hay, NON_RESEARCH_OR_UNSAFE_PATTERNS)
    unbounded_hits = _count_pattern_hits(hay, UNBOUNDED_OR_BLOCKED_PATTERNS)

    has_primary_data = len(data_hits) >= 1
    has_deterministic_verifier = len(verifier_hits) >= 1

    data_pts = 35.0 if len(data_hits) >= 2 else (26.0 if len(data_hits) == 1 else 0.0)
    verifier_pts = (
        35.0 if len(verifier_hits) >= 2 else (26.0 if len(verifier_hits) == 1 else 0.0)
    )

    fuzzy_reasons: List[str] = []
    bounded_runtime = True

    if effort == "low":
        runtime_pts = 30.0
    elif effort == "med":
        runtime_pts = 22.0
    elif effort == "high":
        runtime_pts = 10.0
        bounded_runtime = False
        fuzzy_reasons.append("high_effort_or_unbounded")
    else:
        runtime_pts = 18.0

    if status.startswith("BLOCKED") or status in ("CLOSED", "SHIPPED", "PUBLISHED", "RETIRED"):
        bounded_runtime = False
        runtime_pts = 0.0
        fuzzy_reasons.append(f"status_{status.lower()}")
    elif status in ("PILOTED", "IN_PROGRESS", "HARDEN_TO_V2", "TESTING"):
        fuzzy_reasons.append(f"already_{status.lower()}")

    if social_hold:
        bounded_runtime = False
        fuzzy_reasons.append("social_hold")

    if "private" in data_tags:
        bounded_runtime = False
        fuzzy_reasons.append("private_data_tag")

    if unbounded_hits:
        bounded_runtime = False
        runtime_pts = min(runtime_pts, 5.0)
        fuzzy_reasons.append("unbounded_or_blocked_scope")

    if unsafe_hits:
        fuzzy_reasons.append("non_research_or_unsafe")

    if not has_primary_data:
        fuzzy_reasons.append("missing_primary_dataset")
    if not has_deterministic_verifier:
        fuzzy_reasons.append("missing_deterministic_verifier")

    # Short raw bookmark without concrete URL or dataset is too fuzzy for autonomous pilot.
    if item.get("source_type") == "x_bookmark" and len(hook.strip()) < 50 and not data_hits:
        fuzzy_reasons.append("too_short_bookmark")

    crispness_raw = data_pts + verifier_pts + runtime_pts
    if unsafe_hits:
        crispness_raw = min(crispness_raw, 15.0)
    crispness_score = _clamp(crispness_raw)

    tam_score = _estimate_tam_score(item, hay)
    novelty_score = _estimate_novelty_score(item, now=now)
    composite_score = _clamp(
        0.50 * crispness_score + 0.30 * tam_score + 0.20 * novelty_score
    )

    tier = (
        "crisp_autonomous"
        if (
            crispness_score >= 65.0
            and has_primary_data
            and has_deterministic_verifier
            and bounded_runtime
            and not fuzzy_reasons
        )
        else "fuzzy_human_needed"
    )

    scored = dict(item)
    scored.update(
        {
            "crispness_score": crispness_score,
            "tam_score": tam_score,
            "novelty_score": novelty_score,
            "composite_score": composite_score,
            "tier": tier,
            "is_literature_audit": is_literature_audit(item),
            "crispness_signals": {
                "has_primary_data": has_primary_data,
                "primary_data_hits": len(data_hits),
                "has_deterministic_verifier": has_deterministic_verifier,
                "verifier_hits": len(verifier_hits),
                "bounded_runtime": bounded_runtime,
                "effort": effort,
            },
            "fuzzy_reasons": fuzzy_reasons,
        }
    )
    return scored


def run_rank(
    ingested: Dict[str, Any], now: Optional[dt.datetime] = None
) -> Dict[str, Any]:
    """Score and rank all ingested candidates, splitting crisp vs fuzzy."""
    candidates = ingested.get("candidates") or []
    scored = [score_candidate(c, now=now) for c in candidates]
    scored.sort(
        key=lambda x: (
            0 if x["tier"] == "crisp_autonomous" else 1,
            -float(x["composite_score"]),
            -float(x["crispness_score"]),
            -float(x["tam_score"]),
            str(x["id"]),
        )
    )
    crisp = [x for x in scored if x["tier"] == "crisp_autonomous"]
    fuzzy = [x for x in scored if x["tier"] != "crisp_autonomous"]

    for idx, item in enumerate(crisp, 1):
        item["crisp_rank"] = idx
    for idx, item in enumerate(scored, 1):
        item["overall_rank"] = idx

    return {
        "schema_version": 1,
        "generated_at": _iso_now(),
        "counts": {
            "total": len(scored),
            "crisp_autonomous": len(crisp),
            "fuzzy_human_needed": len(fuzzy),
        },
        "bookmark_accounts": ingested.get("bookmark_accounts", {}),
        "crisp_autonomous": crisp,
        "fuzzy_human_needed": fuzzy,
    }


def _enqueue_work_queue_sqlite(
    db_path: Path, pilots: Sequence[Dict[str, Any]]
) -> List[str]:
    """Enqueue literature-audit pilots into work_queue.sqlite if the DB file exists."""
    if not db_path.exists():
        return []
    enqueued: List[str] = []
    conn = sqlite3.connect(str(db_path))
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS work_queue (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                source_type TEXT NOT NULL,
                pillar TEXT,
                composite_score REAL,
                crispness_score REAL,
                status TEXT NOT NULL DEFAULT 'queued',
                payload_json TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        now_iso = _iso_now()
        for pilot in pilots:
            if not pilot.get("is_literature_audit"):
                continue
            cur.execute(
                """
                INSERT OR IGNORE INTO work_queue
                (id, title, source_type, pillar, composite_score, crispness_score, status, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'queued', ?, ?)
                """,
                (
                    str(pilot["id"]),
                    str(pilot["title"]),
                    str(pilot.get("source_type") or "triage"),
                    str(pilot.get("pillar") or ""),
                    float(pilot.get("composite_score") or 0.0),
                    float(pilot.get("crispness_score") or 0.0),
                    json.dumps(pilot, ensure_ascii=False),
                    now_iso,
                ),
            )
            if cur.rowcount > 0:
                enqueued.append(str(pilot["id"]))
        conn.commit()
    finally:
        conn.close()
    return enqueued


def _render_report_md(
    ranked: Dict[str, Any],
    pilots: Sequence[Dict[str, Any]],
    enqueued_ids: Sequence[str],
    show_top: int = 5,
) -> str:
    crisp = ranked.get("crisp_autonomous") or []
    fuzzy = ranked.get("fuzzy_human_needed") or []
    lines = [
        "# Triage Runner Daily Report",
        "",
        f"Generated: `{ranked.get('generated_at', _iso_now())}`",
        f"Total candidates: **{ranked.get('counts', {}).get('total', 0)}** | "
        f"`crisp_autonomous`: **{len(crisp)}** | "
        f"`fuzzy_human_needed`: **{len(fuzzy)}**",
        "",
        f"## Promoted Autonomous Pilots (Top {len(pilots)})",
        "",
    ]
    if not pilots:
        lines.append("- None eligible.")
    for p in pilots:
        lines.append(
            f"- **{p['id']}** (`score={p['composite_score']}`, `crisp={p['crispness_score']}`, "
            f"`tam={p['tam_score']}`, `nov={p['novelty_score']}`, `source={p['source_type']}`) — {p['title']}"
        )

    lines.extend(["", f"## Top {min(show_top, len(crisp))} Ranked Crisp Candidates", ""])
    lines.append("| Rank | Composite | Crisp | TAM | Novelty | Source | Lit Audit | ID | Title |")
    lines.append("|---:|---:|---:|---:|---:|---|---|---|")
    for p in crisp[:show_top]:
        lit = "YES" if p.get("is_literature_audit") else "no"
        title_clean = str(p["title"]).replace("|", "/")[:80]
        lines.append(
            f"| {p.get('crisp_rank', '-')} | {p['composite_score']:.1f} | "
            f"{p['crispness_score']:.0f} | {p['tam_score']:.1f} | {p['novelty_score']:.0f} | "
            f"`{p['source_type']}` | {lit} | `{p['id']}` | {title_clean} |"
        )

    if enqueued_ids:
        lines.extend(
            [
                "",
                "## Work Queue Enqueued (Literature Audits)",
                "",
                ", ".join(f"`{eid}`" for eid in enqueued_ids),
            ]
        )
    lines.append("")
    return "\n".join(lines)


def run_select_pilot(
    ranked: Dict[str, Any],
    top_n: int = 2,
    state_dir: Path = DEFAULT_STATE_DIR,
    work_queue_path: Optional[Path] = DEFAULT_WORK_QUEUE,
    repo_root: Path = DEFAULT_REPO_ROOT,
    sync_state: bool = False,
    dry_run: bool = False,
    show_top: int = 5,
) -> Dict[str, Any]:
    """Promote top N crisp_autonomous candidates into pilot_queue.json."""
    crisp = ranked.get("crisp_autonomous") or []
    selected = list(crisp[: max(0, top_n)])

    enqueued_ids: List[str] = []
    if not dry_run and work_queue_path is not None and work_queue_path.exists():
        enqueued_ids = _enqueue_work_queue_sqlite(work_queue_path, selected)

    pilot_queue = {
        "schema_version": 1,
        "generated_at": _iso_now(),
        "dry_run": dry_run,
        "top_n": top_n,
        "counts": ranked.get("counts", {}),
        "bookmark_accounts": ranked.get("bookmark_accounts", {}),
        "enqueued_work_queue_ids": enqueued_ids,
        "pilots": selected,
        "top_crisp_preview": list(crisp[: max(top_n, show_top)]),
    }

    report_md = _render_report_md(ranked, selected, enqueued_ids, show_top=show_top)
    rstate_synced = False

    if not dry_run:
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "pilot_queue.json").write_text(
            json.dumps(pilot_queue, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        (state_dir / "latest_report.md").write_text(report_md, encoding="utf-8")

        if sync_state:
            rstate_py = repo_root / "tools" / "rstate.py"
            if rstate_py.exists():
                try:
                    proc = subprocess.run(
                        [sys.executable, str(rstate_py), "sync"],
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    rstate_synced = proc.returncode == 0
                except (OSError, subprocess.SubprocessError):
                    rstate_synced = False

    pilot_queue["rstate_synced"] = rstate_synced
    pilot_queue["report_markdown"] = report_md
    return pilot_queue


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _print_summary(pilot_queue: Dict[str, Any], show_top: int = 5) -> None:
    counts = pilot_queue.get("counts", {})
    mode = " [DRY-RUN]" if pilot_queue.get("dry_run") else ""
    print(
        f"Triage Runner{mode}: total={counts.get('total', 0)} "
        f"crisp_autonomous={counts.get('crisp_autonomous', 0)} "
        f"fuzzy_human_needed={counts.get('fuzzy_human_needed', 0)}"
    )
    accts = pilot_queue.get("bookmark_accounts") or {}
    if accts:
        acct_str = ", ".join(
            f"{k}(files={v.get('files_scanned', 0)}, uniq={v.get('unique_added', 0)})"
            for k, v in accts.items()
        )
        print(f"Bookmark sources: {acct_str}")
    print(f"\nTop {show_top} crisp_autonomous pilots:")
    preview = pilot_queue.get("top_crisp_preview") or []
    for item in preview[:show_top]:
        promoted = " [PROMOTED]" if item in (pilot_queue.get("pilots") or []) else ""
        lit = " [LIT-AUDIT]" if item.get("is_literature_audit") else ""
        print(
            f"  #{item.get('crisp_rank', '?')} {item['id']} | "
            f"comp={item['composite_score']:.1f} crisp={item['crispness_score']:.0f} "
            f"tam={item['tam_score']:.1f} nov={item['novelty_score']:.0f} "
            f"({item['source_type']}){promoted}{lit}"
        )
        print(f"      {item['title']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Multi-Account Ideas Factory Triage Runner ($0, pure stdlib)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def _add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
        p.add_argument("--repo-root", type=Path, default=DEFAULT_REPO_ROOT)
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--json", action="store_true", dest="as_json")

    p_ing = sub.add_parser("ingest", help="Ingest candidates from X bookmarks, lanes, backlog, and moonshots.")
    _add_common(p_ing)
    p_ing.add_argument("--days", type=int, default=30)
    p_ing.add_argument("--accounts-config", type=Path, default=DEFAULT_ACCOUNTS_CONFIG)
    p_ing.add_argument("--lanes-dir", type=Path, default=DEFAULT_LANES_DIR)

    p_rank = sub.add_parser("rank", help="Score and classify ingested candidates.")
    _add_common(p_rank)
    p_rank.add_argument("--input", type=Path, default=None)

    p_sel = sub.add_parser("select-pilot", help="Promote top N crisp_autonomous pilots.")
    _add_common(p_sel)
    p_sel.add_argument("--input", type=Path, default=None)
    p_sel.add_argument("--top", type=int, default=2)
    p_sel.add_argument("--show-top", type=int, default=5)
    p_sel.add_argument("--work-queue", type=Path, default=DEFAULT_WORK_QUEUE)
    p_sel.add_argument("--sync-state", action="store_true")

    p_run = sub.add_parser("run", help="Run full ingest -> rank -> select-pilot pipeline.")
    _add_common(p_run)
    p_run.add_argument("--days", type=int, default=30)
    p_run.add_argument("--accounts-config", type=Path, default=DEFAULT_ACCOUNTS_CONFIG)
    p_run.add_argument("--lanes-dir", type=Path, default=DEFAULT_LANES_DIR)
    p_run.add_argument("--top", type=int, default=2)
    p_run.add_argument("--show-top", type=int, default=5)
    p_run.add_argument("--work-queue", type=Path, default=DEFAULT_WORK_QUEUE)
    p_run.add_argument("--sync-state", action="store_true")

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    state_dir: Path = args.state_dir

    if args.command == "ingest":
        ingested = run_ingest(
            repo_root=args.repo_root,
            accounts_config=args.accounts_config,
            lanes_dir=args.lanes_dir,
            days=args.days,
        )
        if not args.dry_run:
            _write_json(state_dir / "ingested_candidates.json", ingested)
        if args.as_json:
            print(json.dumps(ingested, indent=2, ensure_ascii=False))
        else:
            print(f"Ingested {ingested['counts']['total']} candidates: {ingested['counts']}")
        return 0

    if args.command == "rank":
        in_path = args.input or (state_dir / "ingested_candidates.json")
        if not in_path.exists():
            print(f"Missing ingested file: {in_path}", file=sys.stderr)
            return 1
        ingested = json.loads(in_path.read_text(encoding="utf-8"))
        ranked = run_rank(ingested)
        if not args.dry_run:
            _write_json(state_dir / "ranked_candidates.json", ranked)
        if args.as_json:
            print(json.dumps(ranked, indent=2, ensure_ascii=False))
        else:
            print(
                f"Ranked {ranked['counts']['total']} candidates: "
                f"crisp_autonomous={ranked['counts']['crisp_autonomous']}, "
                f"fuzzy_human_needed={ranked['counts']['fuzzy_human_needed']}"
            )
        return 0

    if args.command == "select-pilot":
        in_path = args.input or (state_dir / "ranked_candidates.json")
        if not in_path.exists():
            print(f"Missing ranked file: {in_path}", file=sys.stderr)
            return 1
        ranked = json.loads(in_path.read_text(encoding="utf-8"))
        result = run_select_pilot(
            ranked=ranked,
            top_n=args.top,
            state_dir=state_dir,
            work_queue_path=args.work_queue,
            repo_root=args.repo_root,
            sync_state=args.sync_state,
            dry_run=args.dry_run,
            show_top=args.show_top,
        )
        if args.as_json:
            out = {k: v for k, v in result.items() if k != "report_markdown"}
            print(json.dumps(out, indent=2, ensure_ascii=False))
        else:
            _print_summary(result, show_top=args.show_top)
        return 0

    if args.command == "run":
        ingested = run_ingest(
            repo_root=args.repo_root,
            accounts_config=args.accounts_config,
            lanes_dir=args.lanes_dir,
            days=args.days,
        )
        if not args.dry_run:
            _write_json(state_dir / "ingested_candidates.json", ingested)
        ranked = run_rank(ingested)
        if not args.dry_run:
            _write_json(state_dir / "ranked_candidates.json", ranked)
        result = run_select_pilot(
            ranked=ranked,
            top_n=args.top,
            state_dir=state_dir,
            work_queue_path=args.work_queue,
            repo_root=args.repo_root,
            sync_state=args.sync_state,
            dry_run=args.dry_run,
            show_top=args.show_top,
        )
        if args.as_json:
            out = {k: v for k, v in result.items() if k != "report_markdown"}
            print(json.dumps(out, indent=2, ensure_ascii=False))
        else:
            _print_summary(result, show_top=args.show_top)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
