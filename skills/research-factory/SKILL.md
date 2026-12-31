---
name: research-factory
description: Run, extend, or audit the 24/7 Open-Science Research Factory assembly line (Ideas -> Primary-Data Audit -> Cross-Lab Dual Referee -> Neutral Hub + Zenodo DOI + Registry PR -> Auto-TAM & Preemption -> 2-Day Fatal-Error Author Right-of-Reply -> Unified GTM -> Auto-Synced 3-File State). Distinct from Karpathy's single-GPU ML autoresearch.
---

# `research-factory`: 24/7 Open-Science Research Factory

An executable, code-gated assembly line that turns public primary data (clinical trials, space/earth archives, open math problems, and benchmarks) into dual-refereed, reproducible open-science releases on a continuous schedule.

*(Named **Research Factory** rather than "Auto Research" to stay distinct from Karpathy's `autoresearch` single-GPU LLM pretraining loop.)*

## End-to-End Architecture (Code > Prose)

1. **Stage 1 — Ideas Factory (`tools/assembly_line.py`):**
   - Pulls candidate topics from `ideas-loop` + `state/ideas_backlog.json` weighted by live historical engagement from `state/rpinho_sci_published_ledger.json`.
   - Feeds continuous 24/7 domain factories:
     - **Factory 101 (`tools/disease_rct_factory.py` + `com.ricardo.disease-rct-factory` `launchd` every 4h):** Rotating 12-disease clinical-trial audit queue on `$0` Codex (`gpt-6.3-astra`), checking primary PMC XML + ClinicalTrials.gov v2 JSON for `Fatal` conclusion reversals.
     - **Multi-Modality Natural Catastrophe & Space Lanes:** MH370-style multi-sensor cross-verification (seismic, tilt/GPS, orbital thermal/lightning, Doppler radar, space LiDAR, astronomical TAP archives) with strict negative controls.
     - **Math & Formal Lanes:** 24/7 Tao constants & Erdos problems with dual zero-shared-code verifiers.

2. **Stage 2 — Verification, Raised Scientific Bar, Neutral Packaging & Registries:**
   - **Primary sources only:** Download raw XML/CSV/FITS/HDF5 into `raw_sources/` with SHA-256 manifests.
   - **Raised Scientific Bar (Mandatory Stress Tests before strong claims):**
     - *Space / Earth / Physics:* Synthetic injection-recovery + instrument/blending false-positive stress tests, `>= 50k–100k` Monte Carlo with exact Garwood Poisson missing-data bounds, and full physical conservation/binding posteriors.
     - *Medical / Clinical-Trial Audits:* Ground-truth synthetic XML mutation injection-recovery (proving scanner Precision & Recall), blind unflagged-paper false-negative calibration (`N = 100` random unflagged sample for calibrated prevalence CI), and the canonical **ERROR (`error.reviews`) severity standard** (`Not an error` / `Minor` -> COPE `Erratum` / `Major` -> `Correction (Corrigendum)` / **`Fatal`** -> `Expression of Concern or Retraction`, strictly separating full headline-claim reversals from row-level table errors where the overall conclusion still holds).
   - **Cross-lab dual referee:** Independent blind review across labs (`Opus 5.6` + `GPT-6.3 Astra`, `VERDICT: ACCEPT`).
   - **Strictly neutral naming:** Never use sensationalist folder or file names (`smoking_gun`, `fraud`, `busted`, `exposed`, `fake`) in public repos. Route into 1-word domain hubs (`science`, `space`, `earth`, `history`, `biology`, `physics`, `math`, `lean`, `oss`), verify `egress-gate: PASS`, mint a **Zenodo DOI** (`CC-BY-4.0`, HTTP 200), and open validated registry PRs (`skydex`, `earthdex`, `pastdex`, `teorth/optimizationproblems`).

3. **Stage 3 — Automatic TAM Scoring, Preemption & Fatal-Error Author Gate:**
   - Register every verified study via:
     ```bash
     python3 tools/backlog_ranker.py --register <study.json> --check-preempt
     ```
   - Automatically computes **TAM**, `x_score`, `backlog_rank`, and emits **`PREEMPT_SUGGESTION`** if the new study outranks `scheduled_slot`.
   - **Hard Fatal-Error Author Right-of-Reply Gate (`tools/author_notify.py`):** For verified **`Fatal` conclusion reversals only** (never `Minor`/`Major` errors), automatically email corresponding authors first (neutral, collegial, signed with PhD credentials, **2-day** right-of-reply window, max 3 days). Both `backlog_ranker.py` (`AWAITING_AUTHOR_REPLY`) and `gtm_launch_packet.py` (`exit 44`) refuse public launch until cleared.

4. **Stage 4 — Unified GTM & Compaction-Proof 3-File State:**
   - **GTM (`tools/gtm_launch_packet.py`):** Dry-run by default; `--execute --approved` ships Post 1 + Reply 1 (lossless `pal256` PNG + DOI) + bare zero-text self-QT circular cross-links + Zernio IG Reel/Story/TikTok + `--dex` receipt + `script.md` persistence.
   - **Automated 3-file state (`tools/rstate.py sync` + `tools/state_lint.py` + `hooks/inject-state-context.sh`):** Automatically updates `state/index.md` (live catalog), `state/state.md` (live telemetry + staleness lint), and `state/log.md` (idempotent diff log) on every `assembly_line.py --run` and `backlog_ranker.py` write, and auto-injects context at `SessionStart`.

## Quick Commands
```bash
# Run full 3-stage assembly line (ideas -> story -> publish + preemption + 3-file state sync)
python3 tools/assembly_line.py --run

# Check Factory 101 (24/7 Disease-RCT Audit Factory) queue status
python3 tools/disease_rct_factory.py --status

# Register a new verified study with auto-TAM + preemption check
python3 tools/backlog_ranker.py --register study.json --check-preempt

# Sync & lint index.md + state.md + log.md
python3 tools/rstate.py sync && python3 tools/rstate.py lint
```
