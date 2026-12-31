# Open-Science Audit Factory

A reproducible, code-gated pipeline in `rstack` for screening open-access scientific literature and clinical trials against primary XML and table data, calibrating deterministic detectors with synthetic mutations, running independent cross-lab blind refereeing, providing a 2-day author right-of-reply for primary-conclusion discrepancies, and archiving verified outputs with immutable Zenodo DOIs.

Published studies, aggregate tables, figures, and verbatim blind referee reports live in the public hub [rpinho/science](https://github.com/rpinho/science).

## Architecture Flow

```mermaid
flowchart LR
    A["1. Primary-Data XML/Table Screening<br/>tools/disease_rct_factory.py"] --> B["2. XML Mutation Calibration<br/>rpinho/science/rct_audit_calibration_2026"]
    B --> C["3. Dual Cross-Lab Blind Refereeing<br/>Claude Opus + Codex GPT-6.3 Astra"]
    C --> D["4. 2-Day Fatal-Error Author Right-of-Reply<br/>tools/author_notify.py"]
    D --> E["5. Public Archive + Zenodo DOI<br/>rpinho/science + tools/assembly_line.py"]
    E --> F["6. Community Registries<br/>tools/publicpaper_worker.py"]
```

## Pipeline Stages

1. **Primary-Data XML and Table Screening ([`tools/disease_rct_factory.py`](../tools/disease_rct_factory.py))**
   - Stateless, file-locked CLI (`--status`, `--dry-run`, `--run`, `--slice`, `--model`, `--reasoning-effort`, `--timeout`) that rotates through clinical-trial disease slices using network-preflighted Codex sweeps (`tools/codex-net-preflight`).
   - Screens full-text PMC Open Access JATS XML tables and inline statistics with deterministic Python checks (recomputed 2x2 Fisher/Pearson p-values, CI-outside-point-estimate checks, percentage/denominator bounds, 2-arm t-test and multi-arm ANOVA checks, and duplicated table columns), then registers verified findings via [`tools/backlog_ranker.py`](../tools/backlog_ranker.py).

2. **XML Mutation Calibration ([`rpinho/science/rct_audit_calibration_2026`](https://github.com/rpinho/science/tree/main/rct_audit_calibration_2026))**
   - Benchmarks the unified deterministic PMC JATS XML scanner on `N = 100` synthetic XML mutation and negative-control cases (`50` mutated across 5 error classes + `50` untouched controls) and measures empirical False Omission Proportion on `N = 50` blind unflagged archived articles ([DOI `10.5281/zenodo.25792394`](https://doi.org/10.5281/zenodo.25792394)).
   - Retroactive `v2` resweep validation across `68,206` unique archived open-access articles is archived in [`rct_v2_retroactive_resweep_2026`](https://github.com/rpinho/science/tree/main/rct_v2_retroactive_resweep_2026) ([DOI `10.5281/zenodo.25793266`](https://doi.org/10.5281/zenodo.25793266)).

3. **Dual Cross-Lab Blind Refereeing ([`rstack/tools/clean-room`](../rstack/tools/clean-room), [`harness/templates/paper_referee.md`](../harness/templates/paper_referee.md))**
   - Every candidate finding is checked independently from raw public inputs by distinct model families (e.g., Claude Opus and Codex GPT-6.3 Astra) under an empty-identity clean-room runner.
   - Referees verify exact arithmetic, check Crossref/PubMed retractions and errata, check PubPeer prior art, and grade consequence severity under the canonical **ERROR (`error.reviews`) plain-English standard** (`Not an error`, `Minor` -> COPE `Erratum`, `Major` -> COPE `Correction (Corrigendum)`, `Fatal` -> COPE `Expression of Concern or Retraction`; frozen rubric in `RUBRIC.md` in `rpinho/science`). Verbatim referee reports are published alongside every release.

4. **2-Day Fatal-Error Author Right-of-Reply ([`tools/author_notify.py`](../tools/author_notify.py))**
   - Triggers strictly for verified `Fatal` primary-conclusion reversals (never `Minor` or `Major` errors).
   - Sends a neutral, factual summary with the archived Zenodo DOI (`--backlog-id`, `--doi`, `--to`, `--paper-title`, `--journal`, `--summary-file`, `--zenodo-url`, `--wait-days 2`, `--dry-run`) and records an idempotent ledger entry before any public release proceeds.

5. **Public Archive, Zenodo DOI, and Assembly Line ([`tools/assembly_line.py`](../tools/assembly_line.py), [`docs/assembly-line.md`](assembly-line.md))**
   - Every exported tree passes [`rstack/tools/egress-gate`](../rstack/tools/egress-gate) before commit and push to the public domain hub ([`rpinho/science`](https://github.com/rpinho/science)), followed by an immutable `CC-BY-4.0` Zenodo DOI deposit.
   - `tools/assembly_line.py` (`--status`, `--run`, `--json`) coordinates backlog ranking, release readiness audits, and launch-packet preparation without auto-posting.

6. **Community Registries ([`tools/publicpaper_worker.py`](../tools/publicpaper_worker.py))**
   - Continuous, stdlib-only auditing worker (`--status`, `--once`, `--daemon`, `--max-assignments`, `--workers`, `--dry-run`) implementing the [Public Paper](https://publicpaper.org) protocol.
   - Treats all external paper text, tables, and API payloads as untrusted data, pairing structured extraction with exact deterministic Python verification (GRIM, GRIMMER, p-value interval recomputation, and Crossref/OpenAlex reference resolution).

## Key Scripts, Skills, and Hubs

| Component | Path / Link | Role |
|---|---|---|
| Disease-RCT Factory CLI | [`tools/disease_rct_factory.py`](../tools/disease_rct_factory.py) | Rotating primary-data XML/table screening sweeps |
| Author Right-of-Reply CLI | [`tools/author_notify.py`](../tools/author_notify.py) | Idempotent 2-day Fatal-error author notification gate |
| PublicPaper Worker | [`tools/publicpaper_worker.py`](../tools/publicpaper_worker.py) | Continuous deterministic community registry worker |
| Assembly Line CLI | [`tools/assembly_line.py`](../tools/assembly_line.py) | 3-stage ideas, story-readiness, and release coordinator |
| Research Factory Skill | [`skills/research-factory/SKILL.md`](../skills/research-factory/SKILL.md) | End-to-end operating procedure for the audit factory |
| Science Publish Skill | [`skills/science-publish/SKILL.md`](../skills/science-publish/SKILL.md) | Blind refereeing, egress-gate, and Zenodo DOI release checklist |
| Egress Gate | [`rstack/tools/egress-gate`](../rstack/tools/egress-gate) | Pre-push privacy, credential, and path scanner |
| Published Studies Hub | [rpinho/science](https://github.com/rpinho/science) | Calibrations, disease audits, aggregate data, and referee reports |

## Scope and Limitations

All studies produced by this pipeline are unrefereed by human peer reviewers unless explicitly stated; referee passes are conducted by independent AI models and published verbatim. A verified mathematical or statistical reporting discrepancy in open-access XML establishes an objective printed contradiction, not research misconduct or data fabrication.
