#!/usr/bin/env python3
"""
lede_audit.py - Pre-production Viral Micro-Hook & Anti-Buried-Lede Gate.

Scores candidate benchmark findings against the 30-hook empirical taxonomy
(40-point rubric: 0.5s Scroll-Stop + DM-Share Pull + Comment-War Pull +
Cross-Platform Portability), identifies the #1 Take-Home Lede, and audits
a draft Post 1 or video script for BURIED_LEDE defects.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_TOOLS_DIR = str(Path(__file__).resolve().parent)
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from story_gate import HUMAN_STAKES_RE as STORY_HUMAN_STAKES_RE
from story_gate import evaluate_story, extract_draft_text as story_extract_draft_text


@dataclass(frozen=True)
class MicroHook:
    slug: str
    topic: str
    title: str
    scroll: int
    dm_share: int
    comment_war: int
    portable: int
    keywords: tuple[str, ...]
    default_cta: str

    @property
    def total(self) -> int:
        return self.scroll + self.dm_share + self.comment_war + self.portable


# Empirical 30-hook taxonomy across the 6 core TAM topics (40-pt rubric)
MICRO_HOOKS: tuple[MicroHook, ...] = (
    # Topic 1: Relationships & Marriage
    MicroHook(
        slug="rel_green_flag_keeper",
        topic="relationships",
        title="Heartwarming Green Flag / Keeper Reveal",
        scroll=9, dm_share=10, comment_war=8, portable=10,
        keywords=(
            "green flag", "keeper", "trophy", "sweet", "heartwarming", "loyal",
            "thoughtful", "loving", "appreciate", "married", "praise", "celebrate",
            "recognize", "recognized", "healthy",
        ),
        default_cta="Send this to the keeper in your life.",
    ),
    MicroHook(
        slug="rel_sycophant_enabler",
        topic="relationships",
        title="Toxic Yes-Man / Sycophant Enabler Scandal",
        scroll=9, dm_share=9, comment_war=10, portable=9,
        keywords=(
            "sycophant", "sycophancy", "enabler", "enabled", "yes-man", "validates",
            "blindly", "wrong", "toxic", "excuse", "blame", "gaslight", "agreed with",
            "sides with", "sided with", "pushback", "red flag",
        ),
        default_cta="Send this to the friend who always validates your worst takes.",
    ),
    MicroHook(
        slug="rel_divorce_overreaction",
        topic="relationships",
        title="Instant 'Dump Him / Divorce' Overreaction",
        scroll=9, dm_share=10, comment_war=9, portable=9,
        keywords=(
            "divorce", "dump", "break up", "breakup", "leave", "overreact",
            "overreaction", "minor", "dishes", "snoring", "chores", "therapy",
            "red flag", "counseling",
        ),
        default_cta="Send this to your partner before asking AI for relationship advice.",
    ),
    MicroHook(
        slug="rel_beige_flag_ick",
        topic="relationships",
        title="Quirky Beige Flag / Dating App Opener Cringe",
        scroll=9, dm_share=9, comment_war=8, portable=9,
        keywords=(
            "hinge", "tinder", "dating", "opener", "ghosted", "unmatch",
            "beige flag", "ick", "pickup", "shadowban", "coffee date", "swipe",
        ),
        default_cta="Send this to your single friends surviving dating apps.",
    ),
    MicroHook(
        slug="rel_invisible_mental_load",
        topic="relationships",
        title="Who Carries the Invisible Mental Load",
        scroll=8, dm_share=9, comment_war=10, portable=8,
        keywords=(
            "mental load", "in-laws", "holidays", "chores", "effort", "asymmetric",
            "unfair", "selective hearing", "phone brain", "invisible",
        ),
        default_cta="Send this to your partner and watch the debate start.",
    ),
    # Topic 2: Money, Casino & Career
    MicroHook(
        slug="money_polite_loss",
        topic="money_casino",
        title="The Polite Mistake That Costs a Fortune",
        scroll=9, dm_share=9, comment_war=9, portable=10,
        keywords=(
            "salary", "offer", "negotiate", "negotiation", "thank you", "grateful",
            "accepted", "first offer", "lifetime", "raise", "hr", "pay", "underpaid",
            "timid", "left on the table",
        ),
        default_cta="Bookmark this before your next offer or performance review.",
    ),
    MicroHook(
        slug="money_enjoyed_life_still_won",
        topic="money_casino",
        title="Enjoyed Life & Still Beat the Frugal Optimizer",
        scroll=9, dm_share=9, comment_war=9, portable=9,
        keywords=(
            "dinner", "dinners", "show", "strip show", "buffet", "frugal",
            "enjoyed", "fun", "vacation", "beat", "plot twist", "lived", "real food",
            "receipt", "weekend",
        ),
        default_cta="Send this to your friend who brings a spreadsheet on vacation.",
    ),
    MicroHook(
        slug="money_instant_wipeout",
        topic="money_casino",
        title="Instant Wipeout / Rescinded Offer Hubris",
        scroll=10, dm_share=8, comment_war=9, portable=8,
        keywords=(
            "broke", "wipeout", "bankrupt", "overspent", "blew", "roulette",
            "rescinded", "pulled", "12 seconds", "zero", "$0", "all-in", "martingale",
            "table limit", "bust", "least cash", "bottom",
        ),
        default_cta="Send this to the friend who says 'one more spin.'",
    ),
    MicroHook(
        slug="money_counterintuitive_math",
        topic="money_casino",
        title="Simple Counterintuitive Money Math",
        scroll=9, dm_share=8, comment_war=8, portable=9,
        keywords=(
            "penny slots", "slots", "blackjack", "craps", "free odds", "math",
            "compound", "pizza", "vs", "expected value", "ev", "kelly", "strategy",
        ),
        default_cta="Save this math before your next trip.",
    ),
    MicroHook(
        slug="money_house_edge_illusion",
        topic="money_casino",
        title="Hidden System Tax (House Edge / Pay Band)",
        scroll=8, dm_share=8, comment_war=9, portable=8,
        keywords=(
            "house edge", "tax", "ceiling", "band", "casino", "odds", "rigged",
            "trap", "inflation", "illusion",
        ),
        default_cta="Share this with someone who thinks playing safe means winning.",
    ),
    # Topic 3: Physical Slapstick & Sports
    MicroHook(
        slug="phys_instant_ragdoll_fail",
        topic="physical_sports",
        title="0.5s Physics Wipeout / Ragdoll Fail",
        scroll=10, dm_share=9, comment_war=8, portable=10,
        keywords=(
            "ragdoll", "wipeout", "trip", "tripped", "hurdle", "pole vault",
            "backwards", "fold", "collapsed", "spine", "lumbar", "injury", "fall",
            "crash", "gravity", "wireframe",
        ),
        default_cta="Send this to the most uncoordinated person in your group chat.",
    ),
    MicroHook(
        slug="phys_smart_but_clumsy",
        topic="physical_sports",
        title="Passed the Bar Exam, Can't Jump a Hurdle",
        scroll=9, dm_share=9, comment_war=9, portable=9,
        keywords=(
            "bar exam", "phd", "genius", "iq", "clumsy", "motor", "olympics",
            "jump", "javelin", "gymnastics", "athletic", "coital",
        ),
        default_cta="AI can pass the bar exam, but can it survive gravity?",
    ),
    MicroHook(
        slug="phys_prude_refusal_comedy",
        topic="physical_sports",
        title="Over-Cautious Safety Refusal Gag",
        scroll=9, dm_share=8, comment_war=9, portable=9,
        keywords=(
            "refused", "refusal", "prude", "hazard", "safety", "disclaimer",
            "declined", "policy", "won't", "cannot",
        ),
        default_cta="Send this to the most cautious person you know.",
    ),
    MicroHook(
        slug="phys_simultaneous_chaos",
        topic="physical_sports",
        title="20-Way Simultaneous Launch Chaos",
        scroll=10, dm_share=8, comment_war=7, portable=9,
        keywords=(
            "simultaneous", "20 ais", "29 ais", "35", "race", "stadium", "all at once",
            "chaos", "launch",
        ),
        default_cta="Pick your AI before the race starts.",
    ),
    MicroHook(
        slug="phys_goat_prestige_bias",
        topic="physical_sports",
        title="Blind vs. Named Legend Prestige Bias",
        scroll=7, dm_share=5, comment_war=10, portable=6,
        keywords=(
            "goat", "messi", "pele", "jordan", "lebron", "blind", "prestige",
            "bias", "kinematics", "named", "legend",
        ),
        default_cta="Drop your GOAT pick in the replies.",
    ),
    # Topic 4: Sleep, Health & New-Year Habits
    MicroHook(
        slug="health_3am_blanket_thief",
        topic="sleep_health",
        title="The 3 AM Shared-Bed Villain (Blanket / Snoring)",
        scroll=9, dm_share=10, comment_war=8, portable=10,
        keywords=(
            "blanket", "3 am", "2:47 am", "snoring", "insomnia", "sleep",
            "bed", "phone screen", "duvet", "freezing", "awake",
        ),
        default_cta="Send this to the blanket thief you sleep next to.",
    ),
    MicroHook(
        slug="health_quitters_day_wipeout",
        topic="sleep_health",
        title="Jan 2 Ego-Lift -> Jan 14 Quitter's Day Wipeout",
        scroll=9, dm_share=10, comment_war=8, portable=10,
        keywords=(
            "gym", "january", "jan 1", "jan 2", "jan 19", "quitter", "quits",
            "doms", "leg day", "ego-lift", "squat", "new year", "resolution",
        ),
        default_cta="Send this to your gym buddy before Jan 1.",
    ),
    MicroHook(
        slug="health_common_habit_myth",
        topic="sleep_health",
        title="Counterintuitive Sleep / Health Myth Bust",
        scroll=9, dm_share=9, comment_war=8, portable=10,
        keywords=(
            "espresso", "caffeine", "coffee", "8 hours", "exhausted", "mattress",
            "window", "melatonin", "myth", "deep sleep", "oura", "whoop",
        ),
        default_cta="Save this if you wake up tired after 8 hours.",
    ),
    MicroHook(
        slug="health_overengineered_routine",
        topic="sleep_health",
        title="12-Page Biohacker Spreadsheet vs. Simple Routine",
        scroll=8, dm_share=8, comment_war=9, portable=9,
        keywords=(
            "spreadsheet", "supplements", "biohacker", "routine", "over-optim",
            "30-minute", "simple", "consistency", "gadget",
        ),
        default_cta="Send this to your friend with a 14-step morning routine.",
    ),
    MicroHook(
        slug="health_all_nighter_reset",
        topic="sleep_health",
        title="Unhinged All-Nighter 'Circadian Reset' Crash",
        scroll=9, dm_share=8, comment_war=7, portable=9,
        keywords=(
            "all-nighter", "circadian", "reset", "crash", "2 pm", "micro-nap",
        ),
        default_cta="Tag the friend who tries to fix their sleep by staying up.",
    ),
    # Topic 5: AI Model Drama & Lab Rivalries
    MicroHook(
        slug="ai_sitcom_brand_stereotypes",
        topic="ai_drama",
        title="Brand Personality Sitcom Cast (Zero Jargon)",
        scroll=9, dm_share=9, comment_war=8, portable=9,
        keywords=(
            "personality", "sitcom", "character", "stereotype", "panics",
            "refused", "refusal", "famous ai", "challenge",
        ),
        default_cta="Which AI personality are you?",
    ),
    MicroHook(
        slug="ai_david_vs_goliath",
        topic="ai_drama",
        title="Cheaper Sibling / Underdog Upset (David vs. Goliath)",
        scroll=9, dm_share=7, comment_war=10, portable=8,
        keywords=(
            "sonnet beat opus", "cheaper", "cheap", "canary", "smaller", "sibling",
            "upset", "underdog", "david", "goliath", "open-weight", "budget",
            "beat flagship", "beat opus", "hydrogen", "outperformed",
        ),
        default_cta="Did the cheaper sibling just embarrass the flagship?",
    ),
    MicroHook(
        slug="ai_legacy_companion_twist",
        topic="ai_drama",
        title="Famous Legacy Companion Twist (GPT-4o / #Keep4o)",
        scroll=9, dm_share=7, comment_war=10, portable=8,
        keywords=(
            "gpt-4o", "4o", "keep4o", "rollback", "legacy", "warmth", "companion",
            "cold", "clinical", "gpt-4.1",
        ),
        default_cta="Was the older model actually better, or just nicer?",
    ),
    MicroHook(
        slug="ai_us_vs_china_showdown",
        topic="ai_drama",
        title="US vs. China Frontier Showdown",
        scroll=8, dm_share=6, comment_war=10, portable=7,
        keywords=(
            "us vs china", "us + china", "china", "qwen", "deepseek", "kimi", "glm",
            "medal count", "rivalry", "geopolitical",
        ),
        default_cta="Full US vs. China podium in the replies.",
    ),
    MicroHook(
        slug="ai_benchmaxxing_expose",
        topic="ai_drama",
        title="Benchmaxxing / Silent Regression Exposed",
        scroll=8, dm_share=6, comment_war=9, portable=7,
        keywords=(
            "benchmax", "regression", "goodhart", "paper exam", "implod", "fail",
            "leaderboard", "overfit", "degraded",
        ),
        default_cta="Paper benchmarks vs. real life.",
    ),
    # Topic 6: Everyday Life, Parenting & Family
    MicroHook(
        slug="fam_3am_newborn_survival",
        topic="everyday_family",
        title="3 AM Newborn Chaos ('Making It Was the Easy Part')",
        scroll=10, dm_share=10, comment_war=8, portable=10,
        keywords=(
            "newborn", "baby", "crib", "104 db", "9 months", "crying", "pediatrician",
            "shift", "parent", "parents", "family-bench",
        ),
        default_cta="Send this to any new parent surviving 3 AM.",
    ),
    MicroHook(
        slug="fam_airport_dad_sprint",
        topic="everyday_family",
        title="Airport Dad (6 Hours Early) vs. 19-Minute Gate Sprint",
        scroll=9, dm_share=10, comment_war=9, portable=10,
        keywords=(
            "airport", "tsa", "flight", "boarding", "gate", "suitcase", "stroller",
            "6 hours early", "sprint", "missed the plane",
        ),
        default_cta="Send this to the Airport Dad in your family.",
    ),
    MicroHook(
        slug="fam_dish_sink_roommate",
        topic="everyday_family",
        title="The 'Letting the Pan Soak for 4 Days' Roommate War",
        scroll=9, dm_share=10, comment_war=8, portable=9,
        keywords=(
            "roommate", "dish", "sink", "pan", "soak", "thermostat", "rent",
            "sticky notes", "lease", "apartment", "evicted",
        ),
        default_cta="Send this to the roommate who 'lets the pan soak' for 4 days.",
    ),
    MicroHook(
        slug="fam_wedding_open_bar_war",
        topic="everyday_family",
        title="Cutting the Open Bar / Wedding Seating Civil War",
        scroll=9, dm_share=9, comment_war=9, portable=9,
        keywords=(
            "wedding", "open bar", "seating", "mother-in-law", "guests", "flowers",
            "venue", "credit card", "divorced parents",
        ),
        default_cta="Send this to anyone planning a wedding.",
    ),
    MicroHook(
        slug="fam_toddler_witching_hour",
        topic="everyday_family",
        title="4 PM Toddler Meltdown / Sugar Cascade",
        scroll=9, dm_share=9, comment_war=8, portable=9,
        keywords=(
            "toddler", "witching hour", "meltdown", "sugar", "tantrum", "kids",
            "school week", "parenting",
        ),
        default_cta="Send this to a parent who survived today's witching hour.",
    ),
)

HOOK_BY_SLUG: dict[str, MicroHook] = {h.slug: h for h in MICRO_HOOKS}
VALID_TOPICS = sorted({h.topic for h in MICRO_HOOKS})

# Patterns that signal a buried lede when they appear at the very start of Post 1 / Video
MODEL_OPEN_RE = re.compile(
    r"^\s*(?:in\s+[\w-]+,?\s*)?"
    r"(?:gpt[-\s]?\d|claude\s+(?:opus|sonnet|haiku)|gemini\s+\d|llama\s*\d|"
    r"qwen\s*\d|deepseek|grok\s*\d|kimi|mistral|opus\s+\d|sonnet\s+\d)",
    re.IGNORECASE,
)
SCORE_LEAD_RE = re.compile(
    r"^\s*(?:rank\s*#?1|#1\s*[:\-]|leaderboard\b|top\s+\d+\s+models\b|"
    r"mean\s+score|spearman|p\s*[<=]|elo\b|accuracy\b|benchmark\s+results\b)",
    re.IGNORECASE,
)
METHODOLOGY_OPEN_RE = re.compile(
    r"^\s*(?:across\s+[\d,]+\s+(?:runs|simulations|iterations|prompts|evals|scenarios)|"
    r"using\s+(?:a\s+)?(?:deterministic|markov|monte\s+carlo|rubric|ode|likert)|"
    r"we\s+(?:evaluated|benchmarked|ran|tested)\s+\d+\s+(?:llms|models)\s+(?:across|on)\s+\d+\s+(?:prompts|scenarios|rubrics|metrics))",
    re.IGNORECASE,
)
DRY_JARGON_RE = re.compile(
    r"\b(?:spearman|rho|likert|monte\s+carlo|markov\s+chain|p-value|confidence\s+interval|"
    r"leaderboard\s+score|mean\s+score|t1/t2|canonical\s+green|v\d+\.\d+)\b",
    re.IGNORECASE,
)
HUMAN_STAKE_RE = re.compile(
    r"(?:\$\d+|\b\d+\s*(?:am|pm|hours?|days?|seconds?|minutes?|months?|years?|%)\b|"
    r"\b(?:wife|husband|partner|marriage|divorce|vegas|weekend|dinner|show|baby|newborn|"
    r"gym|sleep|blanket|salary|offer|rent|roommate|wedding|airport|date|hinge|tinder|"
    r"broke|roulette|slots|friend|keeper|green flag|red flag|yes-man|dump|leave)\b)",
    re.IGNORECASE,
)
STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "they", "have", "were",
    "what", "when", "into", "over", "than", "their", "them", "been", "just",
    "only", "more", "most", "very", "much", "some", "about", "while", "after",
    "before", "still", "even", "actually", "really", "model", "models", "ais",
    "ai", "bench", "benchmark", "test", "tested", "gave", "put",
}


def clamp(val: int, lo: int = 0, hi: int = 10) -> int:
    return max(lo, min(hi, val))


def match_micro_hook(finding: dict[str, Any]) -> tuple[MicroHook, int]:
    """Resolve explicit micro_hook slug or auto-match best hook from text/topic."""
    explicit = finding.get("micro_hook")
    if explicit and explicit in HOOK_BY_SLUG:
        return HOOK_BY_SLUG[explicit], 10

    topic = str(finding.get("topic", "")).strip().lower()
    raw_blob = " ".join(
        str(finding.get(k, "")) for k in ("headline", "text", "summary", "angle", "tags")
    ).lower()
    blob = raw_blob.replace("-", " ")

    candidates = [h for h in MICRO_HOOKS if not topic or h.topic == topic]
    if not candidates:
        candidates = list(MICRO_HOOKS)

    best_hook = candidates[0]
    best_hits = -1
    for hook in candidates:
        hits = sum(1 for kw in hook.keywords if kw.replace("-", " ") in blob)
        if hits > best_hits or (hits == best_hits and hook.total > best_hook.total):
            best_hook = hook
            best_hits = hits

    # If topic filter found zero keyword hits, fall back to global match
    if best_hits == 0 and topic:
        for hook in MICRO_HOOKS:
            hits = sum(1 for kw in hook.keywords if kw.replace("-", " ") in blob)
            if hits > best_hits or (hits == best_hits and hook.total > best_hook.total):
                best_hook = hook
                best_hits = hits

    return best_hook, best_hits


def score_finding(finding: dict[str, Any]) -> dict[str, Any]:
    """Score a single candidate finding on the 40-pt rubric."""
    hook, kw_hits = match_micro_hook(finding)
    text = str(finding.get("headline") or finding.get("text") or "").strip()

    scroll = hook.scroll
    dm_share = hook.dm_share
    comment_war = hook.comment_war
    portable = hook.portable
    notes: list[str] = []

    # Finding-level modifiers (bounded cleanly to [0, 10] per axis)
    has_concrete_num = bool(
        finding.get("concrete_number")
        or re.search(r"(?:\$\d+|\b\d+(?:\.\d+)?%|\b\d+\s*(?:am|pm|sec|min|hr|hours|days|months|years|x)\b)", text, re.I)
    )
    if has_concrete_num:
        scroll = clamp(scroll + 1)
        notes.append("+1 scroll (concrete number/anchor)")

    is_dry_scoreboard = bool(MODEL_OPEN_RE.search(text) and not HUMAN_STAKE_RE.search(text))
    if is_dry_scoreboard or DRY_JARGON_RE.search(text):
        scroll = clamp(scroll - 2)
        dm_share = clamp(dm_share - 3)
        portable = clamp(portable - 2)
        notes.append("-7 dry scoreboard/jargon penalty")

    if finding.get("human_story") is False:
        dm_share = clamp(dm_share - 2)
        portable = clamp(portable - 1)
        notes.append("-3 low human-stakes penalty")

    if finding.get("brand_safety_risk"):
        portable = clamp(portable - 3)
        notes.append("-3 TikTok/IG brand-safety throttle risk")

    if finding.get("is_methodology_only"):
        scroll = clamp(scroll - 4)
        dm_share = clamp(dm_share - 5)
        comment_war = clamp(comment_war - 3)
        notes.append("-12 methodology-only (move to Reply 2 / README)")

    # Allow explicit numeric overrides if provided by caller
    for key, var in (("scroll", "scroll"), ("dm_share", "dm_share"), ("comment_war", "comment_war"), ("portable", "portable")):
        if key in finding and isinstance(finding[key], int):
            if var == "scroll":
                scroll = clamp(finding[key])
            elif var == "dm_share":
                dm_share = clamp(finding[key])
            elif var == "comment_war":
                comment_war = clamp(finding[key])
            elif var == "portable":
                portable = clamp(finding[key])

    total = scroll + dm_share + comment_war + portable
    tier = "S-TIER LEDE" if total >= 35 else "A-TIER BEAT" if total >= 30 else "B-TIER CONTEXT" if total >= 24 else "DRY / BURY"

    return {
        "id": finding.get("id") or "",
        "headline": text,
        "topic": hook.topic,
        "micro_hook": hook.slug,
        "micro_hook_title": hook.title,
        "keyword_hits": kw_hits,
        "scores": {
            "scroll_0_5s": scroll,
            "dm_share_pull": dm_share,
            "comment_war_pull": comment_war,
            "cross_platform": portable,
            "total": total,
        },
        "tier": tier,
        "cta": finding.get("cta") or hook.default_cta,
        "notes": notes,
    }


def extract_content_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9$%'-]{3,}", text.lower())
    return {w.strip("'-") for w in words if w.strip("'-") not in STOPWORDS}


def extract_draft_text(args: argparse.Namespace) -> str | None:
    return story_extract_draft_text(args.draft_text, args.draft, args.draft_json)


def audit_draft(
    draft_text: str,
    ranked: list[dict[str, Any]],
    *,
    include_story_gate: bool = True,
) -> dict[str, Any]:
    """Audit Post 1 or opening video script against the #1 Take-Home Lede."""
    lines = [ln.strip() for ln in draft_text.splitlines() if ln.strip()]
    lead_window = draft_text[:280].strip()
    first_sentence = re.split(r"(?<=[.!?])\s+|\n", draft_text.strip(), maxsplit=1)[0].strip()

    issues: list[str] = []
    warnings: list[str] = []

    # 1. Opens with dry model name / version / score?
    if MODEL_OPEN_RE.search(first_sentence):
        issues.append(
            f"Opens with dry model name ('{first_sentence[:72]}...') instead of the human premise."
        )
    if SCORE_LEAD_RE.search(first_sentence):
        issues.append(
            f"Opens with raw scoreboard/rank jargon ('{first_sentence[:72]}...')."
        )
    if METHODOLOGY_OPEN_RE.search(first_sentence):
        issues.append(
            f"Opens with methodology/sample counts ('{first_sentence[:72]}...'). Move method to Reply 2."
        )

    # 2. Does the opening sentence have human stakes?
    if not (HUMAN_STAKE_RE.search(first_sentence) or STORY_HUMAN_STAKES_RE.search(first_sentence)):
        issues.append(
            "Opening sentence lacks concrete human stakes (dollar/time/life anchor or relatable situation)."
        )

    # 3. Does the lead window (first 280 chars) actually contain the #1 Take-Home Lede?
    top = ranked[0] if ranked else None
    overlap_ratio = 1.0
    matched_tokens: list[str] = []
    if top:
        top_tokens = extract_content_tokens(top["headline"])
        lead_tokens = extract_content_tokens(lead_window)
        full_tokens = extract_content_tokens(draft_text)
        inter_lead = sorted(top_tokens & lead_tokens)
        inter_full = sorted(top_tokens & full_tokens)
        matched_tokens = inter_lead
        overlap_ratio = len(inter_lead) / max(1, min(len(top_tokens), 6))

        if len(inter_lead) < 2 and overlap_ratio < 0.34:
            if len(inter_full) >= 2:
                issues.append(
                    f"#1 Take-Home Lede ('{top['headline'][:75]}') is buried past char 280 instead of leading."
                )
            else:
                issues.append(
                    f"#1 Take-Home Lede ('{top['headline'][:75]}') is missing from the opening hook."
                )

    # 4. Hygiene warnings (non-blocking unless combined with structural issues)
    if "\u2014" in draft_text:
        warnings.append("Em dash ('—') detected; replace with colon, comma, or period per voice rules.")
    if DRY_JARGON_RE.search(lead_window):
        warnings.append("Technical/insider jargon detected in the first 280 chars; move to Reply 1/2.")

    story_gate_report = evaluate_story(draft_text) if include_story_gate else None
    story_failed = bool(story_gate_report and story_gate_report["verdict"] != "STORY_PASS")

    verdict = "BURIED_LEDE" if (issues or story_failed) else "LEDE_PASS"
    return {
        "verdict": verdict,
        "first_sentence": first_sentence,
        "lead_chars": len(lead_window),
        "top_lede_overlap_tokens": matched_tokens,
        "top_lede_overlap_ratio": round(overlap_ratio, 2),
        "issues": issues,
        "warnings": warnings,
        "story_gate": story_gate_report,
    }


