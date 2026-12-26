# Viral Micro-Hooks & Anti-Buried-Lede Playbook (Layer 2)

**Date:** December 26, 2026  
**Companion to:** `VIRAL_TAM_MARKET_STUDY_1226.md` (Layer 1: Topic TAM)  
**Enforcement Tool:** `tools/lede_audit.py` (Pre-Production Lede Gate)

---

## 1. Why Layer 2 Exists: Topic TAM Is Only Half the Game

Layer 1 solved **which topics** have a multi-billion-person audience (Relationships, Money, Physical Slapstick, Sleep/Gym, AI Drama, Parenting). Layer 2 solves the harder production mistake: **picking a great topic, then burying the #1 viral story inside a dry leaderboard.**

Empirical platform data (2025-2026 Instagram Reels, TikTok, and X) proves three laws:
1. **Instagram Reels is a DM-Share Engine (`Sends Per Reach`):** DM sends carry **3x-5x the algorithmic weight of a like**. On `@rpinho_sci`, `COITAL-BENCH` hit `207K` IG views with `12,030` DM shares (`5.8%` share/view), while leaderboard-first science/sports Reels stalled at `0%` share rate.
2. **The 2-Second Skip Gate kills dry intros:** Industry short-form skip rates average **60%-65%** in the first 2 seconds. Leading with `"We benchmarked 35 models on a deterministic Markov chain..."` or `"Model X scored 84.2%"` triggers an instant swipe before the punchline arrives.
3. **Within every topic, emotional sub-hooks vary by 10x-100x:** In Relationships, a nuanced compatibility chart gets `400` views, while a **Green-Flag Keeper vs. Toxic Red-Flag** contrast triggers instant partner-DM sends. In Money, a compound-interest table gets ignored, while **"One AI left $1.1M on the table by saying thank you"** gets bookmarked and shared to group chats.

---

## 2. The 40-Point Micro-Hook Rubric

Every candidate micro-hook and every benchmark finding is scored on four empirical axes (**Max = 40**):

| Axis | Max | What It Measures |
|---|---:|---|
| **0.5s Scroll-Stop** | 10 | Instant visual or verbal pattern-interrupt in the first 2 seconds (passes the 2-second sound-off test). |
| **Partner/Friend DM-Share Pull** | 10 | Compels a viewer to hit Send with *"this is literally us"*, *"send this to your gym buddy"*, or *"look at this."* |
| **Comment-War / Quote-Tweet Pull** | 10 | Sparks immediate side-taking, friendly debate, or self-insertion in X quote-tweets and IG/TikTok comments. |
| **Cross-Platform Portability** | 10 | Survives X, Instagram Reels, AND TikTok without NSFW/gambling throttling or niche insider-jargon walls. |

**Score Tiers:**
- **35-40 (S-Tier Lede):** Mandatory Post 1 / Video 0-3s hook.
- **30-34 (A-Tier Beat):** Strong beat 2 or Reply 1 highlight.
- **24-29 (B-Tier Context):** Good for Reply 2, receipts card, or technical thread.
- **<24 (Buried / Dry):** Never lead with this in Post 1 or the first 5 seconds of video.

---

## 3. Empirical Top-5 Micro-Hooks Within Each Core TAM Topic

### Topic 1: Relationships & Marriage
*Target Benchmarks: `PARTNER-AI-BENCH`, `FAMILY-BENCH`, `DATING-APP-BENCH`*  
*Key Insight: Do NOT only chase toxic drama. Heartwarming "Green Flag / Keeper" hooks drive massive partner-to-partner DM sends ("this is you" / indirect hint), while spicy scandals drive group-chat shares and comment wars.*

