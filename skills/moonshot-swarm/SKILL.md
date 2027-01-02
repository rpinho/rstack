---
name: moonshot-swarm
description: Autonomous overnight / free-compute mega-swarm launcher triggered when Ricardo says "do the thing", "do the AI thing", or "do the magic thing". Reads on-disk Moonshots, Ideas, and Publication backlogs, routes each problem to its top 2-3 RICARDO-BENCH specialist models, burns $0 native CLIs first, and launches parallel refereed research & build swarms with zero hand-holding.
---

# Do The Thing — Autonomous Moonshot & Backlog Mega-Swarm

Trigger phrases: **"do the thing"**, **"do the AI thing"**, **"do the magic thing"**, or **"mega swarm overnight"**.

## Procedure (Zero Hand-Holding)

1. **Read On-Disk State First (1 turn, parallel):**
   - `~/dev/ai-research-tools/state/moonshots/MOONSHOTS.json` (canonical 3-lab refereed Moonshots registry + specialist model routing)
   - `~/dev/ai-research-tools/state/ideas_backlog.json` (queued ideas)
   - `~/dev/ai-research-tools/state/publish_backlog.json` (nearly-ready launches needing 1 final polish)
   - Check `/api/v1/credits` (OpenRouter balance) and prefer **`$0` native CLIs** (`claude -p`, `codex exec`, `agy`) first.

2. **Route Each Front to Its Top 2–3 `RICARDO-BENCH` Specialist Models:**
   - **Biology / Forensics:** `Claude Fable 5.2` + `Claude Opus 5.6` + `Gemini 4 Neon`
   - **Math / Hard Code / Physics / Space:** `GPT-6.3 Astra` + `Claude Opus 5.6` + `Gemini 4 Neon`
   - **Vision / Medical Imaging:** `Gemini 4 Neon` + `GPT-6.2 Astra` + `Claude Fable 5.2`
   - **Earth / Ocean / Policy:** `Claude Opus 5.6` + `GPT-6.3 Astra` + `Gemini 4 Neon`

3. **Launch 3–4 Parallel Bounded Subagent Fronts:**
   - Pick **1–2 Moonshots / Blocked Problems** (fresh primary-data angles, never repeating failed approaches).
   - Pick **1 High-TAM Open-Science Discovery or Audit** (real primary data only, zero synthetic shortcuts).
   - Pick **1 High-Leverage Benchmark or Launch Polish** (closing `sanity_gate` gaps or prepping the next morning's launch).

4. **Hard Quality & Safety Gates (Every Front):**
   - Primary data downloaded to `raw_sources/` (never substitute web summaries for real files).
   - Cross-lab blind adversarial refereeing (`Claude Opus` + `Codex GPT-6.3 Astra`) before claiming any discovery.
   - `benchmark_sanity_gate.py` before rendering any leaderboard card.
   - Route new studies into existing 1-word domain hub repos (`biology`, `science`, `space`, `earth`, `ocean`, `aliens`, `math`, `ricardo-bench`); keep `rpinho/ricardo-bench` PRIVATE until explicit launch approval.
   - **NEVER post externally on X, IG, TikTok, or email autonomously** — stage `xlint PASS` + `story_gate 7/7 PASS` drafts and visuals on disk so Ricardo wakes up to ready-to-approve deliverables.
   - Update `state/moonshots/MOONSHOTS.json` / `publish_backlog.json` with exact results, failures, and next angles so every run leaves the disk smarter.