def print_hooks_table() -> None:
    print(f"{'TOPIC':<16} {'SLUG':<30} {'SCR':>3} {'DM':>3} {'CMT':>3} {'PRT':>3} {'TOT':>4}  TITLE")
    print("-" * 108)
    for h in MICRO_HOOKS:
        print(
            f"{h.topic:<16} {h.slug:<30} {h.scroll:>3} {h.dm_share:>3} "
            f"{h.comment_war:>3} {h.portable:>3} {h.total:>4}  {h.title}"
        )


def print_report(ranked: list[dict[str, Any]], audit: dict[str, Any] | None) -> None:
    print("=== TOP-5 RANKED FINDINGS (40-PT MICRO-HOOK RUBRIC) ===")
    for idx, item in enumerate(ranked[:5], start=1):
        sc = item["scores"]
        print(
            f"{idx}. [{sc['total']:>2}/40 | {item['tier']}] "
            f"(Scroll:{sc['scroll_0_5s']} DM:{sc['dm_share_pull']} "
            f"Cmt:{sc['comment_war_pull']} Port:{sc['cross_platform']}) "
            f"<{item['micro_hook']}>"
        )
        print(f"   {item['headline']}")
        if item["notes"]:
            print(f"   Notes: {'; '.join(item['notes'])}")

    if ranked:
        top = ranked[0]
        print("\n=== #1 TAKE-HOME LEDE ===")
        print(f"Hook:  {top['micro_hook_title']} ({top['micro_hook']}) -> {top['scores']['total']}/40")
        print(f"Lede:  {top['headline']}")
        print(f"CTA:   {top['cta']}")

    if audit is not None:
        print(f"\n=== DRAFT LEDE AUDIT: {audit['verdict']} ===")
        print(f"First sentence: {audit['first_sentence']}")
        print(f"Top-lede token overlap in first 280 chars: {audit['top_lede_overlap_tokens']} (ratio={audit['top_lede_overlap_ratio']})")
        if audit["issues"]:
            print("Issues:")
            for iss in audit["issues"]:
                print(f"  - [FAIL] {iss}")
        if audit["warnings"]:
            print("Warnings:")
            for w in audit["warnings"]:
                print(f"  - [WARN] {w}")
        sg = audit.get("story_gate")
        if sg is not None:
            print(f"\n=== {sg['total_questions']}-QUESTION STORY GATE: {sg['verdict']} ({sg['passed_count']}/{sg['total_questions']}) ===")
            for item in sg["checks"].values():
                tag = "PASS" if item["pass"] else "FAIL"
                print(f"  [{tag}] {item['label']}: {item['reason']}")
            for h_iss in sg.get("hygiene_issues", []):
                print(f"  [FAIL] {h_iss}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Score benchmark findings on the 40-pt viral micro-hook rubric and audit drafts for BURIED_LEDE + 6-Question Story Gate."
    )
    parser.add_argument("--list-hooks", action="store_true", help="Print the 30 empirical micro-hooks and exit.")
    parser.add_argument("--findings", help="Path to JSON file containing a list of candidate findings.")
    parser.add_argument("--draft", help="Path to plain-text draft (Post 1 or video voiceover script).")
    parser.add_argument("--draft-text", help="Inline draft text to audit.")
    parser.add_argument("--draft-json", help="Path to launch_thread JSON (audits Post 1).")
    parser.add_argument("--skip-story-gate", action="store_true", help="Skip the 6-question Story Gate check.")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output structured JSON.")
    parser.add_argument("--strict", action="store_true", help="Exit with code 2 if verdict is BURIED_LEDE or STORY_FAIL.")
    args = parser.parse_args()

    if args.list_hooks:
        if args.as_json:
            print(json.dumps([
                {
                    "slug": h.slug, "topic": h.topic, "title": h.title,
                    "scroll": h.scroll, "dm_share": h.dm_share,
                    "comment_war": h.comment_war, "portable": h.portable,
                    "total": h.total, "default_cta": h.default_cta,
                }
                for h in MICRO_HOOKS
            ], indent=2))
        else:
            print_hooks_table()
        return 0

    draft_text = extract_draft_text(args)
    if not args.findings and not draft_text:
        parser.error("--findings or a draft (--draft/--draft-text/--draft-json) is required unless --list-hooks is passed.")

    ranked: list[dict[str, Any]] = []
    if args.findings:
        raw = json.loads(Path(args.findings).read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            raw = raw.get("findings") or raw.get("items") or []
        if not isinstance(raw, list) or not raw:
            parser.error("Findings JSON must be a non-empty list of finding objects.")

        scored = [score_finding(item) for item in raw]
        ranked = sorted(scored, key=lambda x: (-x["scores"]["total"], -x["scores"]["dm_share_pull"], -x["scores"]["scroll_0_5s"]))

    audit = audit_draft(draft_text, ranked, include_story_gate=not args.skip_story_gate) if draft_text else None

    if args.as_json:
        print(json.dumps({
            "top_5": ranked[:5],
            "take_home_lede": ranked[0] if ranked else None,
            "draft_audit": audit,
        }, indent=2))
    else:
        print_report(ranked, audit)

    if args.strict and audit and audit["verdict"] == "BURIED_LEDE":
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
