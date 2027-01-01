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

3. **Stage 3 — Canonical 24/7 Autonomous Harness (`work_queue.py`, `audit_worker.py`, `triage_runner.py`, `release-gate`):**
   - **Multi-Account Triage Runner (`tools/triage_runner.py`):** Ingests bookmarks/signals across multiple configured X accounts (`~/.config/rstack/triage_accounts.json`) + `IDEAS_BACKLOG.md` + `MOONSHOTS.md`, scores every candidate on **Crispness / Falsifiability** (primary open dataset + deterministic verifier), TAM, and Novelty, and promotes top `crisp_autonomous` ideas into `~/.local/state/triage-runner/pilot_queue.json`.
   - **Atomic SQLite Work Queue (`tools/work_queue.py`):** WAL-mode SQLite queue (`enqueue`, `lease`, `heartbeat`, `complete`, `fail`, `requeue_expired`) keyed idempotently by DOI/slice so parallel workers never duplicate work.
   - **24/7 Autonomous Audit Worker (`tools/audit_worker.py` + `launchd` `StartInterval: 3600`):** End-to-end 5-stage loop on `$0` native CLIs: (1) ingests Factory 101 runs + rotating EuropePMC/PMC shards into `work_queue.sqlite`; (2) runs all 18 deterministic detectors (`screen_paper.py`) + Crossref errata check; (3) dispatches blind dual cross-lab verification (`claude -p` + `codex exec`); (4) appends email-scrubbed findings to the public `AUDIT_LEDGER.md` and sends polite, flexible 2-day right-of-reply emails via `tools/author_notify.py` reading `--from` from `~/.config/rstack/audit_from_email` (never hardcoding emails); (5) watches the `Open Science` label for author confirmations and emits Claim-vs-Reality release drafts.
   - **Evaluator Cascade (`skills/release-gate/SKILL.md` + `tools/editorial_lint.py` + `tools/visual_lint.py`):** Deterministic 0-LLM gates catch recurring editorial/visual defects (em dashes, accidental auto-links, bare generic repo links, Claim->Reality audit check, Post 1 plain-English check, 2x Retina resolution, `pal256` lossless ratio, dead whitespace > 22%, and frozen Frame-0 / muted video) before blind cross-lab LLM review.
   - **Story Preservation Gate (`tools/story_preservation_gate.py`):** Deterministic `STORY_CONTRACT` guard (wired into `tools/publish_queue.py`) blocking reviewer `STORY_MUTATION` nerfs (`DROPPED_OWNER_KPI`, `BANNED_SUBSTITUTE`, `HEDGE_SOUP_OPENER`) while auto-allowing `FIX_EVIDENCE` caveats.
   - **Automatic TAM Scoring & Preemption:** Register every verified study via `python3 tools/backlog_ranker.py --register <study.json> --check-preempt`.

4. **Stage 4 — Unified GTM & Compaction-Proof 3-File State:**
   - **GTM (`tools/gtm_launch_packet.py`):** Dry-run by default; `--execute --approved` ships Post 1 + Reply 1 (2x Retina lossless `pal256` PNG + DOI) + bare zero-text self-QT circular cross-links + Zernio IG Reel/Story/TikTok (`is_aigc: true`) + `--dex` receipt + `script.md` persistence.
   - **Automated 3-file state (`tools/rstate.py sync` + `tools/state_lint.py` + `hooks/inject-state-context.sh`):** Automatically updates `state/index.md` (live catalog), `state/state.md` (live telemetry + staleness lint), and `state/log.md` (idempotent diff log) on every `assembly_line.py --run` and `backlog_ranker.py` write, and auto-injects context at `SessionStart`.

## Quick Commands
```bash
# Multi-account idea intake, crispness ranking & pilot promotion
python3 tools/triage_runner.py run --days 30 --top 2 --sync-state

# Enqueue Factory 101 findings & run one autonomous audit-worker tick (or install via launchd)
python3 tools/audit_worker.py --status
python3 tools/audit_worker.py --enqueue-from-factory101 --once

# Run Stage-1 deterministic Evaluator Cascade gates on drafts, cards & videos
python3 tools/editorial_lint.py --mode audit draft.md
python3 tools/visual_lint.py card_pal256.png
python3 tools/visual_lint.py --video trailer_16x9.mp4

# Run full 3-stage assembly line (ideas -> story -> publish + preemption + 3-file state sync)
python3 tools/assembly_line.py --run

# Check Factory 101 (24/7 Disease-RCT Audit Factory) queue status
python3 tools/disease_rct_factory.py --status

# Sync & lint index.md + state.md + log.md
python3 tools/rstate.py sync && python3 tools/rstate.py lint
```
