#!/usr/bin/env python3
"""
story_gate.py - Enforceable 7-Question Journalism + Original-Research Story Gate.

Audits Post 1 drafts and short-form video voiceover scripts against seven
empirical journalism, science-communication, and short-form storytelling rules:
  Q1: The Story / Single Takeaway
  Q2: So What? / Nut Graf (human stakes, money, health, myth-busting, verdict)
  Q3: What Did I Do? (active investigation verb + concrete sample size N)
  Q4: Tension / ABT "But..." (belief/claim contrasted against real data)
  Q5: Plain-English Verdict (5th-grade English, zero raw stats jargon)
  Q6: Context Before Jargon (1-line plain context & glosses for specialist nouns)
  Q7: Single-Story / Anti-Bloat (1 domain/story per <=30s Reel or Post 1; concise 1-3 sentence Nut Graf)

Plus strict voice hygiene checks (zero em dashes, zero hashtags) and an
optional --llm-judge rubric powered by $0 native CLIs (claude / codex / gemini).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

# --- Q1: Single Takeaway / Clear Verdict ---
TAKEAWAY_RE = re.compile(
    r"\b(?:works|fails?|failed|myth|real|true|false|still\s+no|answer\s+is\s+(?:still\s+)?no|"
    r"no\s+reliable|doesn't|does\s+not|zero\s+(?:lasting|of\s+\w+|aliens|evidence)|"
    r"impossible|scorecard|verdict|beat|won|lost|50-50|still\s+hit|missed|"
    r"false\s+alarms?|cost-effective|never|none\s+of|proved|disproved|debunked)\b",
    re.IGNORECASE,
)
RAW_EQUATION_RE = re.compile(
    r"(?:Gamma\s*[~=]|~?\s*R\s*\^\s*[\d.]+|\bRo\s*[=<>]\s*[\d.]+|\b[a-z]\s*=\s*[a-z0-9^*/+-]+\b)",
    re.IGNORECASE,
)

# --- Q2: So What? / Nut Graf (Human Stakes / Practical Relevance) ---
NUT_GRAF_FRAMING_RE = re.compile(
    r"(?:does\s+.{2,50}\s+actually\s+work|actually\s+work|can\s+anyone\s+(?:actually\s+)?predict|"
    r"do\s+we\s+live\s+inside|what\s+works\s+and\s+what\s+doesn't|scorecard\s+of|"
    r"viral\s+headlines?\s+claim|people\s+still\s+argue|widely\s+held|common\s+myth|"
    r"worth\s+the|save\s+lives|cost-effective|why\s+you\s+should|matters\s+because|"
    r"is\s+.{2,40}\s+(?:real|true|a\s+myth|safe|worth))",
    re.IGNORECASE,
)
HUMAN_STAKES_RE = re.compile(
    r"(?:\$\s*\d+(?:\.\d+)?\s*[BMKbmk]?|\b(?:homelessness|housing|shelters?|veteran|jail|hospital|ER|"
    r"clinical\s+trials?|patients?|cancer|alzheimer|deaths?|manslaughter|convicted|"
    r"earthquakes?|quakes?|warning|hurricanes?|tornadoes?|bathtubs?|black\s+hole|universe|"
    r"sleep|pillow|neck|salary|rent|marriage|divorce|partner|newborn|baby|parenting|"
    r"spending|budgets?|taxpayer|bills|costs?|money|health|safety|lives|scam|fraud)\b)",
    re.IGNORECASE,
)

# --- Q3: What Did I Do? (Original Research First + Concrete Sample Size N) ---
ACTIVE_RESEARCH_RE = re.compile(
    r"\b(?:I|we)\s+(?:audited|checked|tested|analyzed|analysed|measured|ran|scraped|"
    r"simulated|scored|compared|replayed|verified|inspected|examined|tracked|gave|put|"
    r"collected|downloaded|evaluated|built|solved)\b",
    re.IGNORECASE,
)
SPOKEN_NUMBER_WORDS = (
    r"(?:thousand|million|billion|hundred|seventy-one|fifty|twenty|thirty|forty|sixty|"
    r"eighty|ninety|five|six|seven|eight|nine|ten|eighteen|twenty-one)"
)
SAMPLE_SIZE_RE = re.compile(
    rf"(?:\b\d[\d,]*(?:\.\d+)?\+?\s*(?:real\s+)?(?:quakes?|earthquakes?|vortices|galaxies|"
    rf"tornadoes|trials?|randomized\s+trials?|people|patients?|years?|days?|sensor-days?|"
    rf"station-days?|stations?|sensors?|regions?|cities|models?|AIs?|papers?|clips?|runs?|"
    rf"simulations?|stars?|systems?|reports?|cases?|studies|programs?|events?|records?|"
    rf"orders|hours?|months?|prompts?|matchups?|scenarios?)\b|"
    rf"\$\s*\d+(?:\.\d+)?\s*[BMKbmk]\b|"
    rf"\b{SPOKEN_NUMBER_WORDS}\s+(?:thousand|million|billion|real|tornadoes|trials|stations|sensors|days|years)\b)",
    re.IGNORECASE,
)

# --- Q4: Tension / ABT "But..." (Belief vs Reality / Contradiction) ---
TENSION_ABT_RE = re.compile(
    r"\b(?:but|yet|however|despite|instead|whereas|although|even\s+though|while|"
    r"claimed|claim|claims|argue|believed|expected|viral\s+headlines?|supposed\s+to|"
    r"myth|fails?|failed|false\s+alarms?|missed|still\s+no|answer\s+is\s+still\s+no|"
    r"still\s+hit|zero\s+lasting|zero\s+of\s+\w+|only\s+\d+%|acquitted|cleared|"
    r"impossible|contradict\w*|wrong|debunked|disproved|doesn't|does\s+not|no\s+reliable)\b",
    re.IGNORECASE,
)
WORKS_VS_FAILS_RE = re.compile(r"\bworks\b.*\bfails?\b|\bfails?\b.*\bworks\b", re.IGNORECASE | re.DOTALL)

# --- Q5: Plain-English Verdict & Zero Raw Stats Jargon ---
RAW_STATS_JARGON_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("p-value", re.compile(r"\bp\s*[=<>]\s*0?\.\d+|\bp-value\b|\bp-val\b", re.IGNORECASE)),
    ("AUROC/AUC", re.compile(r"\b(?:AUROC|AUC)\b")),
    ("R^2", re.compile(r"\bR\^2\b|\bR²\b|\br-squared\b", re.IGNORECASE)),
    ("log1p", re.compile(r"\blog1p\b|\bln\(", re.IGNORECASE)),
    ("fixed effects", re.compile(r"\bfixed\s+effects?\b|\bcity\+year\b", re.IGNORECASE)),
    ("Rossby/Ro", re.compile(r"\bRo\s*[=<>~]\s*[\d.]+|\bRossby\b")),
    ("scaling equation", re.compile(r"Gamma\s*[~=]|~?\s*R\s*\^\s*[\d.]+", re.IGNORECASE)),
    ("statistical test jargon", re.compile(
        r"\b(?:Spearman|Pearson|Mann-Whitney|chi-square|heteroskedastic\w*|"
        r"OLS|ANOVA|z-score|t-stat|confidence\s+interval|95%\s*CI|regression\s+coefficient|"
        r"multicollinearity|autocorrelation|standard\s+deviation|std\s+dev)\b",
        re.IGNORECASE,
    )),
)

# --- Q6: Context Before Jargon ---
RADON_RE = re.compile(r"\bradon\b", re.IGNORECASE)
RADON_CONTEXT_RE = re.compile(
    r"(?:radioactive\s+gas|natural\s+(?:radioactive\s+)?gas|gas\s+(?:seeping|from\s+(?:underground\s+)?rock)|"
    r"underground\s+gas|gas\s+tested\s+in\s+basements?)",
    re.IGNORECASE,
)
LAQUILA_RE = re.compile(r"\bL'Aquila\b", re.IGNORECASE)
QUAKE_WORD_RE = re.compile(r"\b(?:earthquake|quake)s?\b", re.IGNORECASE)
COLD_ACRONYM_RE = re.compile(
    r"\b(?:INGV|ISIDe|HUD\s+PIT|PMC\s+OA|RCTs?|OLS|ANOVA|AUROC|Gaia\s+DR4)\b"
)
JARGON_OPEN_RE = re.compile(
    r"^\s*(?:Across\s+\d+\s+[\w\s]+,\s*(?:city\+year|fixed\s+effects|regression|0/\d+\s+radon)|"
    r"After\s+\d+\s+years\s+of\s+[\w\s]+data,\s*0/\d+\s+radon|"
    r"Vortices\s+span\s+\d+\s+orders\s+of\s+magnitude|"
    r"Gamma\s*[~=])",
    re.IGNORECASE,
)

# Unexplained specialist domain nouns that fail the 2-second test unless paired with a plain-English gloss
SPECIALIST_NOUN_GLOSSES: tuple[tuple[str, re.Pattern[str], re.Pattern[str], str], ...] = (
    (
        "eddy/eddies",
        re.compile(r"\bedd(?:y|ies)\b", re.IGNORECASE),
        re.compile(
            r"\b(?:whirlpool|swirling\s+current|giant\s+ocean\s+swirl|"
            r"spinning\s+(?:ocean\s+)?current|circular\s+current)s?\b",
            re.IGNORECASE,
        ),
        "e.g., 'ocean whirlpool' or 'swirling current'",
    ),
    (
        "bathymetry",
        re.compile(r"\bbathymetr(?:y|ic)\b", re.IGNORECASE),
        re.compile(
            r"\b(?:seafloor\s+map|ocean\s+floor\s+(?:depth|map)|"
            r"underwater\s+depth|underwater\s+terrain)s?\b",
            re.IGNORECASE,
        ),
        "e.g., 'seafloor map' or 'ocean floor depth'",
    ),
    (
        "hypocenter",
        re.compile(r"\bhypocent(?:er|re)s?\b", re.IGNORECASE),
        re.compile(
            r"\b(?:underground\s+(?:quake\s+)?origin|"
            r"where\s+the\s+quake\s+starts?\s+underground|"
            r"underground\s+starting\s+point)\b",
            re.IGNORECASE,
        ),
        "e.g., 'underground quake origin'",
    ),
    (
        "karst",
        re.compile(r"\bkarst\b", re.IGNORECASE),
        re.compile(
            r"\b(?:limestone\s+caves?|sinkhole\s+terrain|"
            r"dissolved\s+limestone|porous\s+limestone)\b",
            re.IGNORECASE,
        ),
        "e.g., 'limestone cave' or 'sinkhole terrain'",
    ),
    (
        "isotropy",
        re.compile(r"\b(?:an)?isotrop(?:y|ic)\b", re.IGNORECASE),
        re.compile(
            r"\b(?:equal\s+in\s+all\s+directions|same\s+in\s+every\s+direction|"
            r"directionless|no\s+preferred\s+direction)\b",
            re.IGNORECASE,
        ),
        "e.g., 'equal in all directions'",
    ),
    (
        "Rossby",
        re.compile(r"\bRossby\b", re.IGNORECASE),
        re.compile(
            r"\b(?:Earth(?:'s)?\s+spin\s+(?:threshold|rule|balance)|"
            r"planetary\s+spin\s+(?:scale|wave))\b",
            re.IGNORECASE,
        ),
        "e.g., 'Earth's spin threshold'",
    ),
)

# Unexplained card/Post-1 stats & bureaucratic abbreviations that fail the 2-second consumer test
UNEXPLAINED_CARD_ABBREVS: tuple[tuple[str, re.Pattern[str], re.Pattern[str], str], ...] = (
    (
        "pp",
        re.compile(r"\bpp\b", re.IGNORECASE),
        re.compile(r"\bpercentage\s+points?\b", re.IGNORECASE),
        "use plain ratio lift (e.g., '2.4x MORE') or spell out 'percentage points'",
    ),
    (
        "NS",
        re.compile(r"\bNS\b"),
        re.compile(r"\b(?:not\s+statistically\s+significant|inconclusive|unclear)\b", re.IGNORECASE),
        "replace with 'UNCLEAR (inconclusive)' or 'no clear effect'",
    ),
    (
        "QoL",
        re.compile(r"\bQoL\b", re.IGNORECASE),
        re.compile(r"\bquality\s+of\s+life\b", re.IGNORECASE),
        "spell out 'quality of life'",
    ),
    (
        "mod.",
        re.compile(r"\bmod\.(?!\w)", re.IGNORECASE),
        re.compile(r"\bmoderate(?:-\w+)?\b", re.IGNORECASE),
        "spell out 'moderate' (e.g., 'moderate-need')",
    ),
    (
        "not sig.",
        re.compile(r"\bnot\s+sig\.(?!\w)", re.IGNORECASE),
        re.compile(r"\b(?:not\s+statistically\s+significant|inconclusive|unclear)\b", re.IGNORECASE),
        "replace with 'UNCLEAR (inconclusive)' or 'no clear difference'",
    ),
    (
        "interim exits",
        re.compile(r"\binterim\s+exits?\b", re.IGNORECASE),
        re.compile(r"\b(?:temporary\s+shelters?|short-term\s+shelters?)\b", re.IGNORECASE),
        "replace with 'temporary shelter'",
    ),
)

# --- Q7: Single-Story / Anti-Bloat ---
STORY_DOMAINS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "cosmology",
        re.compile(
            r"\b(?:black\s+holes?|galax(?:y|ies)|universe|dark\s+matter|big\s+bang|cosmolog\w*|quasars?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "earth_coriolis_weather",
        re.compile(
            r"\b(?:bathtubs?|drains?|toilets?|tornadoes?|hurricanes?|cyclones?|coriolis)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "seismology",
        re.compile(
            r"\b(?:earthquakes?|quakes?|foreshocks?|aftershocks?|fault\s+lines?|seismic)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "housing_policy",
        re.compile(
            r"\b(?:homelessness|shelters?|housing\s+vouchers?|permanent\s+housing)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "biomedicine",
        re.compile(
            r"\b(?:cancer|alzheimer|vaccines?|clinical\s+trials?|tumors?|antibiotics?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "ai_benchmarks",
        re.compile(
            r"\b(?:LLM|benchmark|leaderboard|sycophancy|ChatGPT|Claude|Gemini|Grok)\b",
            re.IGNORECASE,
        ),
    ),
)

# --- Hygiene (Zero Em Dashes, Zero Hashtags) ---
EM_DASH_RE = re.compile(r"\u2014")
HASHTAG_RE = re.compile(r"(?:^|\s)#[A-Za-z][A-Za-z0-9_]*")


def extract_first_sentence(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return ""
    return re.split(r"(?<=[.!?])\s+|\n+", stripped, maxsplit=1)[0].strip()


def evaluate_story(text: str, mode: str = "post") -> dict[str, Any]:
    """Run deterministic 7-Question Journalism + Original-Research Story Gate."""
    clean = text.strip()
    first_sentence = extract_first_sentence(clean)
    checks: dict[str, dict[str, Any]] = {}

    # --- Q1: The Story / 1 Takeaway ---
    has_takeaway = bool(TAKEAWAY_RE.search(clean))
    has_raw_eq = bool(RAW_EQUATION_RE.search(clean))
    q1_pass = len(clean) >= 40 and has_takeaway and not has_raw_eq
    q1_reason = (
        "Clear single takeaway/verdict present."
        if q1_pass
        else (
            "Draft is too short to form a complete takeaway."
            if len(clean) < 40
            else "Contains raw equation/scaling formula instead of a plain takeaway."
            if has_raw_eq
            else "Missing an unmistakable core takeaway or verdict statement."
        )
    )
    checks["q1_single_takeaway"] = {
        "label": "Q1: The Story / 1 Takeaway",
        "pass": q1_pass,
        "reason": q1_reason,
    }

    # --- Q2: So What? / Nut Graf ---
    has_nut_framing = bool(NUT_GRAF_FRAMING_RE.search(clean))
    has_stakes = bool(HUMAN_STAKES_RE.search(clean))
    # Require human stakes AND (nut-graf framing OR a clear takeaway tied to those stakes)
    q2_pass = has_stakes and (has_nut_framing or (has_takeaway and not has_raw_eq))
    q2_reason = (
        "Explicitly anchors why a regular person should care (human stakes / practical verdict)."
        if q2_pass
        else "Missing 'So what?' nut graf: add concrete human stakes (money, health, safety, myth-busting, or practical verdict)."
    )
    checks["q2_so_what_nut_graf"] = {
        "label": "Q2: So What? / Nut Graf",
        "pass": q2_pass,
        "reason": q2_reason,
    }

    # --- Q3: What Did I Do? (Original Research First) ---
    has_active_verb = bool(ACTIVE_RESEARCH_RE.search(clean))
    has_sample_n = bool(SAMPLE_SIZE_RE.search(clean))
    q3_pass = has_active_verb and has_sample_n
    if q3_pass:
        q3_reason = "States what the author actually tested/audited with concrete sample size N."
    elif not has_active_verb and not has_sample_n:
        q3_reason = "Missing active original-research verb ('I audited/checked/tested') AND concrete sample size N."
    elif not has_active_verb:
        q3_reason = "Missing active original-research verb ('I audited/checked/tested'); reads like a passive summary."
    else:
        q3_reason = "Missing concrete sample size N (e.g., '575,000 quakes', '5 trials', '750,000 vortices')."
    checks["q3_what_did_i_do"] = {
        "label": "Q3: What Did I Do?",
        "pass": q3_pass,
        "reason": q3_reason,
    }

    # --- Q4: Tension / ABT "But..." ---
    tension_hits = TENSION_ABT_RE.findall(clean)
    has_works_fails = bool(WORKS_VS_FAILS_RE.search(clean))
    q4_pass = has_works_fails or len(tension_hits) >= 2
    q4_reason = (
        f"Contrasts expectation/claim against real data ({len(tension_hits)} tension cues)."
        if q4_pass
        else "Flat AAA ('And, And, And') summary; add ABT 'But...' tension contrasting belief/claim vs real data."
    )
    checks["q4_tension_abt"] = {
        "label": "Q4: Tension / ABT 'But...'",
        "pass": q4_pass,
        "reason": q4_reason,
    }

    # --- Q5: Plain-English Verdict & Zero Raw Stats Jargon ---
    jargon_hits = [name for name, pat in RAW_STATS_JARGON_PATTERNS if pat.search(clean)]
    q5_pass = len(jargon_hits) == 0 and has_takeaway
    if q5_pass:
        q5_reason = "Plain-English verdict with zero raw statistical jargon."
    elif jargon_hits:
        q5_reason = (
            f"Raw stats/math jargon detected ({', '.join(jargon_hits)}); "
            "move technical metrics to Reply 1/2 and use 5th-grade English in Post 1 / Reels."
        )
    else:
        q5_reason = "Missing plain-English verdict (e.g., WORKS/FAILS, MYTH/REAL, 'the answer is still no')."
    checks["q5_plain_verdict_no_jargon"] = {
        "label": "Q5: Plain-English Verdict (Zero Stats Jargon)",
        "pass": q5_pass,
        "jargon_found": jargon_hits,
        "reason": q5_reason,
    }

    # --- Q6: Context Before Jargon ---
    q6_issues: list[str] = []
    if RADON_RE.search(clean) and not RADON_CONTEXT_RE.search(clean):
        q6_issues.append("Mentions 'radon' without 1-line plain-English context (e.g., 'radioactive gas seeping from rock').")
    if LAQUILA_RE.search(clean) and not QUAKE_WORD_RE.search(first_sentence):
        q6_issues.append("Mentions 'L'Aquila' without orienting the reader with 'earthquake/quake' in the opening sentence.")
    cold_acronyms = COLD_ACRONYM_RE.findall(first_sentence)
    if cold_acronyms:
        q6_issues.append(f"Cold-opens with unexplained acronym(s) in sentence 1: {', '.join(sorted(set(cold_acronyms)))}.")
    if JARGON_OPEN_RE.search(first_sentence):
        q6_issues.append("Cold-opens with insider stats/jargon or textbook framing before orienting a stranger.")
    for noun_label, term_re, gloss_re, suggestion in SPECIALIST_NOUN_GLOSSES:
        if term_re.search(clean) and not gloss_re.search(clean):
            q6_issues.append(
                f"Uses specialist noun '{noun_label}' without a plain-English gloss ({suggestion})."
            )
    for abbr_label, abbr_re, expand_re, suggestion in UNEXPLAINED_CARD_ABBREVS:
        if abbr_re.search(clean) and not expand_re.search(clean):
            q6_issues.append(
                f"Uses unexplained card/Post-1 abbreviation '{abbr_label}' ({suggestion})."
            )

    q6_pass = len(q6_issues) == 0
    q6_reason = (
        "Provides plain 1-line context and plain-English glosses before specialized terms."
        if q6_pass
        else " ".join(q6_issues)
    )
    checks["q6_context_before_jargon"] = {
        "label": "Q6: Context Before Jargon",
        "pass": q6_pass,
        "issues": q6_issues,
        "reason": q6_reason,
    }

    # --- Q7: Single-Story / Anti-Bloat ---
    q7_issues: list[str] = []
    domains_hit = [name for name, pat in STORY_DOMAINS if pat.search(clean)]
    if len(domains_hit) >= 2:
        q7_issues.append(
            f"Mixes unrelated story domains ({', '.join(domains_hit)}) in one draft; "
            "keep strictly 1 story / 1 takeaway per <=30s Reel or Post 1."
        )
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", clean) if p.strip()]
    if len(paragraphs) >= 2:
        nut_graf = paragraphs[1]
        is_bulleted = bool(re.search(r"(?:^|\n)\s*[-*•]\s+", nut_graf))
        if not is_bulleted:
            nut_sentences = [s for s in re.split(r"(?<=[.!?])\s+", nut_graf) if s.strip()]
            if len(nut_sentences) > 3:
                q7_issues.append(
                    f"Paragraph 2 (Nut Graf) is bloated ({len(nut_sentences)} sentences; "
                    "keep Nut Graf concise at 1-3 sentences right after the lede)."
                )
    if mode == "video":
        word_count = len(clean.split())
        if word_count > 115:
            q7_issues.append(
                f"Video script is bloated ({word_count} words; keep <=30s Reel VO concise and single-story)."
            )

    q7_pass = len(q7_issues) == 0
    q7_reason = (
        "Focused single-story arc with concise Nut Graf (no domain/myth bloat)."
        if q7_pass
        else " ".join(q7_issues)
    )
    checks["q7_single_story_anti_bloat"] = {
        "label": "Q7: Single-Story / Anti-Bloat",
        "pass": q7_pass,
        "domains_detected": domains_hit,
        "issues": q7_issues,
        "reason": q7_reason,
    }

    # --- Voice Hygiene ---
    hygiene_issues: list[str] = []
    if EM_DASH_RE.search(clean):
        hygiene_issues.append("Em dash ('\u2014') detected; replace with colon, comma, or period.")
    hashtags = HASHTAG_RE.findall(clean)
    if hashtags:
        hygiene_issues.append(f"Hashtag(s) detected ({', '.join(h.strip() for h in hashtags)}); keep 0 hashtags.")

    total_questions = len(checks)
    passed_count = sum(1 for item in checks.values() if item["pass"])
    all_q_pass = passed_count == total_questions
    verdict = "STORY_PASS" if (all_q_pass and not hygiene_issues) else "STORY_FAIL"

    return {
        "verdict": verdict,
        "mode": mode,
        "passed_count": passed_count,
        "total_questions": total_questions,
        "checks": checks,
        "hygiene_issues": hygiene_issues,
        "first_sentence": first_sentence,
    }


def _detect_judge_cli(preferred: str) -> str | None:
    if preferred != "auto":
        return preferred if shutil.which(preferred) else None
    for candidate in ("claude", "codex", "gemini"):
        if shutil.which(candidate):
            return candidate
    return None


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    return json.loads(text)


def run_llm_judge(text: str, mode: str = "post", cli: str = "auto", timeout: int = 90) -> dict[str, Any]:
    """Run optional $0 native CLI rubric judge across Q1-Q7."""
    chosen = _detect_judge_cli(cli)
    if not chosen:
        return {"status": "unavailable", "error": f"No native judge CLI found for '{cli}'."}

    prompt = (
        "You are a strict science-journalism editor (AP + Nature News + Veritasium standards). "
        f"Evaluate this {mode} draft on 7 binary questions. Return ONLY valid JSON with keys:\n"
        "q1_single_takeaway, q2_so_what_nut_graf, q3_what_did_i_do, q4_tension_abt, "
        "q5_plain_verdict_no_jargon, q6_context_before_jargon, q7_single_story_anti_bloat "
        "(each an object with boolean 'pass' and short 'reason'), "
        "plus boolean 'overall_pass' (true only if all 7 pass) and string 'one_line_fix'.\n\n"
        "Rules:\n"
        "- Q1: One unmistakable core takeaway a reader remembers.\n"
        "- Q2: Explicitly answers 'So what? Why should a regular person care?' (stakes, money, health, myth-busting, verdict).\n"
        "- Q3: States what the author actually tested/audited on real data (active verb + sample size N).\n"
        "- Q4: Contrasts what people believed/claimed against what the real data found (ABT 'But...').\n"
        "- Q5: Plain 5th-grade English verdict with ZERO raw stats jargon (p=, AUROC, R^2, log1p, fixed effects, Ro).\n"
        "- Q6: Gives 1-line context and plain-English glosses before specialized nouns (eddy, bathymetry, hypocenter, karst, isotropy).\n"
        "- Q7: Strictly 1 story / 1 domain per <=30s Reel or Post 1 with a concise 1-3 sentence Nut Graf (no cramming unrelated myths).\n\n"
        f"DRAFT:\n{text.strip()}\n"
    )

    if chosen == "claude":
        cmd = ["claude", "-p", prompt]
    elif chosen == "codex":
        cmd = ["codex", "exec", prompt]
    else:
        cmd = ["gemini", "-p", prompt]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (subprocess.TimeoutExpired, OSError) as exc:
        return {"status": "error", "cli": chosen, "error": str(exc)}

    if proc.returncode != 0:
        return {
            "status": "error",
            "cli": chosen,
            "error": (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()[:300],
        }

    try:
        parsed = _extract_json_object(proc.stdout)
        return {"status": "ok", "cli": chosen, "result": parsed}
    except (json.JSONDecodeError, ValueError) as exc:
        return {
            "status": "parse_error",
            "cli": chosen,
            "error": str(exc),
            "raw_excerpt": proc.stdout.strip()[:300],
        }


def extract_draft_text(
    draft_text: str | None = None,
    draft_path: str | None = None,
    draft_json: str | None = None,
) -> str | None:
    if draft_text:
        return draft_text.strip()
    if draft_path:
        return Path(draft_path).read_text(encoding="utf-8").strip()
    if draft_json:
        data = json.loads(Path(draft_json).read_text(encoding="utf-8"))
        if isinstance(data, list) and data:
            first = data[0]
            if isinstance(first, dict):
                return str(first.get("text") or first.get("body") or first.get("script") or "").strip()
            return str(first).strip()
        if isinstance(data, dict):
            post_1 = data.get("post_1")
            if isinstance(post_1, dict) and post_1.get("text"):
                return str(post_1["text"]).strip()
            if isinstance(post_1, str) and post_1.strip():
                return post_1.strip()
            posts = data.get("posts")
            if isinstance(posts, list) and posts:
                first_post = posts[0]
                if isinstance(first_post, dict) and first_post.get("text"):
                    return str(first_post["text"]).strip()
                if isinstance(first_post, str) and first_post.strip():
                    return first_post.strip()
            return str(data.get("post1") or data.get("text") or data.get("script") or "").strip()
    return None


def print_report(report: dict[str, Any], llm_report: dict[str, Any] | None = None) -> None:
    print(f"=== STORY GATE: {report['verdict']} ({report['passed_count']}/{report['total_questions']}) ===")
    for item in report["checks"].values():
        tag = "PASS" if item["pass"] else "FAIL"
        print(f"  [{tag}] {item['label']}: {item['reason']}")
    if report["hygiene_issues"]:
        print("Hygiene Issues:")
        for issue in report["hygiene_issues"]:
            print(f"  [FAIL] {issue}")
    if llm_report is not None:
        print("\n=== LLM JUDGE RUBRIC ===")
        if llm_report.get("status") == "ok":
            res = llm_report["result"]
            print(f"  CLI: {llm_report['cli']} | overall_pass={res.get('overall_pass')}")
            if res.get("one_line_fix"):
                print(f"  Fix: {res['one_line_fix']}")
        else:
            print(f"  Status: {llm_report.get('status')} ({llm_report.get('error', '')})")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Enforce the 7-Question Journalism + Original-Research Story Gate on Post 1 or video scripts."
    )
    parser.add_argument("--draft", help="Path to plain-text draft (Post 1 or video script).")
    parser.add_argument("--draft-text", help="Inline draft text to audit.")
    parser.add_argument("--draft-json", help="Path to launch thread JSON (audits Post 1).")
    parser.add_argument("--mode", choices=("post", "video"), default="post", help="Draft format (default: post).")
    parser.add_argument("--llm-judge", action="store_true", help="Also run optional $0 native CLI rubric judge.")
    parser.add_argument(
        "--judge-cli",
        choices=("auto", "claude", "codex", "gemini"),
        default="auto",
        help="Native CLI to use with --llm-judge (default: auto).",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Output structured JSON.")
    parser.add_argument("--strict", action="store_true", help="Exit with code 2 if verdict is STORY_FAIL.")
    args = parser.parse_args()

    text = extract_draft_text(args.draft_text, args.draft, args.draft_json)
    if not text:
        parser.error("Provide one of --draft, --draft-text, or --draft-json with non-empty text.")

    report = evaluate_story(text, mode=args.mode)
    llm_report = run_llm_judge(text, mode=args.mode, cli=args.judge_cli) if args.llm_judge else None

    final_verdict = report["verdict"]
    if llm_report and llm_report.get("status") == "ok":
        if not llm_report["result"].get("overall_pass", False):
            final_verdict = "STORY_FAIL"

    payload: dict[str, Any] = dict(report)
    if llm_report is not None:
        payload["llm_judge"] = llm_report
        payload["verdict"] = final_verdict

    if args.as_json:
        print(json.dumps(payload, indent=2))
    else:
        print_report(report, llm_report)

    if args.strict and final_verdict != "STORY_PASS":
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
