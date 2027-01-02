#!/usr/bin/env python3
"""Automatic own-thread X reply daemon for @rpinho_sci.

Deterministic stdlib Python daemon designed for launchd (StartInterval = 1800).
Polls incoming mentions for @rpinho_sci, filters strictly to replies on
@rpinho_sci's own threads from state/rpinho_sci_published_ledger.json (< 48h),
triages with gemini-decision-1 (REPLY vs SKIP), drafts fact-grounded concise
replies via $0 codex exec (with Gemini API fallback), enforces mandatory
xlint.py + em-dash + non-political + length safety gates, and posts via
xurl-sci with XURL_SCI_SOLICITED=1, >=12s spacing, and <=5 replies per run.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Any, Callable
import urllib.error
import urllib.request

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

try:
    from tools import decision_client
except Exception:  # pragma: no cover - fallback when run directly from tools/
    import decision_client  # type: ignore


DEFAULT_USERNAME = "rpinho_sci"
DEFAULT_LEDGER_PATH = REPO / "state/rpinho_sci_published_ledger.json"
DEFAULT_STATE_DIR = Path.home() / ".local/state/rstack"
DEFAULT_SEEN_PATH = DEFAULT_STATE_DIR / "x_reply_poller_seen.json"
DEFAULT_TELEMETRY_PATH = DEFAULT_STATE_DIR / "x_reply_poller.jsonl"
DEFAULT_LOCK_PATH = DEFAULT_STATE_DIR / "x_reply_poller.lock"
DEFAULT_RECEIPT_PATH = DEFAULT_STATE_DIR / "x_reply_benchmark_receipt.json"
DEFAULT_XURL_SCI = Path.home() / ".local/bin/xurl-sci"
XLINT_PATH = REPO / "skills/x-publish/scripts/xlint.py"

MAX_AGE_HOURS = 48.0
DEFAULT_MAX_REPLIES = 5
MIN_REPLY_SPACING_S = 12.0
HARD_MAX_CHARS = 280
TARGET_MAX_CHARS = 270
TARGET_NO_URL_CHARS = 155
TARGET_WITH_URL_CHARS = 230

MENTIONS_FIELDS = (
    "max_results=20"
    "&tweet.fields=created_at,conversation_id,in_reply_to_user_id,author_id,referenced_tweets,note_tweet"
    "&expansions=author_id"
)

TRIAGE_QUESTIONS = {
    "reply_action": {
        "type": "choice",
        "instructions": (
            "Classify this incoming X reply on @rpinho_sci's science thread. "
            "Choose REPLY only if it asks a substantive question, raises a concrete data/method "
            "critique or pushback, or adds a genuine scientific point worth answering. "
            "Choose SKIP if it is a troll/abuse, pure political/culture-war bait, 1-word/emoji-only "
            "reaction, automated bot message, or a polite closure like 'Thank you, Ricardo. Much appreciated.' "
            "that needs no further reply."
        ),
        "criteria": {
            "REPLY": "Substantive question, data/method pushback, or genuine scientific point worth a concise answer.",
            "SKIP": "Troll/abuse, political bait, 1-word/emoji reaction, bot reply, or polite thank-you closure.",
        },
    }
}

BOT_HANDLES = frozenset({"grok", "threadreaderapp", "readwise", "pikaso_me", "remindme_ofthis"})
BOT_MENTION_RE = re.compile(r"(?:^|\s)@(?:grok|threadreaderapp|readwise|pikaso_me|remindme_ofthis)\b", re.I)
MIN_REPLY_CONFIDENCE = 0.70

CLOSURE_RE = re.compile(
    r"^(?:(?:thank(?:s|\s+you)(?:\s+so\s+much|\s+very\s+much)?|thx|ty|cheers|appreciate\s+it|"
    r"much\s+appreciated|well\s+said|great\s+work|nice\s+work|awesome|cool|nice|great|agreed|"
    r"interesting|wow|lol|lmao|haha|true|facts|this|indeed|exactly|respect|bravo|kudos)"
    r"(?:[\s,!.\u2026]+(?:ricardo|doc|dr|man|mate|sir|bro|friend|much\s+appreciated|"
    r"appreciate\s+it|thanks|thank\s+you|so\s+much|for\s+(?:sharing|this|the\s+reply|checking)))*"
    r"[\s,!.\u2026]*)$",
    re.I,
)

POLITICAL_BAIT_RE = re.compile(
    r"\b(?:trump|biden|harris|obama|maga|democrats?|republicans?|libtards?|woke\s+mob|"
    r"marxist|fascist|deep\s+state|stolen\s+election|jan(?:uary)?\s*6|antifa|groomer|"
    r"gop\b|dnc\b|rnc\b|leftist\s+propaganda|right[- ]wing\s+propaganda)\b",
    re.I,
)

ABUSE_RE = re.compile(
    r"\b(?:kill\s+yourself|kys\b|fuck\s+off|go\s+fuck|shut\s+the\s+fuck\s+up|stfu\b|"
    r"piece\s+of\s+shit|retard(?:ed)?|moron|idiot\s+shill|paid\s+shill)\b",
    re.I,
)

EM_DASH_RE = re.compile(r"[\u2014\u2015]|(?<=\S)\s--\s(?=\S)|(?<=[A-Za-z0-9])--(?=[A-Za-z0-9])")
STATUS_ID_RE = re.compile(r"/status/(\d+)")


def _iso_utc(ts: float | None = None) -> str:
    t = time.time() if ts is None else ts
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(ts_str: str | None) -> float | None:
    if not ts_str or not isinstance(ts_str, str):
        return None
    try:
        return datetime.fromisoformat(ts_str.strip().replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _read_json(path: Path, default: Any = None) -> Any:
    try:
        if not path.is_file():
            return default
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _atomic_write_json(path: Path, payload: Any, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _append_jsonl(path: Path, record: dict[str, Any], mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _tweet_text(tweet: dict[str, Any]) -> str:
    note = tweet.get("note_tweet")
    if isinstance(note, dict) and isinstance(note.get("text"), str) and note["text"].strip():
        return note["text"].strip()
    return str(tweet.get("text") or "").strip()


def _strip_leading_mentions(text: str) -> str:
    return re.sub(r"^(?:@[A-Za-z0-9_]+\s+)+", "", (text or "").strip()).strip()


def _extract_replied_to_id(tweet: dict[str, Any]) -> str | None:
    for ref in tweet.get("referenced_tweets") or []:
        if isinstance(ref, dict) and ref.get("type") == "replied_to" and ref.get("id"):
            return str(ref["id"])
    return None


def _extract_status_id(url: Any) -> str | None:
    if not isinstance(url, str):
        return None
    m = STATUS_ID_RE.search(url)
    return m.group(1) if m else None


def load_seen_state(path: Path) -> dict[str, Any]:
    raw = _read_json(path, {})
    if not isinstance(raw, dict):
        raw = {}
    seen = raw.get("seen")
    if not isinstance(seen, dict):
        seen = {}
    return {
        "user_id": str(raw.get("user_id") or "").strip(),
        "username": str(raw.get("username") or DEFAULT_USERNAME).strip().lstrip("@"),
        "seen": seen,
        "updated_at": str(raw.get("updated_at") or ""),
    }


def save_seen_state(path: Path, state: dict[str, Any]) -> None:
    state["updated_at"] = _iso_utc()
    _atomic_write_json(path, state, mode=0o600)


def index_own_threads(ledger: dict[str, Any], own_uid: str, username: str = DEFAULT_USERNAME) -> dict[str, Any]:
    """Build own-thread ID sets, already-replied set, and thread text context from the ledger."""
    own_root_conv_ids: set[str] = set()
    own_thread_tweet_ids: set[str] = set()
    already_replied_ids: set[str] = set()
    thread_context: dict[str, list[str]] = {}
    tweet_to_conv: dict[str, str] = {}
    uname_low = username.lstrip("@").lower()

    tweets = ledger.get("tweets") if isinstance(ledger, dict) else []
    if not isinstance(tweets, list):
        tweets = []

    for t in tweets:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("id") or "").strip()
        cid = str(t.get("conversation_id") or "").strip()
        in_reply_to_user = str(t.get("in_reply_to_user_id") or "").strip()
        ref_reply = _extract_replied_to_id(t)
        if ref_reply:
            already_replied_ids.add(ref_reply)
        if not tid:
            continue
        is_own_root = (
            (cid and tid == cid)
            or (not in_reply_to_user)
            or (own_uid and in_reply_to_user == own_uid)
        )
        if is_own_root:
            root_id = cid or tid
            own_root_conv_ids.add(root_id)
            own_thread_tweet_ids.add(tid)
            own_thread_tweet_ids.add(root_id)
            tweet_to_conv[tid] = root_id
            txt = _tweet_text(t)
            if txt:
                thread_context.setdefault(root_id, []).append(txt)

    # Second pass over tweets: capture own self-replies inside own_root_conv_ids
    for t in tweets:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("id") or "").strip()
        cid = str(t.get("conversation_id") or "").strip()
        if tid and cid and cid in own_root_conv_ids:
            own_thread_tweet_ids.add(tid)
            tweet_to_conv[tid] = cid
            txt = _tweet_text(t)
            if txt and txt not in thread_context.get(cid, []):
                thread_context.setdefault(cid, []).append(txt)

    posts = ledger.get("posts") if isinstance(ledger, dict) else []
    if not isinstance(posts, list):
        posts = []

    for p in posts:
        if not isinstance(p, dict):
            continue
        tid = str(p.get("tweet_id") or _extract_status_id(p.get("url")) or "").strip()
        parent_id = str(
            p.get("in_reply_to_tweet_id")
            or p.get("in_reply_to")
            or _extract_status_id(p.get("target_url"))
            or ""
        ).strip()
        kind = str(p.get("kind") or "").lower()
        ptype = str(p.get("type") or "").lower()
        target_handle = str(p.get("target_handle") or "").strip().lstrip("@").lower()
        conv_id = str(p.get("conversation_id") or "").strip()

        if parent_id and (ptype in ("reply", "solicited_reply", "own_thread_reply") or p.get("in_reply_to_tweet_id")):
            already_replied_ids.add(parent_id)

        if not tid:
            continue

        is_own_root_post = (
            kind == "root"
            or ptype in ("root", "launch")
            or (not parent_id and ptype not in ("reply", "solicited_reply"))
        )
        is_own_self_reply = (
            kind == "self_reply"
            or ptype in ("self_reply", "own_thread_crosslink", "own_thread_reply")
            or (target_handle == uname_low)
            or (parent_id in own_root_conv_ids)
            or (parent_id in own_thread_tweet_ids)
            or (conv_id in own_root_conv_ids)
        )

        if is_own_root_post:
            root_id = conv_id or tid
            own_root_conv_ids.add(root_id)
            own_thread_tweet_ids.add(tid)
            own_thread_tweet_ids.add(root_id)
            tweet_to_conv[tid] = root_id
            parts = []
            if p.get("topic"):
                parts.append(f"Topic: {p['topic']}")
            if p.get("text"):
                parts.append(str(p["text"]).strip())
            if parts:
                thread_context.setdefault(root_id, []).append(" | ".join(parts))
        elif is_own_self_reply:
            root_id = conv_id or tweet_to_conv.get(parent_id) or (parent_id if parent_id in own_root_conv_ids else tid)
            own_thread_tweet_ids.add(tid)
            if root_id in own_root_conv_ids:
                tweet_to_conv[tid] = root_id
                txt = str(p.get("text") or "").strip()
                if txt and txt not in thread_context.get(root_id, []):
                    thread_context.setdefault(root_id, []).append(txt)

    return {
        "own_root_conv_ids": own_root_conv_ids,
        "own_thread_tweet_ids": own_thread_tweet_ids,
        "already_replied_ids": already_replied_ids,
        "thread_context": thread_context,
        "tweet_to_conv": tweet_to_conv,
    }


def _run_xurl_sci(
    xurl_args: list[str],
    *,
    xurl_sci_path: Path = DEFAULT_XURL_SCI,
    allow_reason: str | None = None,
    solicited: bool = False,
    timeout: int = 30,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> dict[str, Any]:
    env = os.environ.copy()
    if allow_reason:
        env["XURL_ALLOW_REASON"] = allow_reason
    if solicited:
        env["XURL_SCI_SOLICITED"] = "1"
    proc = runner(
        [str(xurl_sci_path), *xurl_args],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=env,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()[:300]
        raise RuntimeError(f"xurl-sci failed (rc={proc.returncode}): {err}")
    raw = (proc.stdout or "").strip()
    if not raw:
        return {}
    return json.loads(raw)


def resolve_own_user_id(
    state: dict[str, Any],
    *,
    username: str = DEFAULT_USERNAME,
    xurl_sci_path: Path = DEFAULT_XURL_SCI,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> str:
    uid = str(state.get("user_id") or "").strip()
    if uid.isdigit():
        return uid
    resp = _run_xurl_sci(
        [f"/2/users/by/username/{username.lstrip('@')}"],
        xurl_sci_path=xurl_sci_path,
        allow_reason="own-thread reply poller uid lookup",
        runner=runner,
    )
    uid = str(((resp.get("data") or {}).get("id")) or "").strip()
    if not uid.isdigit():
        raise RuntimeError(f"Could not resolve numeric user_id for @{username}")
    state["user_id"] = uid
    state["username"] = username.lstrip("@")
    return uid


def fetch_mentions(
    own_uid: str,
    *,
    xurl_sci_path: Path = DEFAULT_XURL_SCI,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    resp = _run_xurl_sci(
        [f"/2/users/{own_uid}/mentions?{MENTIONS_FIELDS}"],
        xurl_sci_path=xurl_sci_path,
        allow_reason="own-thread reply poller mentions poll",
        runner=runner,
    )
    data = resp.get("data")
    if not isinstance(data, list):
        data = []
    users: dict[str, str] = {}
    includes = resp.get("includes")
    if isinstance(includes, dict):
        for u in includes.get("users") or []:
            if isinstance(u, dict) and u.get("id") and u.get("username"):
                users[str(u["id"])] = str(u["username"])
    return data, users


def filter_own_thread_mentions(
    mentions: list[dict[str, Any]],
    users_by_id: dict[str, str],
    thread_index: dict[str, Any],
    seen: dict[str, Any],
    own_uid: str,
    *,
    now: float | None = None,
    max_age_hours: float = MAX_AGE_HOURS,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Filter mentions strictly to unseen, <48h, non-self replies on @rpinho_sci's own threads."""
    now_ts = time.time() if now is None else now
    cutoff_s = max_age_hours * 3600.0
    own_convs: set[str] = thread_index["own_root_conv_ids"]
    own_tweets: set[str] = thread_index["own_thread_tweet_ids"]
    already_replied: set[str] = thread_index["already_replied_ids"]

    candidates: list[dict[str, Any]] = []
    auto_seen: dict[str, dict[str, Any]] = {}

    for m in mentions:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("id") or "").strip()
        if not mid or mid in seen:
            continue

        author_id = str(m.get("author_id") or "").strip()
        if own_uid and author_id == own_uid:
            continue

        if mid in already_replied:
            auto_seen[mid] = {"status": "ignored_already_replied", "reason": "in_ledger", "at": _iso_utc(now_ts)}
            continue

        created_ts = _parse_iso(m.get("created_at"))
        if created_ts is not None and (now_ts - created_ts) > cutoff_s:
            continue

        conv_id = str(m.get("conversation_id") or "").strip()
        replied_to_id = _extract_replied_to_id(m) or ""
        in_reply_to_user = str(m.get("in_reply_to_user_id") or "").strip()

        in_own_thread = (conv_id in own_convs) or (replied_to_id in own_tweets)
        if not in_own_thread:
            continue

        # Skip side-conversations between two other users inside our thread unless replying to our tweet/user.
        if in_reply_to_user and own_uid and in_reply_to_user != own_uid and replied_to_id not in own_tweets:
            auto_seen[mid] = {
                "status": "skipped",
                "reason": "side_conversation_not_directed_at_owner",
                "at": _iso_utc(now_ts),
            }
            continue

        author_handle = users_by_id.get(author_id, "").lstrip("@")
        if author_handle.lower() in BOT_HANDLES:
            auto_seen[mid] = {"status": "skipped", "reason": f"bot_handle:{author_handle}", "at": _iso_utc(now_ts)}
            continue

        item = dict(m)
        item["_full_text"] = _tweet_text(m)
        item["_author_handle"] = author_handle or author_id
        item["_replied_to_id"] = replied_to_id
        item["_created_ts"] = created_ts or now_ts
        candidates.append(item)

    candidates.sort(key=lambda x: x["_created_ts"])
    return candidates, auto_seen