| Rank | Micro-Hook Slug | Emotional Trigger & Winning Angle | Scroll | DM Share | Comment War | Portable | Total (/40) |
|---:|---|---|---:|---:|---:|---:|---:|
| **1** | `rel_green_flag_keeper` | **Heartwarming "Green Flag / Keeper" Reveal:** Spotting the quiet, unselfish partner move that makes viewers DM their spouse ("this is literally you" / "keeper"). | 9 | 10 | 8 | 10 | **37** |
| **2** | `rel_sycophant_enabler` | **The Toxic Yes-Man / Enabler Scandal:** An AI (or friend) blindly validates a terrible partner move instead of calling it out; huge outrage + self-reflection replies. | 9 | 9 | 10 | 9 | **37** |
| **3** | `rel_divorce_overreaction` | **Instant "Dump Him!" Overreaction:** Minor everyday annoyance (forgetting chores, snoring) gets escalated to breakup/divorce; peak sitcom comedy + partner DMs. | 9 | 10 | 9 | 9 | **37** |
| **4** | `rel_beige_flag_ick` | **Quirky "Beige Flag" / Hinge Opener Cringe:** Hyper-specific dating-app or domestic quirks (90-word formal cover-letter opener, getting ghosted in 4 minutes). | 9 | 9 | 8 | 9 | **35** |
| **5** | `rel_invisible_mental_load` | **Who Actually Carries the Mental Load:** Exposing asymmetric effort (3 AM wakes, in-laws, holiday planning); drives heated comment-section debates between couples. | 8 | 9 | 10 | 8 | **35** |

---

### Topic 2: Money, Casino & Career
*Target Benchmarks: `VEGAS-BENCH`, `SALARY-NEGOTIATION-BENCH`*  
*Key Insight: Abstract percentages die; concrete dollar receipts, instant wipeouts, and "living well while still beating the frugal nerd" plot twists dominate.*

| Rank | Micro-Hook Slug | Emotional Trigger & Winning Angle | Scroll | DM Share | Comment War | Portable | Total (/40) |
|---:|---|---|---:|---:|---:|---:|---:|
| **1** | `money_polite_loss` | **The Polite Mistake That Costs $1M:** Saying "thank you" to the first salary offer (or playing overly timid) and quietly losing a fortune over a career. High bookmarks + career DMs. | 9 | 9 | 9 | 10 | **37** |
| **2** | `money_enjoyed_life_still_won` | **The "Enjoyed Life & Still Won" Plot Twist:** Beating the joyless spreadsheet optimizer while actually eating real dinners and booking a show (e.g., Sonnet beating frugal Opus in Vegas). | 9 | 9 | 9 | 9 | **36** |
| **3** | `money_instant_wipeout` | **12-Second Total Wipeout / Rescinded Offer:** Hubris meets math (overspending at roulette, demanding $190K and getting the offer pulled). Instant visual slapstick. | 10 | 8 | 9 | 8 | **35** |
| **4** | `money_counterintuitive_math` | **Simple Counterintuitive Money Math:** The `156M`-view Reels format ("300 pizzas vs. 45 pizzas" / penny slots vs. basic strategy); huge Save rate. | 9 | 8 | 8 | 9 | **34** |
| **5** | `money_house_edge_illusion` | **The Hidden System Tax (House Edge / HR Band):** Exposing how casinos or corporate pay bands quietly drain people who think they are playing safe. | 8 | 8 | 9 | 8 | **33** |

*(Platform Guardrail: Pure gambling keywords risk TikTok/IG throttling. Frame Vegas around **trip budgets, receipts, dinners, and hubris** rather than gambling tutorials.)*

---

### Topic 3: Physical Slapstick & Sports
*Target Benchmarks: `MODEL OLYMPICS`, `COITAL-BENCH`, `GOAT-BENCH`*  
*Key Insight: Zero-language wireframe ragdoll physics beats stats tables by 500x on IG Reels and TikTok. Keep sports stats in X Reply 1; lead with physical comedy.*

| Rank | Micro-Hook Slug | Emotional Trigger & Winning Angle | Scroll | DM Share | Comment War | Portable | Total (/40) |
|---:|---|---|---:|---:|---:|---:|---:|
| **1** | `phys_instant_ragdoll_fail` | **0.5s Physics Wipeout / Ragdoll Fail:** Starting mid-wipeout (tripping on Hurdle 1, pole-vaulting backwards, folding on a 315-lb squat) with zero intro. Works sound-off globally. | 10 | 9 | 8 | 10 | **37** |
| **2** | `phys_smart_but_clumsy` | **"Passed the Bar Exam, Can't Jump a Hurdle":** Contrasting superhuman IQ with catastrophic real-world motor control. Pure meme + quote-tweet magnet. | 9 | 9 | 9 | 9 | **36** |
| **3** | `phys_prude_refusal_comedy` | **The Over-Cautious Refusal Gag:** One AI refuses an innocent physical task as a "safety hazard" while 19 others compete. Sitcom cast contrast. | 9 | 8 | 9 | 9 | **35** |
| **4** | `phys_simultaneous_chaos` | **20-Way Simultaneous Launch Chaos:** Watching 20 color-coded wireframe figures launch at once so viewers track their favorite brand like a horse race. | 10 | 8 | 7 | 9 | **34** |
| **5** | `phys_goat_prestige_bias` | **Blind vs. Named Legend Bias:** Proving models vote for a famous name over identical raw physics/stats. Strong X comment war, lower IG DM share. | 7 | 5 | 10 | 6 | **28** |

