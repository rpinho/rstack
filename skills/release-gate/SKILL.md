---
name: release-gate
description: Canonical two-stage Evaluator Cascade (Stage 1 deterministic 0-LLM code linters + Stage 2 blind cross-lab LLM Evaluator-Optimizer) that catches recurring editorial, visual, single-source-of-truth, and egress defects before any release, launch thread, model card, or video reaches human review.
---

# Release Gate (Canonical Evaluator Cascade)

Follow the inverse evaluation pyramid: **deterministic code gates first, blind cross-lab LLM evaluators second, prose guidelines last.** Never spend tokens on an LLM reviewer until Stage 1 exits `0`.

## Stage 1: Deterministic 0-LLM Gates (Must All Exit 0)

Run all four deterministic gates on every release bundle (thread drafts, cards, videos, site HTML, and exported repos):

1. **Editorial Lint (`tools/editorial_lint.py`)**
   ```sh
   python3 tools/editorial_lint.py --mode post1 path/to/post1.txt
   python3 tools/editorial_lint.py --mode audit path/to/audit_thread.md
   python3 tools/editorial_lint.py --mode general path/to/replies.md
   ```
   Enforces:
   - Zero Unicode em dashes (`U+2014`, `U+2015`) or double-hyphen substitutes (`--`).
   - Zero accidental X auto-link domains (`CT.gov`, `error.reviews`, bare `.gov`/`.io` abbreviations, or any bare domain before the target `https://` URL).
   - Zero bare generic repo links (`github.com/<owner>/rstack` without a specific `/tree/main/skills/...` or `/blob/...` path).
   - Literature-Audit **Claim -> Reality** rule (`--mode audit`): raw stats jargon (`p < 0.05`, `p-value`, `flipped NS`, `ANOVA`, `IQR`) fails unless paired with plain-English real-world claim and reality phrasing.
   - Post 1 **Plain-English Opener Test** (`--mode post1`): blocks internal harness plumbing and stats jargon (`CLI-wrapper`, `rerun fixed`, `weight shakes`, `Bonferroni`, `Wilcoxon`, `p_bonf`, `z-score`, `null exclusion`, `full code and DOI on GitHub`) from openers.
   - Zero real personal/third-party emails, formatted personal phone numbers, or local filesystem paths.

2. **Visual & Media Lint (`tools/visual_lint.py`)**
   ```sh
   python3 tools/visual_lint.py path/to/card_pal256.png
   python3 tools/visual_lint.py --video path/to/trailer.mp4
   ```
   Enforces:
   - **2x Retina Resolution:** `min(w, h) >= 1200` and `max(w, h) >= 1500` (rejects blurry 1x `1200x900` cards).
   - **X Lossless `pal256` PNG Gate:** 8-bit indexed colormap (`color_type == 3`), `<= 900 KB`, `<= 4096px`, and `png_bytes < 0.50 * sips_Q85_JPG_bytes`.
   - **Dead-Whitespace Detector:** fails if any contiguous uniform-background horizontal band inside full, left, or right content panels exceeds `22%` of panel height.
   - **Video Audio & Frame-0 Motion (`--video`):** verifies an audio stream exists (zero muted videos), duration `>= 1.0s`, and frames at `0.0s` and `0.8s` are NOT byte-identical (catches frozen Frame-0 openers).

3. **Single Source of Truth (`verify_single_source_of_truth.py`)**
   - Verify `0` numeric or rank mismatches across canonical JSON, frontier files, site HTML, thread drafts, and every launch/model card.

4. **Privacy & Egress Gate (`egress-gate`)**
   ```sh
   egress-gate scan path/to/release_bundle
   ```
   - Must exit `0` (`PASS`) before any public commit, push, upload, or Zenodo deposit.

## Stage 2: Blind Cross-Lab LLM Evaluator-Optimizer Loop

Only after **all Stage 1 gates exit 0**, run a blind cross-lab adversarial review pairing two distinct frontier model families (**Opus 5.6** + **GPT-6.3 Astra**) in fresh independent sessions (never the builder):

1. **Rubric Checks:**
   - **Taste & Clarity:** Does Post 1 / Frame 0 hook a smart non-specialist in `<= 3s`? Is every visual legible in 2 seconds?
   - **Claim -> Reality:** For every audit or finding, is the real-world claim and what actually changed unmistakably clear?
   - **Brand & Visual Integrity:** Confirm real official lab logos (never broken SVGs, generic placeholders, or swapped icons), clean typography, and accurate numbers verified against raw on-disk data.
   - **Single-Source Check:** Triple-check any external reviewer's factual criticism against raw on-disk artifacts before accepting it.
2. **Voice Preservation Rule (Non-Negotiable):**
   - Explicitly instruct reviewers to **preserve dry humor, punch, and owner voice**.
   - Reject any review edit that flattens personality into corporate PR boilerplate or nerfs deliberate owner-chosen names or framing.
3. **Convergence Gate:**
   - Fix all confirmed `P0` and `P1` defects, re-run Stage 1 deterministic linters after every edit, and ship only at `0 P0 / 0 P1` (max 3 rounds).
