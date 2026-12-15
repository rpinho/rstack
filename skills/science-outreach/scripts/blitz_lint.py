#!/usr/bin/env python3
"""Pre-flight linter for <your-x-handle> Reply-Guy Blitz batches.

Enforces:
1. xlint.py --reply on every candidate reply ("I" voice, anti-slop, <= 240 chars, etc.).
2. Pairwise uniqueness check (unigram & bigram Jaccard similarity) to block copy-paste spam.
3. Topic social-embargo guard from the local embargo file (see embargo.py; override per topic with --allow-embargo TOPIC).
4. Native X-link rule (requires a native x.com/<handle>/status/<id> link in every blitz reply unless --allow-no-link is passed; blocks external non-X URLs).

Usage:
  blitz_lint.py candidates.json [--max-similarity 0.45] [--allow-embargo TOPIC] [--allow-no-link]
  blitz_lint.py --reply "first reply https://x.com/handle/status/123" --reply "second reply https://x.com/handle/status/123"
  blitz_lint.py --self-test
"""

import argparse
import itertools
import json
import os
import re
import subprocess
import sys
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import embargo  # noqa: E402

# Prefer the sibling x-publish skill in this repo; fall back to an installed Codex copy.
_SIBLING_XLINT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "x-publish", "scripts", "xlint.py")
DEFAULT_XLINT = os.path.normpath(_SIBLING_XLINT) if os.path.isfile(_SIBLING_XLINT) else os.path.expanduser("~/.codex/skills/x-publish/scripts/xlint.py")

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
    "has", "have", "i", "if", "in", "into", "is", "it", "its", "just", "me",
    "my", "not", "of", "on", "or", "so", "that", "the", "their", "them",
    "there", "this", "to", "up", "was", "with", "you", "your",
}

ALLOWED_X_HOSTS = {
    "x.com",
    "www.x.com",
    "twitter.com",
    "www.twitter.com",
    "mobile.x.com",
    "mobile.twitter.com",
}

URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+", re.I)
NATIVE_STATUS_PATH_RE = re.compile(r"^/[^/\s]+/status/\d+/?$", re.I)


def run_xlint_reply(text: str, xlint_path: str) -> list[str]:
    if not os.path.isfile(xlint_path):
        return [f"xlint.py not found at {xlint_path}"]
    proc = subprocess.run(
        [sys.executable, xlint_path, text, "--reply"],
        capture_output=True,
        text=True,
    )
    if proc.returncode == 0:
        return []
    reasons = []
    for line in (proc.stdout + "\n" + proc.stderr).splitlines():
        line = line.strip()
        if line.startswith("FAIL:"):
            reasons.append("xlint: " + line[len("FAIL:"):].strip())
    if not reasons:
        reasons.append(f"xlint exited {proc.returncode}: {(proc.stdout or proc.stderr).strip()}")
    return reasons


def check_links(text: str, require_native_link: bool = True) -> tuple[list[str], list[str]]:
    fails = []
    native_status_urls = []
    for match in URL_RE.findall(text):
        url = match.rstrip(".,;:!?")
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if host not in ALLOWED_X_HOSTS:
            fails.append(
                f"external non-X link blocked in blitz reply ({host or url}): "
                "link our native x.com/<your-x-handle>/status/... post instead"
            )
        elif NATIVE_STATUS_PATH_RE.match(parsed.path or ""):
            native_status_urls.append(f"https://x.com{(parsed.path or '').rstrip('/').lower()}")
    if require_native_link and not native_status_urls:
        fails.append(
            "missing native X status link (x.com/<handle>/status/<id>): "
            "a Reply-Guy Blitz must link your launch post (pass --allow-no-link for pure conversational rounds)"
        )
    return fails, native_status_urls


def normalize_tokens(text: str) -> list[str]:
    cleaned = URL_RE.sub(" ", text)
    cleaned = re.sub(r"@\w+", " ", cleaned)
    words = re.findall(r"[a-z0-9]+", cleaned.lower())
    return [w for w in words if len(w) > 1 and w not in STOPWORDS]


def jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def check_pairwise_similarity(
    replies: list[str],
    max_unigram_sim: float = 0.45,
    max_bigram_sim: float = 0.30,
) -> list[str]:
    fails = []
    token_lists = [normalize_tokens(r) for r in replies]
    unigrams = [set(t) for t in token_lists]
    bigrams = [set(zip(t, t[1:])) for t in token_lists]

    for i, j in itertools.combinations(range(len(replies)), 2):
        u_sim = jaccard(unigrams[i], unigrams[j])
        b_sim = jaccard(bigrams[i], bigrams[j]) if (bigrams[i] and bigrams[j]) else 0.0
        if u_sim >= max_unigram_sim or b_sim >= max_bigram_sim:
            fails.append(
                f"replies #{i + 1} and #{j + 1} are too similar "
                f"(unigram Jaccard={u_sim:.2f} [limit {max_unigram_sim:.2f}], "
                f"bigram Jaccard={b_sim:.2f} [limit {max_bigram_sim:.2f}]): "
                "rewrite so every blitz reply is genuinely unique"
            )
    return fails