def pre_triage_skip_reason(text: str, author_handle: str = "") -> str | None:
    """Fast deterministic 0-token filter for obvious SKIPs (closures, 1-word/emoji, political bait, abuse)."""
    if author_handle.lstrip("@").lower() in BOT_HANDLES:
        return f"bot_handle:{author_handle}"
    if BOT_MENTION_RE.search(text or ""):
        return "addressed_to_bot"
    body = _strip_leading_mentions(text)
    if not body:
        return "empty_or_mentions_only"
    if CLOSURE_RE.match(body):
        return "polite_closure"
    if POLITICAL_BAIT_RE.search(body):
        return "political_bait"
    if ABUSE_RE.search(body):
        return "abuse_or_troll"
    words = re.findall(r"[A-Za-z0-9']+", body)
    if len(words) <= 2 and "?" not in body:
        return "too_short_or_emoji_only"
    return None


def triage_mention(
    mention_text: str,
    parent_context: str,
    author_handle: str = "",
    *,
    decide_fn: Callable[..., dict[str, Any]] | None = None,
) -> tuple[str, str]:
    """Return ('REPLY' | 'SKIP', reason) using deterministic pre-filter + gemini-decision-1."""
    pre_reason = pre_triage_skip_reason(mention_text, author_handle=author_handle)
    if pre_reason:
        return "SKIP", f"deterministic:{pre_reason}"

    fn = decide_fn or decision_client.decide
    payload = (
        f"Parent thread by @rpinho_sci:\n{parent_context[:1200] or '(no text)'}\n\n"
        f"Incoming reply from @{author_handle or 'user'}:\n{mention_text[:1000]}"
    )
    try:
        res = fn(
            payload,
            TRIAGE_QUESTIONS,
            provider="gemini",
            model="gemini-decision-1",
            task="reply",
            timeout=20,
        )
        ans = (res.get("answers") or {}).get("reply_action") or {}
        choice = str(ans.get("choice") or "").upper()
        conf = ans.get("confidence")
        if choice == "REPLY":
            if isinstance(conf, (int, float)) and conf < MIN_REPLY_CONFIDENCE:
                return "SKIP", f"gemini-decision-1:low_conf_skip(conf={conf:.2f})"
            return "REPLY", f"gemini-decision-1:reply(conf={conf})"
        if choice == "SKIP":
            return "SKIP", f"gemini-decision-1:skip(conf={conf})"
    except Exception as exc:
        return "SKIP", f"triage_error_fail_closed:{type(exc).__name__}"
    return "SKIP", "triage_invalid_choice"


