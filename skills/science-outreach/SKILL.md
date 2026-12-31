---
name: science-outreach
description: Unified outreach and publication router for the owner's open-science discoveries across GitHub, Zenodo DOI, Skydex, pure-cinema 16:9/9:16 videos, X/Twitter (<your-x-handle>) launch funnels, Reply-Guy Blitzes, Instagram Reels/Stories, TikTok via Zernio, and scientist email outreach. Use whenever releasing, promoting, or distributing a verified scientific result across any channel.
---

# Science Outreach & Publication Router

Single entry point for taking a verified open-science result from blind referee acceptance to full multi-channel distribution, with executable gates at every step.



If the owner's local sidecar names another `xlint.py` with a `--video` mode, use that mode for voiceover scripts. The word count and plain-English checks are a read, not code, in the public copy.

## Local Sidecar Configuration

Before running any channel step, read the local (uncommitted) sidecar at `~/.config/rstack/outreach.local.md` (or `<skill_dir>/LOCAL.md`) if present to load the owner's X handle, ORCID, hub-repo names, and local KB playbook paths. Never commit sidecar files.

## Hard Global Guards (Non-Negotiable)

- **Hub-Repo Rule:** Do not create one new GitHub repository per study. Route each new study into a clean subfolder of its field's hub repo (`<owner>/<field-hub>`, with a master README index and Zenodo DOI badges); the hub list lives in your local sidecar. Leave existing single-study repos intact so live DOIs never break; upload subfolder release bundles directly to Zenodo for genuine discoveries.

1. **Topic Social Embargoes:** Zero X, Instagram, TikTok, or other social posts — and zero external outreach — on any embargoed topic until the owner gives an explicit green light. Topics are regex rules in the local file `~/.config/rstack/embargo.txt` (`<topic> <regex>` per line; see `scripts/embargo.py`). Enforced in code by `scripts/blitz_lint.py` and `scripts/zernio_publish.py`: blocked by default, lifted per topic with `--allow-embargo TOPIC` only after approval; an unreadable embargo file blocks everything.
2. **Discovery-Only Publishing Mode:** Run the full Zenodo + video + social launch funnel ONLY for verified real discoveries and major breakthroughs (`CLEAN_ROOM` blind referee `VERDICT: ACCEPT`). Routine null results stay local verified notes — never spam feeds with routine nulls.
3. **Tone & Anti-Slop:** Strict `"I"` voice (never `"we"`, `"our"`, `"us"`), humble and respectful tone (match the tone benchmark accounts in your local sidecar), zero AI slop, zero bare astronomy jargon in mass-audience hooks. Enforced in code by `xlint.py` and `scripts/blitz_lint.py`.
4. **Never Print Secrets:** Never echo, log, or paste API keys or tokens from `~/.config/zenodo` or `~/.config/instagram/zernio.env`.
5. **Scientific Fidelity, Empirical X Media Hierarchy & One Launch a Day:** Never dilute a real scientific result with a simpler toy visual — animate the real trajectories/phenomena cleanly stylized (still zero graphs/axes). On X (`<10K` science accounts), **native video** is the #1 breakout lever (`10.55x` reach multiplier vs static `photo`, `p = 0.0128`), and **6–8s MP4s driven by real data/physics animations or real telescope/survey footage (`real_video_or_data_anim`)** beat generic `ai_video` by **~2.55x** (`p = 0.0223` pooled across `N = 101` visually verified science posts) while accounting for top viral breakouts. Reserve clean static data plots (`clean_data_plot_or_map` — weak Post 1 breakout at `0.11x–0.13x`, strong bookmark/engagement rates at `0.33%` / `2.26%`) for the final technical receipts reply, and keep **Instagram Reels & TikTok** distinct (short narrated `9:16` vertical video with burned-in captions). Publish at most **one flagship X launch thread per day** and queue extras for the next morning, so posts do not cannibalize each other's early velocity.

## Channel Routing Table