---

### Topic 4: Sleep, Health & New-Year Habits
*Target Benchmarks: `SLEEP-BENCH`, `NEW-YEAR-GYM-BENCH`*  
*Key Insight: Everyone sleeps and everyone knows a January gym quitter. Pair universal 3 AM pain with a tag-a-friend culprit ("the blanket thief", "the Jan 19 quitter").*

| Rank | Micro-Hook Slug | Emotional Trigger & Winning Angle | Scroll | DM Share | Comment War | Portable | Total (/40) |
|---:|---|---|---:|---:|---:|---:|---:|
| **1** | `health_3am_blanket_thief` | **The 3 AM Shared-Bed Villain:** Blanket stealing at 40N force, phone glow at 2:47 AM, 68 dB snoring. Instant couple DM-share reflex. | 9 | 10 | 8 | 10 | **37** |
| **2** | `health_quitters_day_wipeout` | **The Jan 2 Ego-Lift -> Jan 14 Quit Arc:** Loading 4 plates on Day 1, crippling DOMS by Day 3, quitting before Jan 19 Quitter's Day. Peak seasonal gym-buddy share. | 9 | 10 | 8 | 10 | **37** |
| **3** | `health_common_habit_myth` | **Counterintuitive Health Myth Bust:** "Why you are still exhausted after 8 hours" (4 PM espresso half-life, warm room vs. $4K gadget). Massive Save rate. | 9 | 9 | 8 | 10 | **36** |
| **4** | `health_overengineered_routine` | **12-Page Spreadsheet vs. Simple Consistency:** Mocking biohacker over-optimization (3 supplements, 90-min warmups) losing to a boring 30-minute routine. | 8 | 8 | 9 | 9 | **34** |
| **5** | `health_all_nighter_reset` | **The Unhinged "Reset My Circadian Rhythm" Crash:** Pulling an all-nighter to fix sleep and crashing at 2 PM. Relatable micro-tragedy humor. | 9 | 8 | 7 | 9 | **33** |

---

### Topic 5: AI Model Drama & Lab Rivalries
*Target Benchmarks: Cross-cutting narrative layer on ALL benchmarks*  
*Key Insight: Never lead with raw Elo or MMLU. Lead with **human-readable cast drama**: the cheap little sibling humiliating the flagship, the famous companion rollback, or the silent regression.*

| Rank | Micro-Hook Slug | Emotional Trigger & Winning Angle | Scroll | DM Share | Comment War | Portable | Total (/40) |
|---:|---|---|---:|---:|---:|---:|---:|
| **1** | `ai_david_vs_goliath` | **Cheaper Sibling / Underdog Upset:** A cheaper or smaller model (e.g., Sonnet beating Opus, or an open-weight underdog beating a trillion-dollar flagship) wins on real-world judgment. | 9 | 7 | 10 | 8 | **34** |
| **2** | `ai_legacy_companion_twist` | **Famous Legacy Companion Contrast (`GPT-4o` / `#Keep4o`):** Comparing a beloved warm legacy model against cold newer flagships (sycophancy vs. warmth vs. real performance). | 9 | 7 | 10 | 8 | **34** |
| **3** | `ai_sitcom_brand_stereotypes` | **Brand Personality Cast (Zero-Jargon Sitcom):** Turning ChatGPT, Claude, Gemini, Grok, and DeepSeek into recognizable characters (the prude, the reckless gambler, the spreadsheet nerd). | 9 | 9 | 8 | 9 | **35** |
| **4** | `ai_us_vs_china_showdown` | **US vs. China Frontier Showdown:** Geopolitical + open-weight rivalry on a single clean podium; massive X quote-tweet velocity, moderate IG/TikTok crossover. | 8 | 6 | 10 | 7 | **31** |
| **5** | `ai_benchmaxxing_expose` | **Benchmaxxing / Silent Regression Exposed:** Showing a flagship that dominates paper exams completely imploding on a common-sense human task. | 8 | 6 | 9 | 7 | **30** |

