---
name: science-publish
description: Refereed open-science release checklist covering independent adversarial refereeing, prior-art verification, Zenodo DOI deposits, scrubbed GitHub artifact bundles, 3D/publication visuals, and truthful authorship gates.
---

# Refereed Open-Science Release Checklist

Route an open-science result to suitable repositories, preprint venues, and specialist channels only after independent verification, prior-art checks, privacy scrubbing, and explicit human review.

Store any private portfolio tracker, account status, or local venue notes in a sidecar directory outside public repos:

```sh
export SCIENCE_PUBLISH_DIR="${SCIENCE_PUBLISH_DIR:-~/.local/share/science-publish}"
```

Always check the live venue account/receipt and the result's `REPORT.md`, `PRIOR_ART.md`, and checker output rather than relying on a stale summary heading.

## 1. Independent adversarial referee gate

- **Formal / exact claims:** Require exact certificates and an independent checker run directly on the released artifact bundle. Where the target venue has an automated machine checker (for example Lean CI), the machine checker is the primary gate, with adversarial review following merge.
- **Empirical / computational claims:** Require reproducible inputs, frozen evaluation splits, baselines/controls, and an independent adversarial referee (ideally a different model family than the solver) that rebuilds the claim from scratch and attempts to break it.
- **Status labels:** Keep `candidate`, `unrefereed`, `independently checked`, and `expert-reviewed` strictly distinct in every title, abstract, and summary. Never present empirical evidence as an exact mathematical certificate.

## 2. Prior-art and baseline check

- Read and reproduce the strongest relevant public baseline before claiming an improvement.
- Re-check live benchmark tables, open pull requests, recent preprints, and public repositories immediately before making any novelty or record claim.
- Credit prior constructions, datasets, and authors explicitly, stating exactly what the new contribution adds.
- Record search scope and limits; "not found" is never proof that no prior work exists.
- Where a domain specialist can review or co-own the argument, prepare a focused collaboration note for human approval before posting an unreviewed preprint.

## 3. Human reading and authorship gates

- Present the exact final PDF, TeX, or bundle to the human author and confirm they have **read** it. A casual "go ahead" on form choices is not a read.
- State the venue's authorship and verification attestation plainly before confirmation; never certify review or understanding the author has not done.
- Obtain explicit approval for the specific version and specific venue (approval for one draft or venue does not carry over).
- Disclose AI assistance truthfully; never list an AI system as an author.

## 4. Artifact bundle, Zenodo DOI, and 3D visual

Prepare three concrete, privacy-scrubbed public deliverables before requesting final release approval:

1. **Scrubbed GitHub bundle:** Exact inputs, independent checker, one-command reproduction instructions, license, and explicit claim limits. Audit every file for private local paths, credentials, hidden metadata, or personal details before pushing.
2. **Zenodo DOI deposit:** Deposit the frozen release archive on Zenodo to mint a citable DOI. Verify the live record, version DOI, and concept DOI from the publication receipt.
3. **Publication-grade visual (2D/3D):** Generate a clean, legible 3D or high-resolution visual directly from the verified artifact outputs (with labeled axes, scale, and units) so readers can inspect the structure immediately. Never fabricate or hand-edit data visuals.

## 5. Venue routing

| Result or purpose | Route and gate |
|---|---|
| Citable preprint or artifact | Zenodo deposit for a DOI; verify record and version links from receipt. |
| Reproducible certificate / code | Scrubbed GitHub repository with inputs, independent checker, and repro commands. |
| arXiv | Confirm live category endorsement. **Do not post unreviewed AI work.** Require expert human review and responsibility for the argument in addition to author read and approval. |
| Agent-written candidate result | Dedicated AI-candidate preprint track (for example alphaXiv AI track) with explicit candidate labeling, refereed evidence, and full egress checks. |
| Benchmark or constant table | Focused PR to the upstream table with baseline credit, exact bound, and certificate/checker links. |

Check live venue rules at submission time; never rely on cached assumptions. A DOI or moderation queue does not establish mathematical or empirical correctness.

## 6. Verify, record, and announce once

- Re-read the live published record and preserve the exact version, receipt, DOI/identifier, and direct URL in `$SCIENCE_PUBLISH_DIR`.
- Only after the artifact is publicly live, announce it **once** using `x-publish` (passing its `xlint.py` check and `FACTS.md` verification).
- If a submission is held or blocked, record the actual status and next prerequisite; never announce an unlive submission as published.
