# The Open-Science Assembly Line (`Ideas Factory -> Story Factory -> Publish Factory`)

How `rstack` turns raw public data and daily reading into refereed open-science studies, Zenodo DOIs, open-registry PRs, and multi-platform science stories in continuous motion.

```mermaid
flowchart LR
    A["1. Ideas Factory<br/>Bookmarks + X Lists + Peer Graph"] --> B["Backlog Ranker<br/>Engagement + Virality + Feasibility"]
    B --> C["2. Story Factory<br/>Deterministic Python + Dual Blind Referee"]
    C --> D["Open Release Bundle<br/>1-Word Hub + Zenodo DOI + Dex PR"]
    D --> E["3. Publish Factory<br/>gtm_launch_packet.py (X + IG + TikTok)"]
    E --> F["Live Engagement Feedback<br/>Re-weights Stage 1 Topics"]
    F --> A
```

## Stage 1 — Ideas Factory (`ideas-runner` / `ideas-loop`)
- **Inputs:** Daily bookmarks, curated X lists, and a living community peer list (expanding automatically from high-signal accounts in our top-performing domains: clinical-trial/journal forensics, astronomy/space, Earth/ocean/climate, history/archives, and AI benchmarks).
- **Scoring:** Ranks every candidate in `state/ideas_backlog.json` by predicted engagement (X debate/bookmark potential, IG/TikTok DM-shareability), scientific novelty, and compute effort.
- **Automation:** Runs daily via `launchd` (`com.ricardo.ideas-runner`), logging fresh leads to `state/index.md` / `state/state.md` / `state/log.md` (`tools/rstate.py`).

## Stage 2 — Story Factory (Autonomous Research Swarm)
- **Execution:** Launches parallel bounded workers on the highest-ranked ideas (plus dedicated one-off flagship projects like meta-benchmarks).
- **Verification Bar (Non-Negotiable):**
  1. Deterministic Python analysis on raw primary public data (`raw_sources/` saved on disk).
  2. Strict negative controls, null calibrations, and prior-art / PubPeer / catalog cross-checks.
  3. **Cross-lab blind refereeing** (distinct frontier model families, e.g., Claude Opus + GPT-6.3 Astra) — honest nulls are published or logged as nulls, never inflated.
- **Release Bundle:**
  1. Commit clean code, data, and referee reports to the matching 1-word domain hub (`space`, `earth`, `history`, `science`, `biology`, `math`, `physics`).
  2. Mint an immutable **Zenodo DOI** (`CC-BY-4.0`, HTTP 200 verified).
  3. Open a validator-passing PR on the matching open discovery registry (`WoshuaJolk/skydex`, `earthdex`, or `pastdex`).
  4. Render phone-readable lossless `pal256` `4:3` cards + snappy `~25–30s` narrated `16:9` / `9:16` videos (zero AI b-roll) and register in `state/publish_backlog.json`.

## Stage 3 — Publish Factory (`tools/gtm_launch_packet.py` + `xurl-sci`)
- **Unified Dispatch:** One command runs advisory story checks, posts X Post 1 + Reply 1 (with lossless `.png` card + GitHub + Zenodo DOI), posts bare zero-text self-QT circular cross-links to related prior hits, publishes `9:16` to Instagram Reels/Stories and TikTok, and logs the registry PR (`--dex`).
- **Safety Guardrails in Code:**
  - `VELOCITY_GUARD`: `>= 10 min` gaps and `<= 15`/24h external replies to stay cleanly inside human cadence.
  - `SLOP_GUARD`: Hard-blocks em dashes, dangling `"card attached"` claims without media, and AI-slop templates.
  - `>= 3h` spacing between root launches to avoid batch-collision dips.
- **Feedback Loop:** Live engagement metrics (views, likes, bookmarks, DM shares) flow back into Stage 1 to double down on what audiences care about most (e.g., disease-specific journal error audits and live space discoveries).
