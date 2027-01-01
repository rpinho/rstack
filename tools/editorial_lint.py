#!/usr/bin/env python3
"""editorial_lint.py -- Stage 1 deterministic 0-LLM editorial gate.

Distills recurring editorial review pushbacks into fast, zero-LLM code gates
(inverse pyramid: deterministic code > LLM evaluator > prose).

Exit codes:
  0 = PASS
  1 = FAIL (violations printed with exact file, line, rule ID, and snippet)
  2 = Usage or I/O error

Rules:
  EM_DASH              Zero Unicode em dashes (U+2014 / U+2015) or double-hyphen
                       em-dash substitutes (" -- " or "word--word").
  ACCIDENTAL_AUTOLINK  Zero accidental X auto-link domains (CT.gov, error.reviews,
                       bare .gov/.io/.reviews, or any bare domain appearing before
                       the intended https:// target URL).
  BARE_GENERIC_REPO    No bare generic repo URLs (e.g. github.com/<owner>/rstack
                       without a specific /tree/main/skills/... or /blob/... path).
  AUDIT_CLAIM_REALITY  (--mode audit) Literature-audit copy citing raw statistical
                       jargon (p-value, p < 0.05, flipped NS, ANOVA, IQR, ...) MUST
                       include plain-English Claim -> Reality phrasing.
  POST1_PLAIN_ENGLISH  (--mode post1) Post 1 / video openers must not leak internal
                       harness plumbing or stats jargon (CLI-wrapper, rerun fixed,
                       weight shakes, Bonferroni, Wilcoxon, p_bonf, z-score,
                       null exclusion, "full code and DOI on GitHub", etc.).
  POST1_QUESTION_OPENER (--mode post1) Reject rhetorical-question Post 1 openers
                       ("Which AI...?", "Can AI...?", "What if...?", or any first
                       sentence ending in '?') unless --allow-question is passed.
  IG_HASHTAG_LIMIT     (--mode ig) Instagram Reels captions must have <= 5 hashtags.
  IG_CAPTION_LENGTH    (--mode ig) Instagram Reels captions must be <= 400 chars
                       unless --allow-long-caption is passed.
  TIKTOK_RAW_URL       (--mode tiktok) TikTok captions must contain 0 raw URLs or
                       bare github.com / *.github.io links.
  POWERPOINT_STAT_DUMP (--mode reply-bench) Benchmark/model-launch cold replies
                       must have <= 240 non-URL chars and must not pack >= 4
                       numeric/stat tokens without a concrete funny/provocative
                       benchmark hook.
  DRY_OPENER           (--mode reply-bench) Reject dry academic openers on
                       benchmark/model-launch cold replies.
  PII_LEAK             Zero real personal/third-party emails, formatted personal
                       phone numbers, or local filesystem paths in public drafts.

Usage:
  python3 tools/editorial_lint.py [--mode general|post1|audit|reply|reply-bench|ig|tiktok] [--json] FILE...
  python3 tools/editorial_lint.py --mode post1 --text "Draft copy..."
  cat draft.txt | python3 tools/editorial_lint.py --mode audit -
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Sequence

# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Violation:
    source: str
    line: int
    rule: str
    message: str
    snippet: str


# ---------------------------------------------------------------------------
# Rule patterns
# ---------------------------------------------------------------------------

# 1. Em dashes: U+2014, U+2015, spaced " -- ", or word--word (skip CLI flags/URLs)
DOUBLE_HYPHEN_SPACED = re.compile(r"(?<=\S)\s--\s(?=\S)")
DOUBLE_HYPHEN_ATTACHED = re.compile(r"(?<=[A-Za-z0-9])--(?=[A-Za-z0-9])")
URL_SPAN = re.compile(r"https?://\S+", re.I)

# 2. Accidental X auto-links
EXPLICIT_TRAP_DOMAINS = re.compile(
    r"(?<![/@A-Za-z0-9.-])\b(?:CT\.gov|error\.reviews|ClinicalTrials\.gov)\b",
    re.I,
)
BARE_TRAP_TLD = re.compile(
    r"(?<![/@A-Za-z0-9.-])\b[A-Za-z][A-Za-z0-9-]{0,30}\.(?:gov|io|reviews)\b",
    re.I,
)
BARE_ANY_DOMAIN = re.compile(
    r"(?<![/@A-Za-z0-9.-])\b[A-Za-z][A-Za-z0-9-]{1,30}\.(?:com|org|net|gov|io|ai|co|edu|app|dev|reviews)\b",
    re.I,
)

# 3. Bare generic repo links (e.g., github.com/rpinho/rstack without specific subpath)
BARE_GENERIC_REPO_RE = re.compile(
    r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9_.-]+/rstack(?:/?(?:\?[^\s)]*)?(?:#[^\s)]*)?)(?=[\s),.;:!?\]]|$)",
    re.I,
)

# 4. Literature-Audit "Claim -> Reality" patterns (--mode audit)
AUDIT_RAW_STATS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("p-value", re.compile(r"\bp[\s-]?values?\b", re.I)),
    ("p-threshold", re.compile(r"\bp\s*[<>=]\s*0?\.\d+", re.I)),
    ("flipped NS", re.compile(r"\bflipped\s+ns\b|\bnon-?significant\b", re.I)),
    ("ANOVA", re.compile(r"\banova\b", re.I)),
    ("IQR", re.compile(r"\biqr\b", re.I)),
    ("chi-square", re.compile(r"\bchi-?square\b", re.I)),
    ("t-test", re.compile(r"\bt-?test\b", re.I)),
    ("Mann-Whitney", re.compile(r"\bmann-?whitney\b", re.I)),
    ("Kruskal-Wallis", re.compile(r"\bkruskal-?wallis\b", re.I)),
)

AUDIT_CLAIM_TERMS = re.compile(
    r"\b(?:claimed|claims|claim|reported|reports|promised|argued|concluded|said\s+that|stated\s+that)\b",
    re.I,
)
AUDIT_REALITY_TERMS = re.compile(
    r"\b(?:vanished|vanishes|disappeared|disappears|noise|leaked|leakage|peeked|reused|duplicated|"
    r"correction|retracted|fixed|reversed|reality|fact\s+check|actually|broken|wrong|collapsed|dropped\s+to\s+zero)\b",
    re.I,
)

# 5. Post 1 Plain-English / Non-Specialist Opener bans (--mode post1)
POST1_BANNED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("CLI-wrapper", re.compile(r"\bcli[\s-]?wrapper\b", re.I)),
    ("rerun fixed", re.compile(r"\brerun\s+fixed\b", re.I)),
    ("weight shakes", re.compile(r"(?:\+-|±)?\s*\d*\s*(?:pt\s+)?weight\s+shakes?\b", re.I)),
    ("Bonferroni", re.compile(r"\bbonferroni\b", re.I)),
    ("Wilcoxon", re.compile(r"\bwilcoxon\b", re.I)),
    ("p_bonf", re.compile(r"\bp[_-]bonf\b", re.I)),
    ("z-score", re.compile(r"\bz[\s-]?scores?\b", re.I)),
    ("null exclusion", re.compile(r"\bnull\s+exclusions?\b", re.I)),
    (
        "full code and DOI on GitHub",
        re.compile(r"\bfull\s+code\s+(?:and|\+|&)\s+doi\s+on\s+github\b", re.I),
    ),
    ("meta-opener (viral post)", re.compile(r"\b(?:a\s+)?viral\s+(?:post|tweet|video|clip|thread)\b", re.I)),
    ("AUROC jargon", re.compile(r"\baurocs?\b", re.I)),
    ("RSAM jargon", re.compile(r"\brsam\b", re.I)),
    ("LOPO-CV jargon", re.compile(r"\blopo-?cv\b", re.I)),
    ("p-value jargon", re.compile(r"\bp-?values?\b", re.I)),
    ("chi-square jargon", re.compile(r"\bchi-?square\b", re.I)),
)

# 6. Post 1 rhetorical-question opener (--mode post1)
FIRST_SENTENCE_END_RE = re.compile(r"(?:\.(?!\d)|[!?])(?=\s|$|[\"'”’)\]])")
RHETORICAL_QUESTION_LEAD_RE = re.compile(
    r"^(?:which|can|could|would|should|what\s+if|why\s+do|why\s+does|how\s+does|how\s+do|"
    r"is\s+ai|are\s+ai|does\s+ai|do\s+ai|will\s+ai)\b",
    re.I,
)

# 7. Instagram Reels & TikTok caption rules (--mode ig / --mode tiktok)
HASHTAG_RE = re.compile(r"(?<![A-Za-z0-9_])#[A-Za-z][A-Za-z0-9_]*")
IG_MAX_HASHTAGS = 5
IG_MAX_CAPTION_CHARS = 400
TIKTOK_RAW_URL_RE = re.compile(
    r"(?:https?://\S+|(?<![/@A-Za-z0-9.-])\b(?:www\.[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?:/\S*)?|"
    r"github\.com(?:/\S*)?|[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.github\.io(?:/\S*)?))",
    re.I,
)

# 7b. Benchmark / model-launch cold reply rules (--mode reply-bench)
REPLY_BENCH_MAX_NON_URL_CHARS = 240
REPLY_BENCH_MAX_STATS_WITHOUT_HOOK = 4
REPLY_BENCH_STAT_TOKEN_RE = re.compile(
    r"(?:"
    r"\b(?:r|rho|tau|r2|r\^2|p)\s*[<>=]\s*-?\d*\.?\d+\b"
    r"|\b\d+-(?:model|test|task|item|question|eval|benchmark|prompt|lab)s?\b"
    r"|\b\d+(?:\.\d+)?%"
    r"|#\d+\b"
    r"|\b\d+(?:st|nd|rd|th)\b"
    r"|\b\d+\.\d+\b"
    r"|\b\d+\s+(?:models?|tests?|tasks?|pts?|points?|benchmarks?|evals?)\b"
    r")",
    re.I,
)
REPLY_BENCH_HOOK_RE = re.compile(
    r"(?:"
    r"\bcoital[\s-]?bench\b"
    r"|\bown[\s-]?goals?\b"
    r"|\b0[\s-]22\b"
    r"|\bfireworks?\b"
    r"|\bpop[\s-]?its?\b"
    r"|\bcouch(?:es)?\b"
    r"|\bbarbells?\b"
    r"|\bsciatic(?:a)?\b"
    r"|\b13\s*(?:ft|feet)\b"
    r"|\btreadmills?\b"
    r"|\bgoose\b|\bgeese\b"
    r"|\bpark(?:ing|ed|s)?\s+the\s+bus\b"
    r")",
    re.I,
)
REPLY_BENCH_DRY_OPENER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "index correlation opener",
        re.compile(r"^(?:@\w+\s+)*your\s+(?:[A-Za-z0-9-]+\s+){0,3}index\s+correlates\b", re.I),
    ),
    (
        "across-N-models opener",
        re.compile(
            r"^(?:@\w+\s+)*across\s+\d+\+?\s+models?\s+on\s+\d+\+?\s+(?:[A-Za-z0-9-]+\s+){0,2}(?:tests?|tasks?|benchmarks?|evals?)\b",
            re.I,
        ),
    ),
    (
        "independent-N-model benchmark opener",
        re.compile(
            r"^(?:@\w+\s+)*(?:our|my)\s+independent\s+\d+(?:\+?\s+|-)?models?\s+(?:[A-Za-z0-9-]+\s+){0,2}(?:benchmark|eval|study|test)\b",
            re.I,
        ),
    ),
)

# 8. PII & local path leaks
EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
ALLOWED_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "users.noreply.github.com",
    "placeholder.local",
    "test.local",
}
PHONE_RE = re.compile(
    r"(?<![A-Za-z0-9./-])(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]\d{3}[-.\s]\d{4}(?![A-Za-z0-9./-])"
)
LOCAL_PATH_RE = re.compile(
    r"(?:^|[\s`'\"(])(/(?:Users|home|Volumes)/[A-Za-z0-9._-]+(?:/[^\s`'\")]*)?)"
)


def _normalize(text: str) -> str:
    s = html.unescape(text or "")
    s = unicodedata.normalize("NFKC", s)
    return "".join(ch for ch in s if unicodedata.category(ch) != "Cf")


def _strip_urls(line: str) -> str:
    return URL_SPAN.sub(lambda m: " " * len(m.group(0)), line)


def _snippet(line: str, max_len: int = 100) -> str:
    clean = " ".join(line.strip().split())
    if len(clean) <= max_len:
        return clean
    return clean[: max_len - 3] + "..."


def _extract_first_sentence(lines: list[str]) -> tuple[int, str] | None:
    """Return (1-based line number, first sentence text) from the first non-empty line."""
    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        m = FIRST_SENTENCE_END_RE.search(stripped)
        if m:
            return idx, stripped[: m.end()].strip()
        return idx, stripped
    return None


def lint_text(
    text: str,
    *,
    mode: str = "general",
    source: str = "<text>",
    allow_question: bool = False,
    allow_long_caption: bool = False,
) -> list[Violation]:
    """Run deterministic Stage 1 editorial checks on text."""
    norm = _normalize(text)
    lines = norm.splitlines() or [""]
    violations: list[Violation] = []

    # Locate the first explicit https:// URL across the full text (for pre-URL autolink check)
    first_url_match = URL_SPAN.search(norm)
    first_url_pos = first_url_match.start() if first_url_match else None

    char_offset = 0
    for idx, raw_line in enumerate(lines, start=1):
        line_no_urls = _strip_urls(raw_line)
        snip = _snippet(raw_line)

        # 1. EM_DASH
        if "\u2014" in raw_line or "\u2015" in raw_line:
            violations.append(
                Violation(
                    source=source,
                    line=idx,
                    rule="EM_DASH",
                    message="Contains forbidden Unicode em dash (U+2014 / U+2015). Use commas, colons, or periods.",
                    snippet=snip,
                )
            )
        elif DOUBLE_HYPHEN_SPACED.search(line_no_urls) or DOUBLE_HYPHEN_ATTACHED.search(line_no_urls):
            # Ignore markdown horizontal rules or HTML comments
            stripped = raw_line.strip()
            if not (set(stripped) <= {"-"} and len(stripped) >= 3) and "<!--" not in raw_line and "-->" not in raw_line:
                violations.append(
                    Violation(
                        source=source,
                        line=idx,
                        rule="EM_DASH",
                        message="Contains double-hyphen em-dash substitute ('--'). Use commas, colons, or periods.",
                        snippet=snip,
                    )
                )

        # 2. ACCIDENTAL_AUTOLINK (X-specific; skip in ig/tiktok caption modes)
        if mode not in ("ig", "tiktok"):
            flagged_autolink_on_line = False
            for m in EXPLICIT_TRAP_DOMAINS.finditer(line_no_urls):
                violations.append(
                    Violation(
                        source=source,
                        line=idx,
                        rule="ACCIDENTAL_AUTOLINK",
                        message=f"Accidental X auto-link domain '{m.group(0)}'. Use plain English (e.g. 'trial registry', 'ERROR taxonomy').",
                        snippet=snip,
                    )
                )
                flagged_autolink_on_line = True

            if not flagged_autolink_on_line:
                for m in BARE_TRAP_TLD.finditer(line_no_urls):
                    violations.append(
                        Violation(
                            source=source,
                            line=idx,
                            rule="ACCIDENTAL_AUTOLINK",
                            message=f"Bare domain '{m.group(0)}' will auto-link on X and hijack preview cards. Use plain English or a full URL.",
                            snippet=snip,
                        )
                    )
                    flagged_autolink_on_line = True
                    break

            if not flagged_autolink_on_line and first_url_pos is not None:
                for m in BARE_ANY_DOMAIN.finditer(line_no_urls):
                    abs_pos = char_offset + m.start()
                    if abs_pos < first_url_pos:
                        violations.append(
                            Violation(
                                source=source,
                                line=idx,
                                rule="ACCIDENTAL_AUTOLINK",
                                message=f"Bare domain '{m.group(0)}' appears before the target URL and will hijack X's preview card.",
                                snippet=snip,
                            )
                        )
                        break

        # 3. BARE_GENERIC_REPO
        for m in BARE_GENERIC_REPO_RE.finditer(raw_line):
            violations.append(
                Violation(
                    source=source,
                    line=idx,
                    rule="BARE_GENERIC_REPO",
                    message=f"Bare generic repo link '{m.group(0)}'. Link to a specific skill/file path (e.g. /tree/main/skills/<skill>).",
                    snippet=snip,
                )
            )

        # 5. POST1_PLAIN_ENGLISH (--mode post1)
        if mode == "post1":
            for label, pat in POST1_BANNED_PATTERNS:
                if pat.search(line_no_urls):
                    violations.append(
                        Violation(
                            source=source,
                            line=idx,
                            rule="POST1_PLAIN_ENGLISH",
                            message=f"Post 1 / video opener contains banned plumbing or stats jargon ({label}). Move methods to Reply 1.",
                            snippet=snip,
                        )
                    )

        # 7. TIKTOK_RAW_URL (--mode tiktok)
        if mode == "tiktok":
            for m in TIKTOK_RAW_URL_RE.finditer(raw_line):
                violations.append(
                    Violation(
                        source=source,
                        line=idx,
                        rule="TIKTOK_RAW_URL",
                        message=f"TikTok caption contains raw URL or bare link ('{m.group(0)}'). Strip all URLs from TikTok captions.",
                        snippet=snip,
                    )
                )

        # 8. PII_LEAK
        for m in EMAIL_RE.finditer(raw_line):
            domain = m.group(2).lower()
            if domain not in ALLOWED_EMAIL_DOMAINS:
                violations.append(
                    Violation(
                        source=source,
                        line=idx,
                        rule="PII_LEAK",
                        message=f"Contains email address ('{m.group(0)}'). Scrub personal/third-party emails from public drafts.",
                        snippet=snip,
                    )
                )

        for m in PHONE_RE.finditer(line_no_urls):
            # Guard against ORCIDs (0000-0000-0000-0000) or ISO dates
            token = m.group(0)
            if not re.search(r"\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b", raw_line):
                violations.append(
                    Violation(
                        source=source,
                        line=idx,
                        rule="PII_LEAK",
                        message=f"Contains formatted phone number ('{token}'). Remove personal phone numbers.",
                        snippet=snip,
                    )
                )

        for m in LOCAL_PATH_RE.finditer(raw_line):
            violations.append(
                Violation(
                    source=source,
                    line=idx,
                    rule="PII_LEAK",
                    message=f"Contains local filesystem path ('{m.group(1)}'). Scrub local machine paths.",
                    snippet=snip,
                )
            )

        char_offset += len(raw_line) + 1

    # 5b. POST1_QUESTION_OPENER (--mode post1): document-level opener check
    if mode == "post1" and not allow_question:
        first_sent_info = _extract_first_sentence(lines)
        if first_sent_info is not None:
            first_line, first_sent = first_sent_info
            trimmed = first_sent.rstrip("\"'”’)] ")
            if trimmed.endswith("?") or (
                RHETORICAL_QUESTION_LEAD_RE.search(trimmed) and "?" in first_sent
            ):
                violations.append(
                    Violation(
                        source=source,
                        line=first_line,
                        rule="POST1_QUESTION_OPENER",
                        message=(
                            "Post 1 opens with a rhetorical question instead of a declarative finding-first opener "
                            "(e.g. 'I tested...'). Rewrite declaratively or pass --allow-question."
                        ),
                        snippet=_snippet(first_sent),
                    )
                )

    # 7b. IG_HASHTAG_LIMIT & IG_CAPTION_LENGTH (--mode ig): document-level checks
    if mode == "ig":
        hashtags = HASHTAG_RE.findall(norm)
        if len(hashtags) > IG_MAX_HASHTAGS:
            violations.append(
                Violation(
                    source=source,
                    line=1,
                    rule="IG_HASHTAG_LIMIT",
                    message=(
                        f"Instagram Reels caption has {len(hashtags)} hashtags (max {IG_MAX_HASHTAGS}; "
                        ">5 hashtags causes 0.51x reach drag)."
                    ),
                    snippet=_snippet(" ".join(hashtags)),
                )
            )
        caption_len = len(norm.strip())
        if not allow_long_caption and caption_len > IG_MAX_CAPTION_CHARS:
            violations.append(
                Violation(
                    source=source,
                    line=1,
                    rule="IG_CAPTION_LENGTH",
                    message=(
                        f"Instagram Reels caption is {caption_len} chars (max {IG_MAX_CAPTION_CHARS}; "
                        ">400 chars hurts reach, p=0.026). Shorten or pass --allow-long-caption."
                    ),
                    snippet=_snippet(norm.strip()),
                )
            )

    # 7c. POWERPOINT_STAT_DUMP & DRY_OPENER (--mode reply-bench): document-level checks
    if mode == "reply-bench":
        non_url_text = re.sub(r"\s+", " ", URL_SPAN.sub("", norm)).strip()
        if len(non_url_text) > REPLY_BENCH_MAX_NON_URL_CHARS:
            violations.append(
                Violation(
                    source=source,
                    line=1,
                    rule="POWERPOINT_STAT_DUMP",
                    message=(
                        f"Benchmark cold reply has {len(non_url_text)} non-URL chars "
                        f"(max {REPLY_BENCH_MAX_NON_URL_CHARS}). Cut the PowerPoint wall and keep it punchy."
                    ),
                    snippet=_snippet(non_url_text),
                )
            )
        stat_tokens = [m.group(0) for m in REPLY_BENCH_STAT_TOKEN_RE.finditer(non_url_text)]
        has_hook = bool(REPLY_BENCH_HOOK_RE.search(non_url_text))
        if len(stat_tokens) >= REPLY_BENCH_MAX_STATS_WITHOUT_HOOK and not has_hook:
            violations.append(
                Violation(
                    source=source,
                    line=1,
                    rule="POWERPOINT_STAT_DUMP",
                    message=(
                        f"Benchmark cold reply packs {len(stat_tokens)} numeric/stat tokens "
                        f"({', '.join(stat_tokens[:5])}) without a concrete funny/provocative benchmark hook "
                        "(e.g. Coital-Bench, 0-22, fireworks, Pop-Its, 13 ft)."
                    ),
                    snippet=_snippet(non_url_text),
                )
            )
        for label, pat in REPLY_BENCH_DRY_OPENER_PATTERNS:
            if pat.search(non_url_text):
                violations.append(
                    Violation(
                        source=source,
                        line=1,
                        rule="DRY_OPENER",
                        message=(
                            f"Benchmark cold reply uses a dry academic opener ({label}). "
                            "Lead with wit and a concrete benchmark hook instead."
                        ),
                        snippet=_snippet(non_url_text),
                    )
                )
                break

    # 4. AUDIT_CLAIM_REALITY (--mode audit): document-level check
    if mode == "audit":
        stats_hits: list[tuple[int, str, str]] = []
        for idx, raw_line in enumerate(lines, start=1):
            line_no_urls = _strip_urls(raw_line)
            for label, pat in AUDIT_RAW_STATS_PATTERNS:
                if pat.search(line_no_urls):
                    stats_hits.append((idx, label, _snippet(raw_line)))
        if stats_hits:
            has_claim = bool(AUDIT_CLAIM_TERMS.search(norm))
            has_reality = bool(AUDIT_REALITY_TERMS.search(norm))
            if not (has_claim and has_reality):
                first_line, first_label, first_snip = stats_hits[0]
                missing = []
                if not has_claim:
                    missing.append("what the paper claimed in the real world (e.g. 'claimed')")
                if not has_reality:
                    missing.append("what actually changed once fixed (e.g. 'vanished', 'noise', 'leaked', 'peeked', 'fixed')")
                violations.append(
                    Violation(
                        source=source,
                        line=first_line,
                        rule="AUDIT_CLAIM_REALITY",
                        message=(
                            f"Audit copy cites raw stats jargon ({first_label}) without plain-English Claim -> Reality phrasing; "
                            f"missing {' and '.join(missing)}."
                        ),
                        snippet=first_snip,
                    )
                )

    return violations


def lint_files(
    paths: Iterable[str],
    *,
    mode: str = "general",
    allow_question: bool = False,
    allow_long_caption: bool = False,
    drafts: list[tuple[str, str]] | None = None,
) -> tuple[list[Violation], int]:
    all_violations: list[Violation] = []
    for raw_path in paths:
        if raw_path == "-":
            source, text = "<stdin>", sys.stdin.read()
        else:
            p = Path(raw_path)
            if not p.is_file():
                print(f"ERROR: file not found: {raw_path}", file=sys.stderr)
                return all_violations, 2
            source, text = str(p), p.read_text(encoding="utf-8", errors="replace")
        all_violations.extend(lint_text(
            text, mode=mode, source=source, allow_question=allow_question,
            allow_long_caption=allow_long_caption,
        ))
        if drafts is not None:
            drafts.append((source, text))
    return all_violations, (1 if all_violations else 0)


def _decision_review(source: str, text: str, mode: str) -> dict:
    if __package__:
        from . import decision_client
    else:
        import decision_client

    result = decision_client.safe_triage(text, context=mode)
    if not result["available"]:
        reason = result["skipped_reason"]
        print(f"{source}: decision_api: skipped ({'no key' if reason == 'no_api_key' else reason})",
              file=sys.stderr)
        return {"source": source, **result}

    answers = result["answers"]
    slop = answers["has_ai_slop"]["noul"]
    clarity = answers["is_eli5_clear"]["noul"]
    warnings = {}
    if slop >= 0.80:
        warnings["DECISION_API_SLOP"] = slop
    if clarity <= 0.25:
        warnings["DECISION_API_ELI5_LOW"] = clarity
    for rule, probability in warnings.items():
        print(f"{source}: WARNING [{rule}] probability={probability}", file=sys.stderr)
    return {"source": source, "available": True, "has_ai_slop": slop,
            "is_eli5_clear": clarity, "warnings": warnings}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Stage 1 deterministic 0-LLM editorial linter."
    )
    parser.add_argument(
        "files",
        nargs="*",
        help="Input text/markdown files (use '-' for stdin).",
    )
    parser.add_argument(
        "--text",
        default=None,
        help="Lint inline text directly instead of reading files.",
    )
    parser.add_argument(
        "--mode",
        choices=("general", "post1", "audit", "reply", "reply-bench", "ig", "tiktok"),
        default="general",
        help="Editorial mode (default: general).",
    )
    parser.add_argument(
        "--allow-question",
        action="store_true",
        help="Allow rhetorical-question Post 1 openers in --mode post1.",
    )
    parser.add_argument(
        "--allow-long-caption",
        action="store_true",
        help="Allow >400-char Instagram Reels captions in --mode ig.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit machine-readable JSON output.",
    )
    parser.add_argument(
        "--use-decision-api", action="store_true",
        default=os.getenv("RSTACK_USE_DECISION_API") == "1",
        help="Send passing drafts for optional clarity and filler warnings.",
    )
    args = parser.parse_args(argv)
    drafts = [] if args.use_decision_api else None

    if args.text is not None:
        violations = lint_text(
            args.text,
            mode=args.mode,
            source="<text>",
            allow_question=args.allow_question,
            allow_long_caption=args.allow_long_caption,
        )
        exit_code = 1 if violations else 0
        if drafts is not None:
            drafts.append(("<text>", args.text))
    elif args.files:
        violations, exit_code = lint_files(
            args.files,
            drafts=drafts,
            mode=args.mode,
            allow_question=args.allow_question,
            allow_long_caption=args.allow_long_caption,
        )
    else:
        parser.print_help(sys.stderr)
        return 2

    reviews = []
    if exit_code == 0 and drafts:
        reviews = [_decision_review(source, text, args.mode) for source, text in drafts]

    if args.as_json:
        payload = {
            "status": "PASS" if exit_code == 0 else "FAIL",
            "mode": args.mode,
            "violation_count": len(violations),
            "violations": [asdict(v) for v in violations],
        }
        if reviews:
            payload["decision_api"] = reviews
        print(json.dumps(payload, indent=2))
    else:
        if exit_code == 0:
            print(f"PASS editorial_lint (mode={args.mode}, 0 violations)")
        elif exit_code == 1:
            print(f"FAIL editorial_lint (mode={args.mode}, {len(violations)} violation(s)):")
            for v in violations:
                print(f"  {v.source}:{v.line} [{v.rule}] {v.message}")
                if v.snippet:
                    print(f"    | {v.snippet}")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
