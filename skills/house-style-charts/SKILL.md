---
name: house-style-charts
description: Named 6-theme visual design catalog and chart production standards (Warm Editorial, Nature Paper, Blueprint Grid, Obsidian Savant, Clean Daylight, IMAX Cinema) for X cards, GitHub/Zenodo figures, websites, and <=30s science videos. Use whenever rendering charts, scorecards, model radars, or video graphics, or when the user selects a visual theme by name.
---

# House-Style Charts & Named Visual Theme Catalog

Canonical theme tokens live in `~/dev/ai-research-tools/config/visual_themes.json`. Lab brand colors/icons live in `~/dev/ai-research-tools/config/lab_brands.json`.

## Pick a Theme by Name

| Theme Key | Aliases | Best For | Background / Ink |
|---|---|---|---|
| `warm_editorial` | Warm Editorial, NYT, Economist, Scorecard | X Post 1 scorecards (`WORKS` vs `FAILS`), policy/science audits, editorial `9:16` Reels | `#FAFAF7` / `#0F172A` |
| `nature_paper` | Nature Paper, Nature, Academic | README/Zenodo multi-panel figures, heatmaps, CI error-bar plots | `#FFFFFF` / `#111827` (Okabe-Ito colorblind-safe) |
| `blueprint_grid` | Blueprint Grid, Science-Bench | Pipeline diagrams, forensic telemetry cards | `#0B1B34` / `#F8FAFC` (`#38BDF8` cyan, `#F59E0B` amber) |
| `obsidian_savant` | Obsidian Savant, RICARDO-BENCH Dark | Dark-mode FIFA 6-spoke radars, Statcast 0-99 bars, interactive benchmark sites | `#070B14` / `#F8FAFC` (lab-tinted glow) |
| `clean_daylight` | Clean Daylight, RICARDO-BENCH Light | Light-mode interactive sites & daylight model cards (pair with `obsidian_savant` via Light/Dark toggle) | `#F8FAFC` / `#0F172A` |
| `imax_cinema` | IMAX Cinema, Space Cinema, Nolan | Physics/space ray-traced videos (flips to `warm_editorial` on closing scorecard beat) | `#000000` / `#F8FAFC` (ACES HDR bloom) |

## Non-Negotiable Production Rules

1. **Mobile-first X legibility:** Use **`4:3` or `4:5`** with **at most 1–2 panels** and large bold typography (`>= 18pt` equivalent at `1200px` width) for X Post 1 and Reply 1. X mobile serves `680px`-wide `name=small` thumbnails for non-focused thread tweets, which turns wide `16:9` 4-panel plots to mush; keep dense 4-panel figures in the GitHub README / Zenodo PDF.
2. **Zero unexplained abbreviations on Post 1 / Card 1:** Write plain English (`Overall`, not `OVR`; `not significant`, not `NS`; `percentage points` or `2.4x more`, not `pp`).
3. **Lossless X PNG pipeline:** Quantize chart/UI PNGs to 256-color indexed PNG (`ffmpeg palettegen=max_colors=256:stats_mode=full` + `paletteuse=dither=none`) and gate `png_bytes < 0.50 * sips_Q85_JPG_bytes`.
4. **Watermark:** Subtle `@rpinho_sci` watermark in the bottom-right on PNGs/`16:9` and top-right safe corner (`y ~ 90px`) on `9:16` Reels.
5. **Interactive websites:** Pair `frontend-design` craft with BOTH `obsidian_savant` (dark) and `clean_daylight` (light) via a top-bar Light/Dark toggle.
6. **Visual QC:** Always inspect every rendered PNG and video keyframe via `read_file` before shipping.