def fetch_vxtwitter_text(tweet_id: str, username: str = DEFAULT_USERNAME, timeout: int = 10) -> str:
    """Best-effort $0 fallback to fetch parent tweet text from api.vxtwitter.com."""
    if not tweet_id or not tweet_id.isdigit():
        return ""
    url = f"https://api.vxtwitter.com/{username.lstrip('@')}/status/{tweet_id}"
    req = urllib.request.Request(url, headers={"User-Agent": "rstack-x-reply-poller/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return ""
            data = json.loads(resp.read().decode("utf-8", "replace"))
            return str(data.get("text") or "").strip()
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return ""


def get_parent_thread_context(
    conv_id: str,
    replied_to_id: str,
    thread_index: dict[str, Any],
    *,
    allow_vx_fallback: bool = True,
) -> str:
    ctx_map: dict[str, list[str]] = thread_index.get("thread_context") or {}
    t2c: dict[str, str] = thread_index.get("tweet_to_conv") or {}
    root_id = conv_id if conv_id in ctx_map else t2c.get(replied_to_id, conv_id)
    parts = list(ctx_map.get(root_id) or [])
    non_meta_prose = [
        p for p in parts
        if not p.startswith("Topic:") and len(re.sub(r"https?://\S+", "", p).strip()) >= 60
    ]
    if allow_vx_fallback and not non_meta_prose:
        for tid in dict.fromkeys(x for x in (root_id, replied_to_id) if x):
            vx = fetch_vxtwitter_text(tid)
            if vx and vx not in parts:
                parts.insert(0, vx)
    joined = "\n".join(parts).strip()
    return joined[:2500]


def _build_draft_prompt(
    mention_text: str,
    author_handle: str,
    parent_context: str,
    lint_feedback: str = "",
) -> str:
    retry_note = ""
    if lint_feedback:
        retry_note = (
            f"\nPREVIOUS DRAFT FAILED LINT WITH:\n{lint_feedback}\n"
            "Fix EVERY failure above while keeping the reply concise and factual.\n"
        )
    return (
        "You are drafting a short X reply as Ricardo Pinho (@rpinho_sci) on his own science thread.\n"
        "STRICT RULES:\n"
        f"- Keep the reply <= {TARGET_NO_URL_CHARS} characters (or <= {TARGET_WITH_URL_CHARS} chars ONLY if you include an exact URL already present in the parent thread context).\n"
        "- Warm, measured, direct scientist voice. Answer the specific question or critique.\n"
        "- First-person singular ONLY ('I', 'my') — NEVER 'we', 'our', 'us'.\n"
        "- Fact-grounded STRICTLY in the parent thread context below. Never invent numbers, citations, or claims not in the context.\n"
        "- ZERO em dashes ('—' or '--'). ZERO exclamation marks ('!'). ZERO hashtags ('#'). ZERO emojis.\n"
        "- ZERO AI-slop openers ('Agreed', 'Great point', 'Fair point', 'Spot on', 'Nice work', 'Good call', 'Same here').\n"
        "- ZERO AI-slop phrases ('worth noting', 'delve', 'leverage', 'load-bearing', 'game-changer', 'worth watching').\n"
        "- Strictly non-political, zero culture-war language.\n"
        "- Output ONLY the raw reply text (no @handle prefix, no quotes, no markdown, no preamble).\n"
        f"{retry_note}\n"
        f"=== PARENT THREAD CONTEXT ===\n{parent_context or '(minimal context)'}\n\n"
        f"=== INCOMING REPLY FROM @{author_handle} ===\n{mention_text}\n"
    )


def _clean_draft(text: str) -> str:
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s).strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        s = s[1:-1].strip()
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _draft_via_codex(prompt: str, timeout: int = 90) -> str:
    codex = shutil.which("codex")
    if not codex:
        raise RuntimeError("codex binary not found")
    proc = subprocess.run(
        [
            codex,
            "exec",
            "-s",
            "read-only",
            "-c",
            'model_reasoning_effort="low"',
            "--skip-git-repo-check",
            prompt,
        ],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"codex exec failed (rc={proc.returncode}): {(proc.stderr or proc.stdout)[:200]}")
    out = _clean_draft(proc.stdout)
    if not out:
        raise RuntimeError("codex exec returned empty draft")
    return out


def _draft_via_gemini(prompt: str, timeout: int = 30) -> str:
    key = decision_client._gemini_key()
    if not key:
        raise RuntimeError("GEMINI_API_KEY not configured")
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 180},
    }
    conn = http.client.HTTPSConnection("generativelanguage.googleapis.com", timeout=timeout)
    try:
        conn.request(
            "POST",
            "/v1beta/models/gemini-2.5-flash:generateContent",
            json.dumps(payload).encode("utf-8"),
            {"Content-Type": "application/json", "x-goog-api-key": key},
        )
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", "replace")
        if resp.status != 200:
            raise RuntimeError(f"Gemini HTTP {resp.status}")
        data = json.loads(body)
        parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
        text = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict))
        out = _clean_draft(text)
        if not out:
            raise RuntimeError("Gemini returned empty draft")
        return out
    finally:
        conn.close()


