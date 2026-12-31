---
name: outreach-factory
description: "Modular pre-launch editorial, media-QC, and distribution-readiness factory on the Universal Factory Chassis (tools/factory_core.py). Make sure to use this skill whenever you need deterministic pre-launch quality control on a Release Queue item—gating Post 1 copy and script.md voiceovers via editorial_review_gate.py, verifying plain deadpan Charon narrated videos and B-roll tag/provenance hygiene, checking pal256 PNG compression ratios, enforcing Zernio TikTok is_aigc=true, or validating Wave-4 reply-guy targets. Don't use for casual one-off X replies (x-rpinho-sci) or high-level multi-channel publication routing (science-outreach)."
---

# `outreach-factory`: Editorial, Media & Distribution QC Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`). Enforces empirical X/IG/TikTok distribution findings (`N = 6,484` roots, `N = 2,103` cold replies, `N = 42` X / `N = 35` IG / `N = 35` TikTok backtests) in code before any asset is previewed or published.

---

## 1. Intake
- **Release Queue (`state/publish_backlog.json`):** top-ranked `READY_TO_PUBLISH` / `CARDS_READY` studies cleared of any 2-day `Fatal`-error author right-of-reply clock (`tools/author_notify.py`).
- **Published Ledger (`state/rpinho_sci_published_ledger.json`):** auto-discovers on-topic prior roots for Forward Reply 2 and Backward circular bare-URL self-QT cross-links.

## 2. Domain Line (Code-Gated Media & Copy)
1. **Editorial Review Gate (`tools/editorial_review_gate.py`, standalone `exit 2` / `gtm_launch_packet.py` `exit 45`):**
   - Rejects em dashes (`—`), banned meta-openers (`"a viral post"`, `"full code and doi on github"`), and Post-1/VO sensor/stats jargon (`auroc`, `rsam`, `chi-square`, `dbz`) because general audiences scroll past jargon in under 2 seconds.
   - Runs blind cross-lab ELI5-ELI12 Lede / Nut-Graf ("So what?") / ABT review (`>= 8/10` on all 5 rubric axes) before marking `ready_to_publish: YES`.
2. **Narrated Video Pipeline (`script.md` + `tools/video_pace_gate.py`):**
   - Save canonical narration in `script.md` and synthesize with plain deadpan `Charon` TTS (`--voice Charon`, no custom `--style` overrides). Avoid muted videos because narrated clips consistently outperform silent ones on watch time and reach.
   - Verify keyframes (zero mismatched burned-in model/source B-roll tags, zero AI B-roll per `provenance.json`) and check the final muxed `.mp4` audio word-for-word.
3. **Lossless `pal256` PNG Cards:**
   - Quantize chart/UI PNGs to 256-color indexed PNG (`ffmpeg palettegen/paletteuse dither=none`) and gate `png_bytes < 0.50 * sips_Q85_JPG_bytes` so X keeps crisp lossless PNGs instead of re-encoding them into blurry JPEGs. Watermark subtly in a safe corner and attach strictly 1 media item per X post/reply.
4. **Unified GTM & Wave-4 Reply-Guy (`tools/gtm_launch_packet.py`):**
   - Tier-1 lifts: self-reply (`+0.345z`), Link in Reply 1 (`+0.270z`), narrated video (`+0.267z`), `>280`-char Post 1 (`+0.169z`), media (`+0.111z`). Space root launches `>= 3h` apart to avoid batch-collision dips.
   - Wave-4 cold reply sweet spot: early (`<60m` ideal, `<6h` preferred, hard reject `>36h`) root posts (`3.27x` vs nested) with high views/reply; stay within `<= 25/24h` cold replies and `>= 10m` gaps so anti-bot filters (`VFFilter`) never throttle the account (own-thread replies are exempt).
   - Zernio TikTok: set `is_aigc: true` for any AI TTS (`Charon`) video to comply with TikTok's synthetic-media disclosure policy.

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
Calibrated on **launch-defect detection** (positive class = broken outreach packages that should be blocked before launch). `eval_factory.py` calls the live `tools/editorial_review_gate.py` (`deterministic_check` + `_reviewer_passed`), checks real `script.md` narration length and `Charon` voice/style config, computes `png_bytes / jpg_q85_bytes` ratios, audits `broll_clips` metadata for burned-in tag mismatches or AI B-roll, and enforces Wave-4 reply-guy age/depth/cadence and TikTok `is_aigc` compliance:
- Real defects caught: Hunga Tonga missing nut-graf / jargon opener, v15 B-roll mismatched burned-in tag leak, em-dash + `"Full code and DOI on GitHub"` slop, muted video (`0`-word narration), `"a viral post"` meta-opener, bloated non-quantized PNG failing `0.50 * JPG`, stale `>36h` nested reply target, TikTok AI TTS with `is_aigc: false`, and custom `Charon` `--style` override.
- Clean controls: verified ship-ready winners from our `N = 42` X / `N = 35` IG / `N = 35` TikTok backtest (Gaia DR4 5-star breakout, 31,545 RCT audit, NASA Roman Program 1400 5 Lenses v5, Partner-AI-Bench v5, WDS 21179+2630 sextuple, clean Wave-4 reply).

```bash
python3 skills/outreach-factory/scripts/eval_factory.py
```

## 4. Universal QA Gate
- `python3 tools/editorial_review_gate.py --post1 <post1.txt> --vo-script <script.md>`
- `python3 tools/video_pace_gate.py --video <video.mp4> --script <script.md> --platform x` + `xlint` (`--benchmark-receipt`, AI-Slop `<= 2/10`)
- `egress-gate check-text` on all outgoing copy.

## 5. Compliance & Right-of-Reply
- Show an inline preview and obtain Asks-panel approval before publishing, replying, or uploading externally.
- Hold any study still in `AWAITING_AUTHOR_REPLY` (`gtm_launch_packet.py` `exit 44`).

## 6. Shipping Dock / Release Queue
- Execute approved launches via `python3 tools/gtm_launch_packet.py --topic "<title>" --keywords "<k1,k2>" --backlog-id "<id>" --post1-file <post1.txt> --reply1-file <reply1.txt> --execute --approved`, live-verify media/links via `api.vxtwitter.com`, and append to `state/rpinho_sci_published_ledger.json`.