| Channel / Action | Sub-Skill / Reference | Hard Gate | Executable Script / Tool |
|---|---|---|---|
| **GitHub + Zenodo DOI + Skydex** | `science-publish` | Blind `CLEAN_ROOM` referee `VERDICT: ACCEPT`; `egress-gate scan` PASS; Zenodo author `<Last, First>`, ORCID `<your-orcid>`, `CC-BY-4.0`, truthful AI disclosure; `doi.org/10.5281/zenodo.*` returns HTTP 200 | `~/.local/share/research-harness/rstack/tools/egress-gate` |
| **Cinema Video (`16:9` + `9:16`)** | `gemini-api-cli` / `gemini-omni-flash-api` | `xlint.py --doc --singular` PASS (`<= 52` words, zero jargon, `"I"` voice, plain-English glosses, 1-sentence human payoff); `Charon` TTS; pure cinema / **ZERO** technical graphs; `ffprobe` stream check + 6-frame storyboard visual QC; `x-media-gate --platform x-root` PASS on `16:9` | `../x-publish/scripts/xlint.py --doc --singular` + `~/.local/share/research-harness/rstack/tools/x-media-gate` |
| **X / Twitter Launch Funnel (`<your-x-handle>`)** | `x-publish` | `xlint.py` PASS on root & replies; Scroll-Stopper root (6–8s narrated `real_video_or_data_anim` MP4 preferred over generic `ai_video` and static images/plots, 1-sentence deadpan normie caption, **zero external links**) → plain-English story beat(s) → final receipts reply (clean static technical plot, stats, GitHub, Skydex, Zenodo DOI) | `../x-publish/scripts/xlint.py`, then the X posting route below |
| **Reply-Guy Blitz (`<your-x-handle>`)** | [references/reply-guy-blitz.md](references/reply-guy-blitz.md) | `blitz_lint.py` PASS (`xlint.py --reply`, pairwise uniqueness, native `x.com` link only, topic embargo); **only when the owner asks for it**; at most 5 unique on-topic replies, at least 3 minutes apart, on high-reach threads where our finding genuinely adds value; never spam unrelated threads | `scripts/blitz_lint.py`, then the X posting route below |
| **Instagram Reels + IG Stories + TikTok** | This skill (`zernio_publish.py`) | Copyright-safe `9:16` cinema video (`1080x1920`, audio + burned-in captions); topic embargo gate; IG Reel (`contentType: "reel"`, `shareToFeed: true`, `<=5` hashtags, `<=400` chars, `>=180m` spacing) + IG Story (`contentType: "story"`) + TikTok (`is_aigc: false` default unless `--aigc`, raw URLs auto-stripped, `>=15m` spacing, `PUBLIC_TO_EVERYONE`) via `~/.config/instagram/zernio.env` | `scripts/zernio_publish.py` |
| **Scientist / Collaborator Email** | `email-sweep` + `author-voice` | Inline Gmail reply in browser (never API drafts on warm threads); explicit approval from the owner before sending | Chrome Gmail UI (`author-voice` gate) |

## X Posting Route

Post every X root, thread reply and blitz reply through the first route that works: (1) `xurl -u <your-x-handle>`, (2) `x-route` / `grok-post`, (3) Chrome. Each one needs its approved `rh outreach` row first. Use only the configured posting account, never a personal one. Move to the next route only when the previous one clearly sent nothing. If a send may have gone out, check the account's timeline and don't resend; if X reports a posting limit, stop until it resets.

## End-to-End Discovery Launch Sequence

When a real discovery clears blind referee (`VERDICT: ACCEPT`), prepare the release bundle and launch copy, then get the owner's explicit approval of the exact version before anything goes public (repo push, DOI, X, Instagram, TikTok or email). Then:

1. **Permanent Scientific Record (`science-publish`):**
   - Run `egress-gate scan` on the clean release bundle.
   - Push the study's subfolder in its field's hub repo, mint Zenodo DOI (`ORCID <your-orcid>`, `CC-BY-4.0`), verify `doi.org/10.5281/zenodo.*` returns HTTP 200, and add the DOI badge/citation to `README.md` (and Skydex PR if applicable).
