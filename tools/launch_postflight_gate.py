#!/usr/bin/env python3
"""Deterministic Pre/Post-Launch Verification Gate (0-LLM).

Prevents prose-only launch checklist misses by verifying against
`rpinho_sci_published_ledger.json` (or a pre-launch `--draft-text` file)
and live URLs:
  1. Root launch tweet exists in ledger (in postflight mode).
  2. Full thread (root + all transitive `in_reply_to` descendants) or draft
     text includes a `github.com/rpinho/...` URL (`MISSING_GITHUB_LINK`) and
     a Zenodo DOI/record URL (`MISSING_ZENODO_DOI`), unless explicitly opted
     out via `--no-github` / `--no-zenodo`.
  3. Optional `--verify-live-links`: verifies every matched GitHub and Zenodo
     URL resolves to HTTP 200 (`HEAD` with `GET` fallback, following redirects).
  4. Optional `--verify-live-png`: verifies attached image media resolves to
     lossless `.png` (not `.jpg`) via vxtwitter.
  5. Same-topic circular cross-links (forward + backward) exist in ledger
     unless `--no-prior-same-topic` is explicitly passed.
  6. Drafts with `--require-peer-outreach` need names of peers contacted or
     a reason why outreach was unnecessary.

Exit 0 = PASS, Exit 1 = FAIL (missing launch requirement).
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request
from collections import deque

try:
    from tools.find_prior_crosslink import detect_subtopics
except Exception:  # pragma: no cover - fallback when executed directly from tools/
    from find_prior_crosslink import detect_subtopics  # type: ignore


DEFAULT_LEDGER = pathlib.Path.home() / "dev/ai-research-tools/state/rpinho_sci_published_ledger.json"
USER_AGENT = "rstack-launch-postflight/1.0"

GITHUB_URL_RE = re.compile(r"https://github\.com/rpinho/[A-Za-z0-9._/-]+")
ZENODO_URL_RE = re.compile(r"https://(?:doi\.org/10\.5281/zenodo\.\d+|zenodo\.org/records/\d+)")
TRAILING_PUNCT = ".,);:]'\""


def _post_id(post: dict) -> str | None:
    tid = post.get("tweet_id") if post.get("tweet_id") is not None else post.get("id")
    return str(tid) if tid is not None else None


def _parent_id(post: dict) -> str | None:
    pid = post.get("in_reply_to") if post.get("in_reply_to") is not None else post.get("reply_to")
    return str(pid) if pid is not None else None


def load_posts(ledger_path: pathlib.Path) -> list[dict]:
    data = json.loads(ledger_path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        posts: list[dict] = []
        for key in ("posts", "tweets"):
            val = data.get(key)
            if isinstance(val, list):
                posts.extend(val)
        return posts
    return data


def collect_thread_posts(posts: list[dict], root_tweet_id: str) -> list[dict]:
    """Walk root_tweet_id + all transitive in_reply_to/reply_to descendants in ledger."""
    root_id = str(root_tweet_id)
    by_id: dict[str, dict] = {}
    children: dict[str, list[dict]] = {}
    for p in posts:
        tid = _post_id(p)
        if tid is not None:
            by_id[tid] = p
        parent = _parent_id(p)
        if parent is not None:
            children.setdefault(parent, []).append(p)

    thread: list[dict] = []
    visited: set[str] = set()
    queue: deque[str] = deque([root_id])

    while queue:
        curr_id = queue.popleft()
        if curr_id in visited:
            continue
        visited.add(curr_id)
        if curr_id in by_id:
            thread.append(by_id[curr_id])
        for child in children.get(curr_id, []):
            child_id = _post_id(child)
            if child_id is not None and child_id not in visited:
                queue.append(child_id)
            elif child_id is None:
                thread.append(child)

    return thread


def extract_post_text(post: dict) -> str:
    parts: list[str] = []
    for key in ("text", "body", "content", "notes"):
        val = post.get(key)
        if isinstance(val, str) and val:
            parts.append(val)
    links = post.get("links")
    if isinstance(links, list):
        parts.extend(str(item) for item in links if item)
    return "\n".join(parts)


def extract_research_links(text: str) -> tuple[list[str], list[str]]:
    github_urls: list[str] = []
    for m in GITHUB_URL_RE.findall(text):
        cleaned = m.rstrip(TRAILING_PUNCT)
        if cleaned and cleaned not in github_urls:
            github_urls.append(cleaned)

    zenodo_urls: list[str] = []
    for m in ZENODO_URL_RE.findall(text):
        cleaned = m.rstrip(TRAILING_PUNCT)
        if cleaned and cleaned not in zenodo_urls:
            zenodo_urls.append(cleaned)

    return github_urls, zenodo_urls


def verify_url_http_200(url: str, *, timeout: int = 15) -> tuple[bool, int | str]:
    """Send HTTP HEAD (falling back to GET), following redirects, requiring HTTP 200."""
    headers = {"User-Agent": USER_AGENT}
    last_code: int | str = "ERROR"
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = resp.getcode()
                if code == 200:
                    return True, 200
                last_code = code
        except urllib.error.HTTPError as exc:
            last_code = exc.code
        except Exception as exc:
            last_code = f"ERROR ({exc})"
    return False, last_code


def check_links_in_text(
    text: str,
    *,
    no_github: bool = False,
    no_zenodo: bool = False,
    verify_live_links: bool = False,
) -> list[str]:
    failures: list[str] = []
    github_urls, zenodo_urls = extract_research_links(text)

    if not no_github and not github_urls:
        failures.append(
            "MISSING_GITHUB_LINK (no https://github.com/rpinho/... URL found; pass --no-github to opt out)"
        )
    if not no_zenodo and not zenodo_urls:
        failures.append(
            "MISSING_ZENODO_DOI (no https://doi.org/10.5281/zenodo.<id> or https://zenodo.org/records/<id> found; pass --no-zenodo to opt out)"
        )

    if verify_live_links:
        urls_to_check: list[str] = []
        if not no_github:
            urls_to_check.extend(github_urls)
        if not no_zenodo:
            urls_to_check.extend(zenodo_urls)
        for url in urls_to_check:
            ok, code = verify_url_http_200(url, timeout=15)
            if not ok:
                failures.append(f"DEAD_LINK ({url}, HTTP {code})")

    return failures


def peer_outreach_from_note(status: str, note: str | None) -> dict:
    """Convert CLI input to the same decision format used by launch packets."""
    note = (note or "").strip()
    if status == "contacted":
        names = [name.strip() for name in note.split(",") if name.strip()]
        return {"status": status, "contacts": names}
    return {"status": status, "reason": note}


def normalize_peer_outreach(decision: object) -> dict | None:
    """Treat incomplete decisions as unchecked, including on legacy queue reads."""
    if not isinstance(decision, dict):
        return None
    status = decision.get("status")
    contacts = decision.get("contacts", [])
    reason = decision.get("reason", "")
    if not isinstance(reason, str) or not isinstance(contacts, list):
        return None
    if not all(isinstance(name, str) and name.replace(",", "").strip() for name in contacts):
        return None
    if (status == "contacted" and contacts) or (status == "not_needed" and reason.strip()):
        return {"status": status, "contacts": [name.strip() for name in contacts], "reason": reason.strip()}
    return None


def check_draft_text(
    draft_path: pathlib.Path,
    *,
    no_github: bool = False,
    no_zenodo: bool = False,
    verify_live_links: bool = False,
    require_peer_outreach: bool = False,
    peer_outreach_status: str = "unchecked",
    peer_outreach_note: str | None = None,
) -> tuple[bool, list[str]]:
    text = draft_path.read_text(encoding="utf-8")
    failures = check_links_in_text(
        text,
        no_github=no_github,
        no_zenodo=no_zenodo,
        verify_live_links=verify_live_links,
    )
    if require_peer_outreach:
        decision = peer_outreach_from_note(peer_outreach_status, peer_outreach_note)
        if normalize_peer_outreach(decision) is None:
            failures.append(
                "PEER_OUTREACH_UNCHECKED (set --peer-outreach-status contacted or not_needed "
                "and provide --peer-outreach-note with names or a reason to skip)"
            )
    return len(failures) == 0, failures


def check_launch(
    ledger_path: pathlib.Path,
    root_tweet_id: str,
    *,
    prior_same_topic_id: str | None = None,
    no_prior_same_topic: bool = False,
    verify_live_png: bool = False,
    no_github: bool = False,
    no_zenodo: bool = False,
    verify_live_links: bool = False,
) -> tuple[bool, list[str]]:
    posts = load_posts(ledger_path)
    failures: list[str] = []

    root = next((p for p in posts if _post_id(p) == str(root_tweet_id)), None)
    if not root:
        failures.append(f"ROOT_NOT_IN_LEDGER ({root_tweet_id})")

    thread_posts = collect_thread_posts(posts, root_tweet_id)
    thread_text = "\n".join(extract_post_text(p) for p in thread_posts)
    failures.extend(
        check_links_in_text(
            thread_text,
            no_github=no_github,
            no_zenodo=no_zenodo,
            verify_live_links=verify_live_links,
        )
    )

    if not no_prior_same_topic:
        if not prior_same_topic_id:
            failures.append(
                "CROSSLINK_UNSPECIFIED (pass --prior-same-topic-id <id> or --no-prior-same-topic)"
            )
        else:
            prior_id = str(prior_same_topic_id)
            curr_id = str(root_tweet_id)
            prior_thread_posts = collect_thread_posts(posts, prior_id)
            prior_root = next((p for p in prior_thread_posts if _post_id(p) == prior_id), None)
            if root is not None and prior_root is not None:
                root_subtopics = detect_subtopics(extract_post_text(root))
                prior_subtopics = detect_subtopics(extract_post_text(prior_root))
                if root_subtopics and prior_subtopics and not (root_subtopics & prior_subtopics):
                    failures.append(
                        f"CROSSLINK_SUBTOPIC_MISMATCH (root {curr_id} subtopics={sorted(root_subtopics)} "
                        f"do not overlap prior {prior_id} subtopics={sorted(prior_subtopics)})"
                    )
            has_forward = any(
                _post_id(p) != prior_id
                and curr_id in extract_post_text(p)
                for p in prior_thread_posts
            )
            has_backward = any(
                _post_id(p) != curr_id
                and prior_id in extract_post_text(p)
                for p in thread_posts
            )
            if not has_forward:
                failures.append(
                    f"MISSING_FORWARD_CROSSLINK (no reply in prior thread {prior_id} linking forward to {curr_id})"
                )
            if not has_backward:
                failures.append(
                    f"MISSING_BACKWARD_CROSSLINK (no reply in thread {curr_id} linking back to {prior_id})"
                )

    if verify_live_png:
        url = f"https://api.vxtwitter.com/rpinho_sci/status/{root_tweet_id}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=15) as r:
                d = json.loads(r.read().decode("utf-8"))
            for m in d.get("mediaURLs") or []:
                if m.endswith(".jpg") or "format=jpg" in m:
                    failures.append(f"LOSSY_JPG_MEDIA ({m})")
        except Exception as exc:
            failures.append(f"LIVE_VERIFY_ERROR ({exc})")

    return len(failures) == 0, failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic pre/post-launch gate for @rpinho_sci")
    parser.add_argument("root_tweet_id", nargs="?", default=None, help="Root tweet ID of the launch")
    parser.add_argument("--ledger", type=pathlib.Path, default=DEFAULT_LEDGER)
    parser.add_argument("--draft-text", type=pathlib.Path, default=None, help="Pre-launch draft file to gate before posting")
    parser.add_argument("--require-peer-outreach", action="store_true", help="Require a peer outreach decision for the draft")
    parser.add_argument("--peer-outreach-status", choices=("contacted", "not_needed", "unchecked"), default="unchecked")
    parser.add_argument("--peer-outreach-note", default="", help="Names contacted (comma-separated) or reason to skip outreach")
    parser.add_argument("--prior-same-topic-id", default=None)
    parser.add_argument("--no-prior-same-topic", action="store_true")
    parser.add_argument("--verify-live-png", action="store_true")
    parser.add_argument("--no-github", action="store_true", help="Explicitly opt out of GitHub link requirement")
    parser.add_argument("--no-zenodo", action="store_true", help="Explicitly opt out of Zenodo DOI requirement")
    parser.add_argument("--verify-live-links", action="store_true", help="Verify matched GitHub/Zenodo URLs resolve to HTTP 200")
    args = parser.parse_args(argv)

    if args.draft_text is None and args.root_tweet_id is None:
        parser.error("Provide root_tweet_id or --draft-text <file>")

    if args.draft_text is not None:
        label = str(args.draft_text)
        ok, failures = check_draft_text(
            args.draft_text,
            require_peer_outreach=args.require_peer_outreach,
            peer_outreach_status=args.peer_outreach_status,
            peer_outreach_note=args.peer_outreach_note,
            no_github=args.no_github,
            no_zenodo=args.no_zenodo,
            verify_live_links=args.verify_live_links,
        )
    else:
        label = str(args.root_tweet_id)
        ok, failures = check_launch(
            args.ledger,
            args.root_tweet_id,
            prior_same_topic_id=args.prior_same_topic_id,
            no_prior_same_topic=args.no_prior_same_topic,
            verify_live_png=args.verify_live_png,
            no_github=args.no_github,
            no_zenodo=args.no_zenodo,
            verify_live_links=args.verify_live_links,
        )

    if ok:
        print(f"PASS launch_postflight ({label})")
        return 0
    print(f"FAIL launch_postflight ({label}):")
    for f in failures:
        print(f"  - {f}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