def draft_reply(
    mention_text: str,
    author_handle: str,
    parent_context: str,
    *,
    lint_feedback: str = "",
) -> str:
    """Draft a reply using $0 codex exec first, falling back to Gemini API."""
    prompt = _build_draft_prompt(mention_text, author_handle, parent_context, lint_feedback=lint_feedback)
    errors: list[str] = []
    for fn in (_draft_via_codex, _draft_via_gemini):
        try:
            return fn(prompt)
        except Exception as exc:
            errors.append(f"{fn.__name__}:{exc}")
    raise RuntimeError("All draft backends failed: " + "; ".join(errors))


def resolve_benchmark_receipt(receipt_path: Path | None = None) -> Path | None:
    if receipt_path and receipt_path.is_file():
        return receipt_path
    if DEFAULT_RECEIPT_PATH.is_file():
        return DEFAULT_RECEIPT_PATH
    backlog = _read_json(REPO / "state/publish_backlog.json", {})
    if isinstance(backlog, dict):
        for item in backlog.get("studies") or backlog.get("items") or []:
            if isinstance(item, dict) and isinstance(item.get("benchmark_receipt"), str):
                cand = Path(item["benchmark_receipt"]).expanduser()
                if cand.is_file():
                    return cand
    return None


def validate_reply_safety(
    draft: str,
    *,
    receipt_path: Path | None,
    xlint_path: Path = XLINT_PATH,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> tuple[bool, list[str]]:
    """Mandatory safety gate before every send: em-dash, politics, length, and xlint.py --reply."""
    reasons: list[str] = []
    text = (draft or "").strip()
    if not text:
        return False, ["empty draft"]
    if len(text) > HARD_MAX_CHARS:
        reasons.append(f"length {len(text)} > {HARD_MAX_CHARS}")
    if EM_DASH_RE.search(text):
        reasons.append("forbidden em dash")
    if POLITICAL_BAIT_RE.search(text):
        reasons.append("political/culture-war term detected")
    if ABUSE_RE.search(text):
        reasons.append("abusive language detected")
    if not receipt_path or not receipt_path.is_file():
        reasons.append("missing benchmark receipt for xlint.py")
        return False, reasons
    if not xlint_path.is_file():
        reasons.append(f"xlint.py not found at {xlint_path}")
        return False, reasons

    proc = runner(
        [
            sys.executable,
            str(xlint_path),
            "--reply",
            "--singular",
            "--benchmark-receipt",
            str(receipt_path),
            text,
        ],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if proc.returncode != 0:
        out = (proc.stdout or proc.stderr or "").strip()
        for line in out.splitlines():
            if line.strip():
                reasons.append(line.strip())
        if not reasons:
            reasons.append(f"xlint exited {proc.returncode}")
    return len(reasons) == 0, reasons


def post_reply(
    mention_id: str,
    reply_text: str,
    *,
    xurl_sci_path: Path = DEFAULT_XURL_SCI,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> str:
    payload = json.dumps(
        {"text": reply_text, "reply": {"in_reply_to_tweet_id": str(mention_id)}},
        ensure_ascii=False,
    )
    resp = _run_xurl_sci(
        ["-X", "POST", "/2/tweets", "-d", payload],
        xurl_sci_path=xurl_sci_path,
        solicited=True,
        runner=runner,
    )
    reply_id = str(((resp.get("data") or {}).get("id")) or "").strip()
    if not reply_id:
        raise RuntimeError(f"POST /2/tweets returned no tweet id: {resp}")
    return reply_id


def append_reply_to_ledger(
    ledger_path: Path,
    *,
    reply_id: str,
    mention_id: str,
    conv_id: str,
    author_handle: str,
    reply_text: str,
    username: str = DEFAULT_USERNAME,
) -> None:
    ledger = _read_json(ledger_path, {})
    if not isinstance(ledger, dict):
        ledger = {"account": f"@{username}", "tweets": [], "posts": []}
    posts = ledger.get("posts")
    if not isinstance(posts, list):
        posts = []
        ledger["posts"] = posts
    posts.append(
        {
            "timestamp": _iso_utc(),
            "account": f"@{username.lstrip('@')}",
            "type": "solicited_reply",
            "campaign": "auto_own_thread_reply",
            "conversation_id": str(conv_id),
            "in_reply_to_tweet_id": str(mention_id),
            "target_handle": f"@{author_handle.lstrip('@')}",
            "url": f"https://x.com/{username.lstrip('@')}/status/{reply_id}",
            "tweet_id": str(reply_id),
            "text": reply_text,
            "method": "x_reply_poller",
        }
    )
    ledger["updated_at"] = _iso_utc()
    _atomic_write_json(ledger_path, ledger, mode=0o600)


def run_once(
    *,
    ledger_path: Path = DEFAULT_LEDGER_PATH,
    seen_path: Path = DEFAULT_SEEN_PATH,
    telemetry_path: Path = DEFAULT_TELEMETRY_PATH,
    receipt_path: Path | None = None,
    xurl_sci_path: Path = DEFAULT_XURL_SCI,
    xlint_path: Path = XLINT_PATH,
    username: str = DEFAULT_USERNAME,
    max_replies: int = DEFAULT_MAX_REPLIES,
    spacing_s: float = MIN_REPLY_SPACING_S,
    dry_run: bool = False,
    now: float | None = None,
    runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    decide_fn: Callable[..., dict[str, Any]] | None = None,
    draft_fn: Callable[..., str] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    allow_vx_fallback: bool = True,
) -> dict[str, Any]:
    now_ts = time.time() if now is None else now
    state = load_seen_state(seen_path)
    ledger = _read_json(ledger_path, {})
    if not isinstance(ledger, dict):
        ledger = {}

    own_uid = resolve_own_user_id(state, username=username, xurl_sci_path=xurl_sci_path, runner=runner)
    thread_index = index_own_threads(ledger, own_uid, username=username)
    mentions, users_by_id = fetch_mentions(own_uid, xurl_sci_path=xurl_sci_path, runner=runner)
    candidates, auto_seen = filter_own_thread_mentions(
        mentions, users_by_id, thread_index, state["seen"], own_uid, now=now_ts
    )

    if not dry_run and auto_seen:
        state["seen"].update(auto_seen)

    resolved_receipt = resolve_benchmark_receipt(receipt_path)
    drafter = draft_fn or draft_reply

    summary: dict[str, Any] = {
        "timestamp": _iso_utc(now_ts),
        "dry_run": dry_run,
        "mentions_fetched": len(mentions),
        "own_thread_candidates": len(candidates),
        "auto_seen": len(auto_seen),
        "replied": 0,
        "skipped": 0,
        "lint_failed": 0,
        "errors": 0,
        "actions": [],
    }

    last_post_ts: float | None = None

    for item in candidates:
        mid = str(item["id"])
        conv_id = str(item.get("conversation_id") or "")
        replied_to_id = str(item.get("_replied_to_id") or "")
        author_handle = str(item.get("_author_handle") or "")
        mention_text = str(item.get("_full_text") or "")

        parent_ctx = get_parent_thread_context(
            conv_id, replied_to_id, thread_index, allow_vx_fallback=allow_vx_fallback
        )
        decision, reason = triage_mention(
            mention_text, parent_ctx, author_handle=author_handle, decide_fn=decide_fn
        )

        if decision != "REPLY":
            summary["skipped"] += 1
            action = {
                "event": "skip",
                "mention_id": mid,
                "conversation_id": conv_id,
                "author": author_handle,
                "reason": reason,
                "timestamp": _iso_utc(),
            }
            summary["actions"].append(action)
            if not dry_run:
                state["seen"][mid] = {"status": "skipped", "reason": reason, "at": _iso_utc()}
                _append_jsonl(telemetry_path, action)
            continue

        if summary["replied"] >= max_replies:
            summary["actions"].append(
                {
                    "event": "deferred_cap",
                    "mention_id": mid,
                    "author": author_handle,
                    "reason": f"max_replies={max_replies}",
                }
            )
            continue

        # Draft + mandatory xlint safety gate (retry once on lint failure)
        passed = False
        draft_text = ""
        lint_reasons: list[str] = []
        try:
            for attempt in range(2):
                feedback = "; ".join(lint_reasons) if attempt > 0 else ""
                draft_text = drafter(
                    mention_text,
                    author_handle,
                    parent_ctx,
                    lint_feedback=feedback,
                )
                passed, lint_reasons = validate_reply_safety(
                    draft_text,
                    receipt_path=resolved_receipt,
                    xlint_path=xlint_path,
                    runner=runner,
                )
                if passed:
                    break
        except Exception as exc:
            summary["errors"] += 1
            err_rec = {
                "event": "draft_error",
                "mention_id": mid,
                "author": author_handle,
                "error": f"{type(exc).__name__}: {exc}",
                "timestamp": _iso_utc(),
            }
            summary["actions"].append(err_rec)
            if not dry_run:
                _append_jsonl(telemetry_path, err_rec)
            continue

        if not passed:
            summary["lint_failed"] += 1
            fail_rec = {
                "event": "lint_failed",
                "mention_id": mid,
                "conversation_id": conv_id,
                "author": author_handle,
                "reasons": lint_reasons,
                "timestamp": _iso_utc(),
            }
            summary["actions"].append(fail_rec)
            if not dry_run:
                state["seen"][mid] = {
                    "status": "lint_failed",
                    "reason": "; ".join(lint_reasons)[:200],
                    "at": _iso_utc(),
                }
                _append_jsonl(telemetry_path, fail_rec)
            continue

        if dry_run:
            summary["replied"] += 1
            summary["actions"].append(
                {
                    "event": "dry_run_reply",
                    "mention_id": mid,
                    "conversation_id": conv_id,
                    "author": author_handle,
                    "triage_reason": reason,
                    "draft": draft_text,
                }
            )
            continue

        # Live post with >= 12s spacing
        if last_post_ts is not None and spacing_s > 0:
            elapsed = time.monotonic() - last_post_ts
            if elapsed < spacing_s:
                sleep_fn(spacing_s - elapsed)

        try:
            reply_id = post_reply(mid, draft_text, xurl_sci_path=xurl_sci_path, runner=runner)
            last_post_ts = time.monotonic()
            summary["replied"] += 1
            append_reply_to_ledger(
                ledger_path,
                reply_id=reply_id,
                mention_id=mid,
                conv_id=conv_id,
                author_handle=author_handle,
                reply_text=draft_text,
                username=username,
            )
            state["seen"][mid] = {
                "status": "replied",
                "reply_id": reply_id,
                "reason": reason,
                "at": _iso_utc(),
            }
            rec = {
                "event": "replied",
                "mention_id": mid,
                "reply_id": reply_id,
                "conversation_id": conv_id,
                "author": author_handle,
                "triage_reason": reason,
                "text": draft_text,
                "timestamp": _iso_utc(),
            }
            summary["actions"].append(rec)
            _append_jsonl(telemetry_path, rec)
        except Exception as exc:
            summary["errors"] += 1
            err_rec = {
                "event": "post_error",
                "mention_id": mid,
                "author": author_handle,
                "error": f"{type(exc).__name__}: {exc}",
                "timestamp": _iso_utc(),
            }
            summary["actions"].append(err_rec)
            _append_jsonl(telemetry_path, err_rec)

    if not dry_run:
        save_seen_state(seen_path, state)
        _append_jsonl(
            telemetry_path,
            {
                "event": "poll_summary",
                **{k: v for k, v in summary.items() if k != "actions"},
            },
        )
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Automatic own-thread X reply daemon for @rpinho_sci.")
    ap.add_argument("--once", action="store_true", help="Run a single poll pass (default).")
    ap.add_argument("--dry-run", action="store_true", help="Preview triage and drafts without posting or writing state.")
    ap.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER_PATH, help="Path to published ledger JSON.")
    ap.add_argument("--seen", type=Path, default=DEFAULT_SEEN_PATH, help="Path to seen mentions JSON.")
    ap.add_argument("--telemetry", type=Path, default=DEFAULT_TELEMETRY_PATH, help="Path to telemetry JSONL.")
    ap.add_argument("--lock", type=Path, default=DEFAULT_LOCK_PATH, help="Path to fcntl lockfile.")
    ap.add_argument("--benchmark-receipt", type=Path, default=None, help="Path to cached xlint benchmark receipt JSON.")
    ap.add_argument("--max-replies", type=int, default=DEFAULT_MAX_REPLIES, help="Hard cap on replies per run (default 5).")
    ap.add_argument("--spacing", type=float, default=MIN_REPLY_SPACING_S, help="Seconds between posted replies (default 12).")
    args = ap.parse_args(argv)

    args.lock.parent.mkdir(parents=True, exist_ok=True)
    with open(args.lock, "a+", encoding="utf-8") as lock_fp:
        try:
            fcntl.flock(lock_fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(json.dumps({"event": "locked_skip", "timestamp": _iso_utc()}))
            return 0
        try:
            summary = run_once(
                ledger_path=args.ledger,
                seen_path=args.seen,
                telemetry_path=args.telemetry,
                receipt_path=args.benchmark_receipt,
                max_replies=max(0, args.max_replies),
                spacing_s=max(0.0, args.spacing),
                dry_run=args.dry_run,
            )
            print(json.dumps(summary, indent=2, ensure_ascii=False))
            return 0
        finally:
            fcntl.flock(lock_fp.fileno(), fcntl.LOCK_UN)


if __name__ == "__main__":
    sys.exit(main())