2. **Platform-Native Media (`16:9` X Loop + `9:16` Narrated Vertical):**
   - **X Post 1 (`16:9`):** Prioritize a **6–8s narrated `real_video_or_data_anim` MP4** driven by real data/physics simulations or real telescope/survey imagery (preferred over generic `ai_video` and static images/plots; ZERO technical graphs/axes).
   - **IG Reels & TikTok (`9:16`):** Lint voiceover script with `../x-publish/scripts/xlint.py --doc --singular`, then generate narrated vertical footage (`gemini-omni-1.2-flash` / real-data cinema, ZERO graphs/plots) + `Charon` TTS narration + synced burned-in captions.
   - Verify streams with `ffprobe`, visually inspect a 6-frame storyboard, and run `x-media-gate --platform x-root` on the `16:9` cut.
3. **X Launch Funnel (`x-publish`, X posting route above):**
   - Lint root post (`xlint.py`) and every reply (`xlint.py --reply`).
   - Post Scroll-Stopper root (zero links, zero jargon) → plain-English story beat(s) → final technical receipts reply (GitHub + Skydex + Zenodo DOI).
   - Capture the live root URL (`https://x.com/<your-x-handle>/status/<id>`).
4. **Reply-Guy Blitz (`references/reply-guy-blitz.md`), only when the owner asks for it:**
   - Follow the SOP in `references/reply-guy-blitz.md`.
   - Pre-flight all candidate replies (at most 5) with `scripts/blitz_lint.py` before opening the composer.
   - Post through the X posting route, at least 3 minutes apart, verify HTTP 200, and append to `~/.codex/skills/science-outreach/blitz_log.jsonl`.
5. **Instagram Reel + IG Story + TikTok (`scripts/zernio_publish.py`):**
   - Run `--dry-run` first, then publish all three targets in one command:
     ```bash
     python3 ~/.codex/skills/science-outreach/scripts/zernio_publish.py \
       --video /path/to/discovery_reel_9x16.mp4 \
       --caption "Plain-English caption..." \
       --platforms ig_reel,ig_story,tiktok
     ```
   - Optional: pass `--tiktok-video /path/to/discovery_tiktok_9x16.mp4` when using a tighter TikTok cut.
6. **Scientist / Collaborator Email (`email-sweep` + `author-voice`):**
   - Draft in the owner's voice, get explicit approval, and send inline in Gmail browser (never API drafts on warm threads).

## Quick Script Reference

```bash
# 1. Pre-flight lint a Reply-Guy Blitz batch
python3 ~/.codex/skills/science-outreach/scripts/blitz_lint.py candidates.json

# 2. Dry-run Zernio Reel + Story + TikTok publish (no network calls, no secrets printed)
python3 ~/.codex/skills/science-outreach/scripts/zernio_publish.py \
  --video /path/to/clip_9x16.mp4 \
  --caption "Caption text" \
  --platforms ig_reel,ig_story,tiktok \
  --dry-run
```


## Linked Strategy Playbooks (REQUIRED READ Before Any X Launch or Blitz)

Do NOT reinvent X growth or virality rules from scratch — `science-outreach` routes directly to our existing data-backed playbooks:
1. **Local outreach playbook** (path in `~/.config/rstack/outreach.local.md`) — your own account performance data, retention curves, scroll-stopper funnel, counterexample minimalism, and IG/TikTok pacing rules.
2. **`wiki/ai/Nikita Bier - Growing on X, applied to <your-x-handle> (Nov 2026).md`** — Nikita Bier's X distribution & reply-velocity mechanics applied to `<your-x-handle>`.
3. **`wiki/ai/X Engagement Playbook - What Works for <your-x-handle> (Nov 2026).md`** — empirically tested engagement & sniper-reply rules.
4. **`wiki/career/Going Public on X - Identity, Open Science and Reach (Oct 2026).md`** — identity, reach, and public open-science positioning.