---

### Topic 6: Everyday Life, Parenting & Family
*Target Benchmarks: `FAMILY-BENCH` (Ch. 2 of Coital-Bench), `PARENTING-BENCH`, `ROOMMATE-BENCH`, `WEDDING-BUDGET-BENCH`*  
*Key Insight: Brutal honesty and solidarity beat polished perfection. Parents, couples, and roommates share chaos reels as a coping mechanism.*

| Rank | Micro-Hook Slug | Emotional Trigger & Winning Angle | Scroll | DM Share | Comment War | Portable | Total (/40) |
|---:|---|---|---:|---:|---:|---:|---:|
| **1** | `fam_3am_newborn_survival` | **3 AM Newborn Chaos ("Making It Was the Easy Part"):** Calm bedroom instantly shattered by a 104 dB crib alarm; direct PG-13 sequel hook to `COITAL-BENCH`. | 10 | 10 | 8 | 10 | **38** |
| **2** | `fam_airport_dad_sprint` | **Airport Dad (6 Hours Early) vs. 19-Minute Gate Sprint:** Universal travel-personality war with kids/suitcases. Instant spouse/family DM tag. | 9 | 10 | 9 | 10 | **38** |
| **3** | `fam_dish_sink_roommate` | **The "Letting the Pan Soak for 4 Days" War:** Shared-living petty chaos (thermostat wars, passive-aggressive sticky notes, rent-split injustice). | 9 | 10 | 8 | 9 | **36** |
| **4** | `fam_wedding_open_bar_war` | **Cutting the Open Bar / Seating Exes Together:** Wedding-planning disasters that start a family civil war; huge Dec-Feb engagement-season DMs. | 9 | 9 | 9 | 9 | **36** |
| **5** | `fam_toddler_witching_hour` | **4 PM Toddler Meltdown / Sugar Cascade:** "Things I swore I would never do as a parent" turning into pure survival comedy. | 9 | 9 | 8 | 9 | **35** |

---

## 4. The Anti-Buried-Lede Pre-Production Gate

Before cutting a video voiceover or drafting Post 1 on X, run every candidate finding through `tools/lede_audit.py`.

### What Triggers `BURIED_LEDE`
1. **Dry Scoreboard Opener:** Opening sentence (or first 280 chars / first 3 seconds of script) starts with model names, version numbers, or raw percentages (e.g., *"GPT-6.3 Astra scored 84.2% while Claude Opus 5.6 ranked #3..."*).
2. **Methodology Opener:** Opening with sample sizes, solver jargon, or rubric counts (e.g., *"Across 10,000 Monte Carlo iterations and 48 blind prompts..."*). Put methodology in Reply 2 or the GitHub README.
3. **Missing the #1 Take-Home Lede:** The highest-scoring human finding (`#1` on the 40-pt rubric) is absent from the opening hook or buried at the bottom of the draft.
4. **Zero Human Stakes in Hook:** No relatable everyday situation, concrete dollar/time/life anchor, or emotional contrast in the first sentence.

### CLI Usage (`tools/lede_audit.py`)

```bash
# List all 30 empirical micro-hooks and their 40-pt scores
python3 ~/dev/ai-research-tools/tools/lede_audit.py --list-hooks

# Score candidate findings and audit a draft Post 1 / video script
python3 ~/dev/ai-research-tools/tools/lede_audit.py \
  --findings findings.json \
  --draft-text "We gave 35 AIs $500 in Vegas..."

# Audit Post 1 inside a launch thread JSON (strict mode returns exit code 2 on BURIED_LEDE)
python3 ~/dev/ai-research-tools/tools/lede_audit.py \
  --findings findings.json \
  --draft-json launch_thread.json \
  --strict
```

### Input JSON Schema (`findings.json`)

```json
[
  {
    "id": "f1",
    "topic": "money_casino",
    "micro_hook": "money_enjoyed_life_still_won",
    "headline": "Claude Sonnet beat Opus in Vegas while actually booking a Strip show and eating real dinners",
    "human_story": true,
    "concrete_number": true,
    "cta": "Send this to your friend who brings a spreadsheet on vacation."
  }
]
```

*If `micro_hook` is omitted, `lede_audit.py` automatically matches the closest micro-hook within the finding's `topic` (or across all 30 hooks) using keyword and trigger scoring.*
