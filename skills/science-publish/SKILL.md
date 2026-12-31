---
name: science-publish
description: Refereed open-science release checklist covering independent adversarial refereeing, 4-level status taxonomy, 3-deliverable release bundles (scrubbed GitHub, Zenodo version/concept DOI, 2D/3D visual), alphaXiv AI-track routing, and announce-once gates.
---

# Refereed Open-Science Release Checklist

If `~/.config/rstack/science-publish.local.md` exists, read it first: it holds this machine's private additions and overrides and wins where it differs.

Release an open-science result only after independent verification, privacy scrubbing, and explicit human review. Store private trackers, receipts, and venue notes in a local sidecar outside public repos:

```sh
export SCIENCE_PUBLISH_DIR="${SCIENCE_PUBLISH_DIR:-~/.local/share/science-publish}"
```

Verify live venue receipts alongside `REPORT.md`, `PRIOR_ART.md`, and checker output rather than trusting stale summaries.

## 1. Referee gate & status taxonomy

- **Formal / exact claims:** Require exact certificates and an independent checker on the released bundle (or the venue's machine checker, e.g., Lean CI, followed by adversarial review).
- **Empirical / computational claims:** Require frozen splits, reproducible baselines, and an independent adversarial referee (ideally a different model family than the solver) that rebuilds and tries to break the claim.
- **Exact status labels:** Keep all four labels strictly distinct across titles, abstracts, and summaries: `candidate`, `unrefereed`, `independently checked`, and `expert-reviewed`. Never present empirical evidence as an exact certificate.
- **Literature-audit severity (ERROR `error.reviews` standard) & "Claim → Reality" Rule:** Classify verified paper/RCT discrepancies in plain English as `Not an error`, `Minor` (COPE `Erratum`), `Major` (COPE `Correction (Corrigendum)`), or `Fatal` (COPE `Expression of Concern or Retraction`). Dual-refereed `Fatal` and `Major` findings trigger the polite, flexible 2-day author right-of-reply gate. In every audit post, reply, AND PNG card, NEVER just list paper counts or raw p-values (`"3 p-values flipped NS"`); ALWAYS state in plain English (1) what the paper claimed in the real world (*"Paper claimed X works / causes Y"*) and (2) what actually changed once fixed (*"Fact check: it vanishes into noise / the model peeked at the test set"*), so a non-scientist immediately sees *why it matters*.
- **Prior art:** Reproduce the strongest public baseline, re-check live benchmark tables/PRs/preprints immediately before claiming novelty, credit prior work explicitly, and record search scope limits. "I did not find it" is not evidence that no prior work exists.
- **Referee rounds converge:** At most three blind rounds. A result is releasable on ACCEPT, ACCEPT_WITH_EDITS, or a final round with nothing FATAL (core claim wrong, already known, an artefact, or does not reproduce); anything less ships as a stated limitation.
- **Machine-checked venues:** Where the venue has a machine checker (e.g., Lean CI), the checker is the gate and the adversarial referee can follow after merge.
- **Expert collaboration:** Where a specialist can own the explanation and check the argument, offer them collaboration (outreach goes through human approval) instead of posting unreviewed work.

## 2. Three-deliverable release bundle

Prepare three privacy-scrubbed public deliverables before requesting final release approval:

1. **Scrubbed GitHub bundle:** Exact inputs, independent checker, one-command reproduction, license, and explicit claim limits; scrubbed of local paths, credentials, and personal details.
   **Required after every export, before any push or Zenodo upload:** `release-check SRC OUT --changed-list CHANGED` (`rstack/tools/release-check`), where SRC is the tree you exported from, OUT the export, and CHANGED the files a scrubber was meant to edit. It must exit 0. It fails a file that no longer parses, an undeclared change, a declared change that alters line count, line endings or encoding, any changed binary, a leak (home, /Volumes and temp paths, emails, shell prompts, embargo markers, your private patterns; also inside zip/npz members, PNG text, pickles and UTF-16), a `.git` folder or dotfile, and a checksum that doesn't verify. Checksum files that list inputs the release doesn't ship pass with `--allow-unshipped` (plus `--fetch-manifest FILE` for inputs SRC holds but a script downloads), and deliberate path scrubs pass when declared in `--changed-list` or a `STAGING_CHANGES.tsv` (path, source_sha256, staged_sha256). Both show up as INFO counts. Fix a finding at the source and export again. Never edit OUT by hand and never rewrite a checksum to make it pass. Then run `egress-gate scan OUT`. On 12-14 a scrubber cut lines at a marker and a release shipped 48 broken files.
2. **Zenodo DOI deposit:** Frozen release archive on Zenodo; verify the live record, **version DOI**, and **concept DOI** from the publication receipt. Mint one for every refereed discovery, after the blind clean-room referee converges and `egress-gate scan` passes. List the author with their ORCID, use CC-BY-4.0, disclose AI assistance truthfully, and check that `doi.org/10.5281/zenodo.<id>` resolves (HTTP 200) before linking it. Add the DOI badge to the repo README and put the DOI in the announcement's receipts.
3. **Publication visual (2D/3D):** Clean, legible 2D/3D visual generated directly from verified artifact outputs (labeled axes, scale, units). Never hand-edit or fabricate data visuals.

## 3. Venue routing & human gates

| Purpose | Route and gate |
|---|---|
| Citable artifact | Zenodo deposit (verify live version DOI and concept DOI). |
| Reproducible code / certificate | Scrubbed GitHub bundle with independent checker and repro command. |
| Agent-written candidate result | **alphaXiv AI track** with explicit candidate labeling, refereed evidence, and egress checks. |
| Mathematics or theoretical CS | Hexagon: TeX source, ORCID identity, truthful AI disclosure (AI cannot be an author); link checkers/certificates from GitHub or Zenodo. Not for astronomy. |
| Planet candidate | A short research note (e.g., RNAAS) under its current authorship/AI rules, then the matching ExoFOP community TOI record with candidate status and linked evidence. |
| arXiv | Live category endorsement + expert human review + human read. **Never post unreviewed AI work.** |
| Benchmark / constant table | Focused PR to upstream table (e.g., [Tao's optimization-constants table](https://github.com/teorth/optimizationproblems)) with baseline credit and certificate/checker links. |

Check current venue requirements and account limits at preparation time. Venue moderation and a DOI do not establish correctness.

- **Human read gate:** Author must read the exact final PDF/TeX/bundle (summary approval is not a read) and explicitly approve the specific version and venue. Disclose AI assistance truthfully; never list AI as an author.
- **Truthful attestation:** Any attestation states what the human actually did (e.g., "directed the work; AI agents did the analysis; numbers reproduced by a blind referee and bundled scripts"). Never certify a review, verification or understanding that did not happen. Signing a sworn or signed attestation is always the human's own action.

## 4. Record & announce once

- Re-read the saved record. A submit click, an incomplete draft or a moderation hold is not publication; if it is blocked or held, report the actual status and the next prerequisite.
- Save the live version, receipt, version/concept DOI, and direct URL in `$SCIENCE_PUBLISH_DIR`.
- Only after the artifact is publicly live, announce it **once** using `x-publish` (passing `xlint.py` and `FACTS.md` verification). Never announce a held or unlive submission as published, and never post a second announcement from another session.
- **Instagram video:** Publish each video once as a Reel with sharing to the main feed on (Zernio: one upload with `platformSpecificData.shareToFeed: true`). Check the published Reel's placement; if one is missing, inspect the existing post rather than uploading a duplicate.
