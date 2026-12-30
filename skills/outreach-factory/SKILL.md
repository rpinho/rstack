---
name: outreach-factory
description: Modular science-outreach and launch-QC factory on the Universal Factory Chassis (tools/factory_core.py). Turns Release Queue items into editorial-gated Post 1s, script.md + deadpan Charon narrated videos, pal256 lossless cards, Zernio IG/TikTok reels (is_aigc true), and Wave-4 sweet-spot reply-guy schedules.
---

# `outreach-factory`: Editorial, Media & Distribution Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`). Enforces empirical X/IG/TikTok distribution findings (`N = 6,484` roots, `N = 2,103` cold replies, `N = 42` X / `N = 35` IG / `N = 35` TikTok backtests) in code before any asset is shown or published.

---

## 1. Intake
- **Release Queue (`state/publish_backlog.json`):** top-ranked `READY_TO_PUBLISH` / `CARDS_READY` studies cleared of any 2-day Level-3 author right-of-reply clock (`tools/author_notify.py`).
- **Published Ledger (`state/rpinho_sci_published_ledger.json`):** auto-discovers on-topic prior roots for Forward Reply 2 and Backward circular bare-URL self-QT cross-links.

## 2. Domain Line (Code-Gated Media & Copy)
1. **Editorial Review Gate (`tools/editorial_review_gate.py`, `exit 45`):**
   - Zero em dashes (`—`), zero banned meta-openers (`"a viral post"`, `"full code and doi on github"`), zero Post-1/VO sensor/stats jargon (`auroc`, `rsam`, `p-value`, `dbz`).
   - Blind cross-lab ELI5-ELI12 Lede / Nut-Graf ("So what?") / ABT review before setting `ready_to_publish: YES`.
2. **Narrated Video Pipeline (`script.md` + `tools/video_pace_gate.py`):**
   - Save canonical narration in `script.md`; synthesize with plain deadpan `Charon` TTS (`--voice Charon`, zero custom `--style` overrides). Zero muted videos ever.
   - Verify keyframes (zero mismatched burned-in model/source B-roll tags, zero AI B-roll per `provenance.json`) AND final muxed `.mp4` audio word-for-word.
3. **Lossless `pal256` PNG Cards:**
   - Quantize chart/UI PNGs to 256-color indexed PNG (`ffmpeg palettegen/paletteuse dither=none`), gate `png_bytes < 0.50 * sips_Q85_JPG_bytes`, watermark subtly in safe corner, strictly 1 media per X post/reply.
4. **Unified GTM & Wave-4 Reply-Guy (`tools/gtm_launch_packet.py`):**
   - Tier-1 lifts: self-reply (`+0.345z`), Link in Reply 1 (`+0.270z`), narrated video (`+0.267z`), `>280`-char Post 1 (`+0.169z`), media (`+0.111z`). Space root launches `>= 3h` apart.
   - Wave-4 cold reply sweet spot: early (`<60m` ideal, `<6h` max, hard reject `>36h`) **root posts** (`3.27x` vs nested) with high views/reply; `<= 25/24h` cold replies, `>= 10m` gaps (own-thread replies exempt).
   - Zernio TikTok: ALWAYS set `is_aigc: true` for AI TTS (`Charon`) videos.

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
Calibrated on **launch-defect detection** (positive class = broken outreach packages that MUST be blocked before launch):
- Real historical defects caught: Hunga Tonga "so what?" missing nut-graf / jargon opener, v15 B-roll mismatched model/source tag leak, em-dash + `"Full code and DOI on GitHub"` AI slop draft, muted video without Charon narration, `"a viral post"` meta-opener, bloated non-quantized PNG failing `0.50 * JPG` gate, stale `>36h` nested reply target, TikTok AI TTS with `is_aigc: false`.
- Clean controls: verified ship-ready winners from our `N = 42` X / `N = 35` IG / `N = 35` TikTok backtest (Gaia DR4 5-star breakout, 31,545 RCT audit, NASA Roman Program 1400 5 Lenses v5, Partner-AI-Bench v5, WDS 21179+2630 sextuple, L'Aquila radon forensics).

```bash
python3 skills/outreach-factory/scripts/eval_factory.py
```

## 4. Universal QA Gate
- `python3 tools/editorial_review_gate.py --post1 <post1.txt> --vo-script <script.md>`
- `python3 tools/video_pace_gate.py` + `xlint` (`--benchmark-receipt`, AI-Slop `<= 2/10`)
- `egress-gate check-text` on all outgoing copy.

## 5. Compliance & Right-of-Reply
- NEVER publish, reply, or upload without explicit inline preview + Asks-panel approval.
- Hard-block any study still in `AWAITING_AUTHOR_REPLY` (`gtm_launch_packet.py` `exit 44`).

## 6. Shipping Dock / Release Queue
- Execute approved launches via `tools/gtm_launch_packet.py --execute --approved`, live-verify media/links via `api.vxtwitter.com`, and append to `state/rpinho_sci_published_ledger.json`.