def lint_batch(
    replies: list[str],
    xlint_path: str = DEFAULT_XLINT,
    max_similarity: float = 0.45,
    max_bigram_similarity: float = 0.30,
    allow_embargo: list[str] | None = None,
    embargo_file: str | None = None,
    require_native_link: bool = True,
    max_same_url: int = 5,
    max_batch: int = 8,
) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if not replies:
        return False, ["no replies provided"]
    if len(replies) > max_batch:
        errors.append(
            f"batch too large ({len(replies)} replies > {max_batch} anti-spam cap): "
            "split across spaced rounds so X does not flag a reply burst"
        )

    url_counts: dict[str, int] = {}
    for idx, text in enumerate(replies, start=1):
        if not isinstance(text, str) or not text.strip():
            errors.append(f"reply #{idx}: empty reply")
            continue
        for err in run_xlint_reply(text, xlint_path):
            errors.append(f"reply #{idx}: {err}")
        try:
            embargo_fails = embargo.check(text, allow_embargo, embargo_file)
        except embargo.EmbargoConfigError as e:
            embargo_fails = [f"embargo file unreadable, refusing: {e}"]
        for err in embargo_fails:
            errors.append(f"reply #{idx}: {err}")
        link_fails, native_urls = check_links(text, require_native_link=require_native_link)
        for err in link_fails:
            errors.append(f"reply #{idx}: {err}")
        for u in set(native_urls):
            url_counts[u] = url_counts.get(u, 0) + 1

    for u, cnt in url_counts.items():
        if cnt > max_same_url:
            errors.append(
                f"anti-spam link cap: {u} appears in {cnt} replies (limit {max_same_url} per batch)"
            )

    for err in check_pairwise_similarity(
        replies,
        max_unigram_sim=max_similarity,
        max_bigram_sim=max_bigram_similarity,
    ):
        errors.append(f"pairwise: {err}")

    return (len(errors) == 0), errors


def load_replies_from_json(path: str) -> list[str]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and "replies" in data:
        data = data["replies"]
    if not isinstance(data, list):
        raise ValueError("JSON input must be a list of strings or objects with a 'text' key")
    out = []
    for item in data:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict) and "text" in item:
            out.append(item["text"])
        else:
            raise ValueError(f"Unsupported reply entry in JSON: {item!r}")
    return out


