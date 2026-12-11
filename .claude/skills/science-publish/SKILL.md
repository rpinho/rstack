---
name: science-publish
description: Refereed open-science release checklist covering independent adversarial refereeing, 4-level status taxonomy, 3-deliverable release bundles (scrubbed GitHub, Zenodo version/concept DOI, 2D/3D visual), alphaXiv AI-track routing, and announce-once gates.
---

# Refereed Open-Science Release Checklist

Release an open-science result only after independent verification, privacy scrubbing, and explicit human review. Store private trackers, receipts, and venue notes in a local sidecar outside public repos:

```sh
export SCIENCE_PUBLISH_DIR="${SCIENCE_PUBLISH_DIR:-~/.local/share/science-publish}"
```

Verify live venue receipts alongside `REPORT.md`, `PRIOR_ART.md`, and checker output rather than trusting stale summaries.

## 1. Referee gate & status taxonomy

- **Formal / exact claims:** Require exact certificates and an independent checker on the released bundle (or the venue's machine checker, e.g., Lean CI, followed by adversarial review).
- **Empirical / computational claims:** Require frozen splits, reproducible baselines, and an independent adversarial referee (ideally a different model family than the solver) that rebuilds and tries to break the claim.
- **Exact status labels:** Keep all four labels strictly distinct across titles, abstracts, and summaries: `candidate`, `unrefereed`, `independently checked`, and `expert-reviewed`. Never present empirical evidence as an exact certificate.
- **Prior art:** Reproduce the strongest public baseline, re-check live benchmark tables/PRs/preprints immediately before claiming novelty, credit prior work explicitly, and record search scope limits.

## 2. Three-deliverable release bundle

Prepare three privacy-scrubbed public deliverables before requesting final release approval:

1. **Scrubbed GitHub bundle:** Exact inputs, independent checker, one-command reproduction, license, and explicit claim limits; scrubbed of local paths, credentials, and personal details.
2. **Zenodo DOI deposit:** Frozen release archive on Zenodo; verify the live record, **version DOI**, and **concept DOI** from the publication receipt. Deposit only after the blind clean-room referee returns ACCEPT and `egress-gate scan` passes. List the author with their ORCID, use CC-BY-4.0, disclose AI assistance truthfully, and check that `doi.org/10.5281/zenodo.<id>` resolves before linking it.
3. **Publication visual (2D/3D):** Clean, legible 2D/3D visual generated directly from verified artifact outputs (labeled axes, scale, units). Never hand-edit or fabricate data visuals.

## 3. Venue routing & human gates

| Purpose | Route and gate |
|---|---|
| Citable artifact | Zenodo deposit (verify live version DOI and concept DOI). |
| Reproducible code / certificate | Scrubbed GitHub bundle with independent checker and repro command. |
| Agent-written candidate result | **alphaXiv AI track** with explicit candidate labeling, refereed evidence, and egress checks. |
| arXiv | Live category endorsement + expert human review + human read. **Never post unreviewed AI work.** |
| Benchmark / constant table | Focused PR to upstream table with baseline credit and certificate/checker links. |

- **Human read gate:** Author must read the exact final PDF/TeX/bundle (summary approval is not a read) and explicitly approve the specific version and venue. Disclose AI assistance truthfully; never list AI as an author.

## 4. Record & announce once

- Save the live version, receipt, version/concept DOI, and direct URL in `$SCIENCE_PUBLISH_DIR`.
- Only after the artifact is publicly live, announce it **once** using `x-publish` (passing `xlint.py` and `FACTS.md` verification). Never announce a held or unlive submission as published.
