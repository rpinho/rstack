# Reply-Guy Blitz SOP (`<your-x-handle>`)

Targeted, value-adding reply distribution on X/Twitter after a verified discovery is live on `<your-x-handle>`. Find threads in the logged-in Chrome browser, with no paid API reads. Post through the X posting route in [SKILL.md](../SKILL.md).

## Hard Pre-Flight Conditions

0. **Owner's Request:** Run a blitz only when the owner asks for it for this launch. At most 5 replies, at least 3 minutes apart, each with an `xlint.py` PASS. A pause on autonomous background replies stays in place; a requested blitz doesn't lift it.
1. **Live Root Post:** Confirm the discovery's root thread is live on `<your-x-handle>` and copy its exact native URL: `https://x.com/<your-x-handle>/status/<ID>`.
2. **Topic Social Embargoes:** NEVER run a blitz on an embargoed topic (`~/.config/rstack/embargo.txt`) unless the owner explicitly gives a green light (enforced by `blitz_lint.py`).
3. **On-Topic Only:** Every target thread must be genuinely about the same scientific phenomenon, instrument, or dataset. Never spam unrelated viral posts, politics, or tragedies.

## Step 1 — Run 3 Targeted Search Queries in Chrome

Open X Search in the logged-in Chrome session and run **3 distinct, on-topic queries** (check both **Top** and **Latest** tabs):

1. **Phenomenon query** (e.g., `"circumbinary" OR "Tatooine planet" OR "two suns"`)
2. **Survey / instrument query** (e.g., `"Gaia DR4" OR "TESS" OR "JWST"` + topic keyword)
3. **Community / explainer query** (e.g., high-signal astronomy/physics accounts discussing the exact anomaly or paper)

## Step 2 — Filter for High-Reach, High-Signal Target Threads

Select **up to 5 target posts** that meet all of these criteria:
- Posted within the last 6 hours, ideally the last 2.
- High-reach or domain-relevant account (active astronomers, science communicators, physics educators, telescope builders, or space news accounts with real engagement).
- Distinct authors (do not reply twice to the same author in one blitz).
- Clear conversational hook where our finding directly answers a question, adds a fresh data point, or extends the exact point being discussed.

## Step 3 — Draft Unique, Non-Slop Replies

Write completely distinct replies (one per target thread):
- **Strict `"I"` voice:** Never `"we"`, `"our"`, or `"us"`.
- **Humble, grounded tone:** Match the tone benchmark accounts listed in your local sidecar (pick 1-2 calm, expert accounts whose replies you admire) — no hype, no exclamation marks, no em-dashes, no hashtags, no emojis, no AI-slop antithesis (`"isn't X, it's Y"`).
- **Specific to the parent post:** Reference the actual detail the author raised — never paste a generic blurb.
- **Native X link only:** When linking our discovery, link ONLY `https://x.com/<your-x-handle>/status/<ID>` so X keeps traffic native (never drop external GitHub/Zenodo URLs into casual blitz replies).
- **Length:** `<= 240` characters with a link, `<= 160` without.

Save the drafts to a temporary JSON file (e.g., `candidates.json`):

```json
[
  {
    "target_handle": "@example_astro",
    "target_url": "https://x.com/example_astro/status/1234567890",
    "text": "I ran into a similar pattern scanning Gaia DR4 and turned up a strong candidate here: https://x.com/<your-x-handle>/status/9999999999"
  }
]
```

## Step 4 — Mandatory `blitz_lint.py` Gate

Run the linter BEFORE posting a single reply:

```bash
python3 ~/.codex/skills/science-outreach/scripts/blitz_lint.py candidates.json
```

`blitz_lint.py` enforces:
- `xlint.py --reply` on every reply (`"I"` voice, anti-slop, length `<= 240`, no em-dash/emoji/hashtag/exclamation).
- **Pairwise uniqueness:** Blocks copy-pasted or near-duplicate replies via unigram and bigram Jaccard similarity checks.
- **Native X-link rule:** Blocks external non-X URLs, and fails any reply without a native `x.com/<handle>/status/<id>` link. For replies that carry no link on purpose (the visual loops below), pass `--allow-no-link`.
- **Embargo guard:** Blocks any embargoed topic unless `--allow-embargo TOPIC` is explicitly passed.

Do not post until `blitz_lint.py` exits `0`.

## Step 5 — Post & Verify HTTP 200

1. Open each target post, confirm the thread context still makes sense, and post the exact lint-passed reply through the X posting route in [SKILL.md](../SKILL.md): (1) `xurl -u <your-x-handle>`, (2) `x-route` / `grok-post`, (3) Chrome. Leave at least 3 minutes between replies.
2. Copy each live reply URL (`https://x.com/<your-x-handle>/status/<REPLY_ID>`).
3. Verify each live reply loads cleanly (HTTP 200 / visible in thread).

## Step 6 — Log to `blitz_log.jsonl`

Append one JSON line per posted reply to `~/.codex/skills/science-outreach/blitz_log.jsonl`:

```json
{"timestamp_utc": "2026-12-14T14:00:00Z", "campaign": "tatooine_circumbinary", "root_url": "https://x.com/<your-x-handle>/status/...", "target_handle": "@example_astro", "target_url": "https://x.com/example_astro/status/...", "reply_url": "https://x.com/<your-x-handle>/status/...", "text": "...", "http_status": 200}
```


## High-Reach & Recency Rules (CRITICAL)

- **Recency first (`< 6 hours`, ideally `< 2 hours`):** Never reply to 3–6 day old dead threads whose algorithmic distribution window has closed. Only target posts published in the **last 1–6 hours** while the reply stream is still hot.
- **High-reach / big accounts (`50K+`–`10M+` followers or `>20K` views in the first few hours):** Prioritize major science, space, physics, math, tech, and viral accounts (large science curators, space agencies and space companies, kept as a target list in your local sidecar, or `min_faves:200` on fresh `<6h` space/physics/science posts) over tiny hyper-niche accounts.
- **Broader topical fit + unique visual loop per reply:** Don't over-index on narrow keyword overlap at the expense of reach. Attach a **different seamless 5-second glowing cinema/simulation loop MP4** to each blitz reply (e.g., different orbit ratios `4:5`, `10:10`, `11:12`, `5:5`, `3:4`) so every reply stops scrolls in high-velocity threads.

- **Max 1 reply per target `@handle` per 24 hours (HARD CAP):** Never hit the same curator/account multiple times in one day — it looks spammy. Spread every blitz across **distinct** accounts.
- **Strict topical match (no weak stretches):** Only reply when the target tweet is genuinely about the discovery's domain (e.g., orbits, stars, planets, exoplanets, three-body physics, telescopes — NOT stock/contract news or unrelated general trivia from a science curator).

## Visual-Loop Replies & Window Timing

- **Distinct visual loops per reply:** When the discovery has multiple real trajectories or visual states, render 4–5 distinct 5-second seamless glowing loops and attach a *different* loop to each blitz reply (pure visual scroll-stopper, zero self-links in the reply text).
- **Wait for active windows; hold back rather than force:** On slow windows (e.g., early Monday morning), wait until target space/physics accounts have posted fresh `< 6h` high-velocity tweets. If only 3–4 tweets truly pass every guardrail, post only those and hold back the remaining loops — never lower topicality or velocity thresholds to hit a quota.