def run_self_test(xlint_path: str) -> int:
    tests = []

    # 1. Valid diverse batch with native X links
    good = [
        "I noticed a similar dimming curve in Gaia DR4 last week and posted the light curve here: https://x.com/example_handle/status/2000000000000000001",
        "The transit timing jitter on tight binary pairs gets wild fast. I logged a fresh candidate in public TESS data: https://x.com/example_handle/status/2000000000000000001",
    ]
    ok, errs = lint_batch(good, xlint_path=xlint_path)
    tests.append(("valid_diverse_batch", ok, errs))

    # 1b. Missing native X status link should fail by default, pass with require_native_link=False
    no_link = ["Curious whether dust clumping or an occulting disk explains the reddening better in your sample."]
    ok_nl_blocked, errs_nl_blocked = lint_batch(no_link, xlint_path=xlint_path)
    ok_nl_allowed, errs_nl_allowed = lint_batch(no_link, xlint_path=xlint_path, require_native_link=False)
    tests.append(("blocks_missing_native_link_by_default", (not ok_nl_blocked) and any("missing native X status link" in e for e in errs_nl_blocked), errs_nl_blocked))
    tests.append(("allows_no_link_with_flag", ok_nl_allowed, errs_nl_allowed))

    # 2. Near-duplicate copy-paste batch should fail
    dupes = [
        "I found a fading star in Gaia DR4 that dimmed ten times fainter since 2021: https://x.com/<your-x-handle>/status/2000000000000000001",
        "I found a fading star in Gaia DR4 that dimmed ten times fainter since 2021 too: https://x.com/<your-x-handle>/status/2000000000000000001",
    ]
    ok, errs = lint_batch(dupes, xlint_path=xlint_path)
    tests.append(("blocks_near_duplicates", (not ok) and any("too similar" in e for e in errs), errs))

    # 3. An embargoed topic should fail by default and pass with --allow-embargo
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as tf:
        tf.write("zeta  \\bzeta[\\s-]*99\\b   # sample topic\n")
    emb = ["I re-checked the Zeta-99 drift timings against the newer buoy dataset: https://x.com/example_handle/status/2000000000000000001"]
    ok_blocked, errs_blocked = lint_batch(emb, xlint_path=xlint_path, embargo_file=tf.name)
    ok_allowed, errs_allowed = lint_batch(emb, xlint_path=xlint_path, allow_embargo=["zeta"], embargo_file=tf.name)
    os.unlink(tf.name)
    tests.append(("blocks_embargoed_topic_by_default", (not ok_blocked) and any("embargo" in e for e in errs_blocked), errs_blocked))
    tests.append(("allows_embargoed_topic_with_flag", ok_allowed, errs_allowed))

    # 4. External non-X link should fail
    ext = ["I posted the full notebook on https://github.com/example/example-repo if you want to check."]
    ok, errs = lint_batch(ext, xlint_path=xlint_path)
    tests.append(("blocks_external_non_x_link", (not ok) and any("external non-X link" in e for e in errs), errs))

    # 5. xlint --reply violation ("we" + em-dash) should fail
    slop = ["We ran a quick test — looks super interesting."]
    ok, errs = lint_batch(slop, xlint_path=xlint_path)
    tests.append(("blocks_xlint_slop", (not ok) and any("xlint:" in e for e in errs), errs))

    # 6. Anti-spam same-URL repetition cap (> max_same_url in one batch) should fail
    spam_same_url = [
        f"Unique angle {tok} on this star curve: https://x.com/example_handle/status/2000000000000000099"
        for tok in ["alpha", "beta", "gamma"]
    ]
    ok, errs = lint_batch(spam_same_url, xlint_path=xlint_path, max_same_url=2)
    tests.append(("blocks_same_url_spam_burst", (not ok) and any("anti-spam link cap" in e for e in errs), errs))

    all_passed = True
    for name, passed, details in tests:
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {name}")
        if not passed:
            all_passed = False
            for d in details:
                print(f"  detail: {d}")

    print("SELF-TEST:", "ALL PASSED" if all_passed else "FAILED")
    return 0 if all_passed else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Pre-flight linter for <your-x-handle> Reply-Guy Blitz batches.")
    parser.add_argument("json_file", nargs="?", help="JSON file containing candidate replies")
    parser.add_argument("--json", dest="json_opt", help="JSON file containing candidate replies")
    parser.add_argument("--reply", action="append", default=[], help="Candidate reply text (repeatable)")
    parser.add_argument("--xlint", default=DEFAULT_XLINT, help="Path to xlint.py")
    parser.add_argument("--max-similarity", type=float, default=0.45, help="Max allowed unigram Jaccard similarity")
    parser.add_argument("--max-bigram-similarity", type=float, default=0.30, help="Max allowed bigram Jaccard similarity")
    parser.add_argument("--allow-embargo", action="append", default=[], metavar="TOPIC", help="Lift one embargoed topic (owner's explicit green light only); repeatable")
    parser.add_argument("--embargo-file", help="Embargo rules file (default ~/.config/rstack/embargo.txt)")
    parser.add_argument("--allow-no-link", action="store_true", help="Allow replies without a native x.com/<handle>/status/<id> link (pure conversational rounds)")
    parser.add_argument("--max-same-url", type=int, default=5, help="Max replies in one batch sharing the same native X status URL (anti-spam)")
    parser.add_argument("--max-batch", type=int, default=8, help="Max replies allowed in a single blitz batch (anti-spam)")
    parser.add_argument("--self-test", action="store_true", help="Run built-in self-test suite")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test(args.xlint)

    replies: list[str] = []
    json_path = args.json_opt or args.json_file
    if json_path:
        try:
            replies.extend(load_replies_from_json(json_path))
        except Exception as e:
            print(f"FAIL: could not load {json_path}: {e}", file=sys.stderr)
            return 1
    if args.reply:
        replies.extend(args.reply)

    ok, errors = lint_batch(
        replies,
        xlint_path=args.xlint,
        max_similarity=args.max_similarity,
        max_bigram_similarity=args.max_bigram_similarity,
        allow_embargo=args.allow_embargo,
        embargo_file=args.embargo_file,
        require_native_link=not args.allow_no_link,
        max_same_url=args.max_same_url,
        max_batch=args.max_batch,
    )
    if not ok:
        for err in errors:
            print(f"FAIL: {err}")
        print(f"{len(errors)} problem(s)")
        return 1

    print(f"PASS ({len(replies)} unique reply(s) cleared xlint, similarity, link, and embargo gates)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
