# Story Gate: Empirical Journalism, Science-Communication & Short-Form Storytelling Audit

**Date:** December 28, 2026  
**Enforcement Tool:** `tools/story_gate.py` (wired into `tools/lede_audit.py`)  
**Companion Doc:** `docs/VIRAL_MICRO_HOOKS_AND_LEDE_SCORER.md`

---

## 1. Why This Gate Exists

Picking a high-TAM topic (Layer 1) and surfacing the best micro-hook (Layer 2) still fail if the opening post or 30-second video reads like an academic abstract, a textbook summary, or an insider jargon dump. This document synthesizes four independent bodies of evidence into a single enforceable **6-Question Story Gate** (`tools/story_gate.py`):

1. Classic journalism structure (AP, Wall Street Journal, New York Times)
2. Science communication frameworks (Randy Olson's ABT, COMPASS Message Box, *Nature* / *Science* / *Quanta Magazine*)
3. Short-form visual science storytelling (Veritasium, 3Blue1Brown, Cleo Abram)
4. Empirical performance data from a 426-post verified X corpus (`N = 426`, 79 external accounts, 335 posts >= 100K views, 110 >= 1M views) and a multi-platform account backtest (`N = 42` X posts, `N = 35` IG Reels, `N = 35` TikToks).

---

## 2. Synthesis of Proven Storytelling Frameworks

### 2.1 Classic Journalism (AP, WSJ, NYT)
- **Inverted Pyramid (AP):** Put the most important finding first, supporting evidence second, and technical methodology last. A reader who stops after line 1 still gets the verdict.
- **5 Ws + H (Who, What, Where, When, Why, How):** Orient a stranger immediately. Never force a reader to guess who did what, where the data came from, or why it happened.
- **The Nut Graf (WSJ / NYT):** Immediately after the opening hook, include a 1-2 sentence "kernel" paragraph that explicitly answers **"So what? Why should I care?"** A narrative hook without a nut graf leaves readers asking why they are reading.
- **Single Takeaway Rule:** Every story has one unmistakable core takeaway. Multi-topic bundles dilute comprehension and shares.

### 2.2 Science Journalism & Communication
- **Randy Olson's ABT ("And, But, Therefore"):** Scientists default to **AAA ("And, And, And")**, piling up facts in a flat list that causes audiences to tune out. Effective science stories use **ABT**:
  - **And:** Establish shared context or a familiar belief.
  - **But:** Introduce the contradiction, gap, or real-data collision.
  - **Therefore:** Deliver the consequence, test, or unmistakable verdict.
- **COMPASS Message Box:** Organizes research around the audience rather than the methodology: **Issue -> Problems -> So What? -> Solutions -> Benefits**. The "So What?" quadrant is non-negotiable for non-peer readers.
- ***Nature* News, *Science*, & *Quanta Magazine* Lede Rules:**
  - Avoid the "dictionary lede" ("Since the dawn of time...") and the "data dump" (leading with regression coefficients or equations).
  - Put **context before jargon**: explain an unfamiliar concept (e.g., radon gas) in one plain line before citing measurements.
  - Use active verbs and human stakes first; move statistical machinery to deeper sections.

### 2.3 Short-Form Visual / Viral Science (YouTube, Reels, X)
- **Veritasium (Derek Muller):** Start with a widely held belief or intuitive misconception, open a **curiosity gap** that proves the viewer's mental model might be wrong, test it against reality, and close the loop with a clear verdict.
- **3Blue1Brown (Grant Sanderson):** Frame abstract math/physics as a concrete visual puzzle or paradox rather than a formula. Manage cognitive load so visuals carry the structure while narration stays plain.
- **Cleo Abram:** Open with a relatable human question or high-stakes visual, show what was actually investigated, hit real-world friction, and land an unmistakable takeaway.

### 2.4 Empirical Corpus & Multi-Platform Backtest Findings
Cross-referencing the `N = 426` verified viral X corpus and multi-platform channel backtests reveals five hard rules:
1. **Original research first (<= 3 seconds):** Lead with what the author actually tested or audited on real data ("I audited 575,000 real quakes"), never a generic textbook summary.
2. **Plain-English verdict (`WORKS` vs `FAILS`, `MYTH` vs `REAL`):** Answer "does it work or is it true?" in 5th-grade English on Post 1, Card 1, and Reels. Move `p`-values, `AUROC`, `R^2`, `log1p`, and fixed effects to Reply 1 or the repository.
3. **Statement/verdict opener beats bare engagement bait:** Across `N = 426` high-reach posts, **98.6% (`420/426`)** open with a statement, concrete claim, or verdict (0/426 ask a bare engagement-bait question).
4. **Zero hashtags, zero em dashes, zero PR slop:** Across `N = 426`, hashtags appear **0.0% (`0/426`)** of the time. Human accounts use em dashes **1.6%** of the time vs **24.3%** for corporate PR accounts (a 15x corporate-PR tell).
5. **Channel & format discipline:** Among non-lab eval accounts (`n = 227`), native video outperforms static photos by **1.57x median views** and **2.02x median bookmarks (`0.38` BM/Like)**. On Instagram Reels, visual cinema earns **3.59x median views** over text-heavy slides (`1,621` vs `452`).

---

## 3. The 6-Question Story Gate (`tools/story_gate.py`)

Every Post 1 draft or short-form video voiceover script must pass all 6 questions plus hygiene checks (zero em dashes, zero hashtags):

| ID | Question | What It Enforces | Deterministic Check |
|---|---|---|---|
| **Q1** | **The Story / 1 Takeaway** | One unmistakable core takeaway a reader remembers. | Clear verdict/takeaway statement; rejects raw equation/scaling-law dumps (`Gamma ~ R^1.18`). |
| **Q2** | **So What? / Nut Graf** | Explicitly answers why a regular person should care (stakes, money, health, safety, myth-busting, or practical verdict). | Requires concrete human stakes or practical-relevance anchor; rejects dry technical-metric-only copy. |
| **Q3** | **What Did I Do?** | States what the author actually tested/audited on real data. | Requires active investigation verb ("I audited", "I checked", "I tested") plus concrete sample size `N`. |
| **Q4** | **Tension / ABT "But..."** | Contrasts what people believed/claimed against what the real data found. | Requires belief-vs-data contradiction or contrast markers (`claimed`, `despite`, `myth`, `works` vs `fails`, `false alarms`, `still no`); rejects flat AAA lists. |
| **Q5** | **Plain-English Verdict** | Answers "does it work / is it true?" in 5th-grade English with zero raw stats jargon. | Hard-rejects `p=`, `AUROC`, `R^2`, `log1p`, `fixed effects`, `Ro =`, `Rossby`, `OLS`, `Spearman`, `95% CI`; requires plain verdict language. |
| **Q6** | **Context Before Jargon** | Gives 1-line plain context so a stranger is never asking "what is this person talking about?" | Rejects unexplained specialized terms (e.g., `radon` without explaining it is radioactive gas from rock), unexplained cold-open acronyms (`INGV`, `HUD PIT`), and unexplained local event names. |

---

## 4. Real Before/After Examples

| Study | Before (FAIL) | Why It Failed | After (PASS) |
|---|---|---|---|
| **Vortices** | *"Vortices span 31 orders of magnitude... Gamma ~ R^1.18 across 31 orders, with Rossby number Ro = 1 separating storms from galaxies."* | Textbook AAA summary, raw scaling equation (`Gamma ~ R^1.18`, `Ro = 1`), no "I checked", no myth/stakes. | *"Viral headlines claim the universe spins one way inside a black hole, and people still argue if Earth's spin controls bathtubs and tornadoes. I checked 750,000 real vortices to test every one. Bathtub drains: myth... 667,944 galaxies spin 50-50: black hole universe, myth."* |
| **L'Aquila Quakes** | *"After 21 years of Italian earthquake data, 0/7 radon stations beat weather or chance... Across 15,561 radon station-days and 257,387 INGV quakes, the same swarm rule also missed Amatrice 2016."* | Cold-open with unexplained `radon` and `INGV`, no "I checked", no clear "Can anyone predict earthquakes?" nut graf. | *"After the 2009 L'Aquila quake, Italy convicted 6 scientists of manslaughter (later acquitted) while an amateur claimed radon gas predicted it. Can anyone actually predict big earthquakes? I checked 575,000+ real quakes... The answer is still no. Radon is a radioactive gas seeping from rock..."* |
| **Homelessness** | *"Across 408 US regions (2007-2025), city+year fixed effects turn the naive permanent-bed link (+0.12) to null (+0.02, p=0.26)."* | Raw econometrics jargon (`city+year fixed effects`, `p=0.26`), no "I audited", no plain-English scorecard. | *"Does homelessness spending actually work? I audited 18 years of US data, 5 randomized trials (6,037 people), and California's $24B audit. Here is the scorecard of what works and what doesn't: WORKS: Permanent housing + vouchers... FAILS: Temporary shelters..."* |

---

## 5. CLI Usage

```bash
# Run deterministic 6-question Story Gate on a draft file or text
python3 tools/story_gate.py --draft-text "Does homelessness spending actually work? I audited..." --strict

# Audit Post 1 inside a launch thread JSON
python3 tools/story_gate.py --draft-json launch_v2/x_thread_v2.json --strict --json

# Run with optional $0 native CLI LLM judge rubric (auto-detects claude / codex / gemini)
python3 tools/story_gate.py --draft-json launch_v2/x_thread_v2.json --llm-judge --strict

# Run combined Layer 2 (40-pt Micro-Hook) + Layer 3 (6-Question Story Gate) via lede_audit.py
python3 tools/lede_audit.py --findings findings.json --draft-json launch_v2/x_thread_v2.json --strict
```
