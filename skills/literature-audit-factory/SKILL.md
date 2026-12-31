---
name: literature-audit-factory
description: End-to-end forensic auditing of academic papers, clinical trials (RCTs), and meta-analyses on primary JATS XML and trial registries. Make sure to use this skill whenever the user wants to audit a published paper, scan PMC/JATS XML for impossible CIs, Statcheck errors, Table-1 arithmetic, GRIM, or duplicated columns, check ClinicalTrials.gov outcome switching or CONSORT participant flow, classify findings under the ERROR (error.reviews) severity standard (Not an error / Minor / Major / Fatal), or send polite Fatal/Major author right-of-reply emails with a flexible 2-day notice (always granting extensions on request). Don't use for astronomy/Earth primary-archive sweeps (`astronomy-earth-factory`) or AI model benchmarks (`benchmark-factory`).
---

# Literature & Clinical Trial Audit Factory (`literature-audit-factory`)

Use this skill to systematically audit published papers, clinical trials (RCTs), meta-analyses, or replication archives for reproducible numerical, statistical, and reporting discrepancies.

Every rule in this workflow is distilled from empirical audits of open-access biomedical and economics literature (JATS XML articles and replication archives). Stage 1 is fully automated in pure Python 3.10+ stdlib (`scripts/screen_paper.py`); Stages 2 through 5 combine deterministic registry/supplement checks, independent dual-lab LLM refereeing, and the standing autonomous Stage-5 right-of-reply gate for dual-refereed `Fatal` and `Major` findings.

---

## Core Principle: Judge Consequence, Never Intent

- **Primary sources only:** always download and verify against raw JATS XML (PMC / Europe PMC), publisher PDFs, ClinicalTrials.gov v2 API records, or deposited replication archives. Never rely on search snippets or secondary summaries.
- **No accusation of intent:** classify every verified finding strictly by its mathematical reproducibility and its impact on the paper's claims using the canonical **ERROR (`error.reviews`) plain-English standard** (`Not an error`, `Minor`, `Major`, or `Fatal`).
- **Deterministic first, LLM referee second:** run `scripts/screen_paper.py` (pure Python 3 standard library, zero external dependencies) to generate exact candidate flags before spending model reasoning on adjudication.

---

## Stage 1: Deterministic Multi-Detector Screening (`scripts/screen_paper.py`, `scripts/screen_supplements.py`, `scripts/screen_papermill.py`, `scripts/screen_design.py`)

Run the unified scanner on a single paper (`.xml`, `.xml.gz`, `.txt`, `.md`), supplementary spreadsheet (`.xlsx`, `.csv`, `.tsv`), or a directory of files:

```bash
python3 skills/literature-audit-factory/scripts/screen_paper.py path/to/paper.xml
python3 skills/literature-audit-factory/scripts/screen_paper.py path/to/rct.xml --ctgov --json
python3 skills/literature-audit-factory/scripts/screen_design.py path/to/rct.xml --ctgov-fixture ctgov.json --json
python3 skills/literature-audit-factory/scripts/screen_paper.py path/to/supplement.xlsx --json
python3 skills/literature-audit-factory/scripts/screen_supplements.py path/to/supplements_dir/ --json
python3 skills/literature-audit-factory/scripts/screen_papermill.py path/to/citation_corpus.json --citation-graph --json
python3 skills/literature-audit-factory/scripts/screen_paper.py path/to/papers_dir/ --json > scan_flags.json
python3 skills/literature-audit-factory/scripts/screen_paper.py path/to/rct.xml --carlisle --json
```

### The 18 Built-In Detector Families (XML/Text + Supplements + PRNG + OOXML + Paper-Mill + Stage-2 Design/Selective-Reporting)

| # | Detector(s) | What It Checks | Built-In False-Positive Guards |
|---|---|---|---|
| 1 | `CI_OUTSIDE`, `CI_INVERTED`, `CI_NEGATIVE_RATIO` | Point estimate outside its own 95% CI, inverted bounds (`LCL > UCL`), or negative bounds on ratio metrics (`HR`, `OR`, `RR`, `aHR`, `aOR`, `aRR`, `sHR`, `IRR`, `EXP(B)`), plus percentage/difference CIs in prose, structured tables, and review-table prose cells. | 0.015 rounding margin; skips scale-mismatched `%` vs proportion pairs. |
| 2 | `STATCHECK_DECISION_ERROR`, `IMPOSSIBLE_STAT` | Recomputes exact two-tailed p-values with rounding-interval bounds for `t(df)`, `F(df1, df2)`, `chi2(df)`, `r(df)`, and `z` across abstract/body text (preserving JATS `<sup>` scientific notation, `<sub>` df, Unicode superscripts, and thousands commas). Flags gross significance flips (`p < 0.05` vs recomputed `>= 0.05`, or vice versa) and impossible stats (`p > 1`, `|r| > 1`, negative `F`/`chi2`). | Negative lookahead prevents truncating `2.7 x 10^-6`; skips one-tailed tests when `one-tailed`/`directional` is stated; skips non-sig flips near multiple-testing adjustment keywords (`Bonferroni`, `FDR`, `Holm`, `Tukey`, etc.); skips coordinate/redshift `z`. |
| 3 | `TABLE_PCT_MISMATCH`, `PCT_GT_100`, `SEX_SUM_EXCEEDS_N`, `ARM_SUM_MISMATCH` | Generalized to 1, 2, or 3+ columns: flags percentages `> 100%`, arm counts summing differently from `Total` column, `Male + Female > N`, `Male% + Female% != 100%` when counts exhaust `N`, and `k (pct%)` mismatches where `k > N` or printed `%` is impossibly lower than `100*k/N`. | Evaluates multiplicative headers (`n = 17 x 7` patient-days); skips row-percentage tables where arm `%` sums to `100%`; accounts for smaller subgroup denominators (`n_sub < N` can only inflate `%`, never deflate it). |
| 4 | `TABLE_2X2_FLIP`, `INLINE_2X2_FLIP` | Recomputes exact two-sided Fisher, Pearson chi2, and Yates chi2 p-values for 2-arm table count rows and inline `a/n vs b/m, p = ...` prose comparisons. | Requires all 3 tests (Fisher, Pearson, Yates) to cross the significance threshold (`< 0.05` vs `> 0.12`, or `> 0.12` vs `< 0.01`). |
| 5 | `TABLE_MEAN_SD_FLIP` | Recomputes Student and Welch two-sample t-tests from 2-arm `mean +/- SD` table rows. | Excludes tables mentioning `SEM`/`SE`/`IQR`/`median` unless explicit SD is confirmed; requires both Student and Welch p-values to flip. |
| 6 | `TABLE_ANOVA_FLIP` | Recomputes one-way ANOVA F-test p-values for `>= 3`-arm independent-group `mean +/- SD` tables. | Excludes repeated-measures/timepoint headers (`before`/`after`/`baseline`/`week N`/`month N`) and non-parametric tables (`Kruskal-Wallis`, `Friedman`). |
| 7 | `DUPLICATED_COLUMN`, `DUPLICATED_ROW` | Detects identical numeric table columns (`>= 3` distinct numeric cells) and identical numeric rows under different labels. | Excludes known synonymous metric headers (`TPR`/`Recall`/`Sensitivity`, `PPV`/`Precision`, `TNR`/`Specificity`). |
| 8 | `GRIM_INCOMPATIBLE` | Granularity-Related Inconsistency of Means (Brown & Heathers 2017) on integer-valued clinical scales (`MMSE`, `MoCA`, `BDI`, `PHQ-9`, `GAD-7`, `HAM-D`, `MADRS`, `PANSS`, `NIHSS`, `APACHE`, `SOFA`, `GCS`, `KPS`, `Barthel`, `mRS`, `UPDRS`) where `n < 10^dec`. | Exact `Decimal` arithmetic under `ROUND_HALF_UP` and `ROUND_HALF_EVEN`; excludes half-point scales (e.g., EDSS); flag must be verified for complete-case integer scoring (undisclosed missingness can shift `n`). |
| 9 | `CARLISLE_BASELINE` (`--carlisle`, **exploratory**) | Rounding-controlled Monte Carlo one-way ANOVA across Table 1 baseline continuous covariates combined via Stouffer's Z (Carlisle 2017). | Exploratory triage only: deduplicates collinear clinical families, flags extreme tails (`p < 1e-4` or `p > 0.9999`), and requires confirming the table is a randomized baseline table plus empirical correlated-covariate null calibration before formal inference. |
| 10 | `SUPP_DIGIT_SWAP_BLOCK`, `SUPP_EXACT_DUPLICATE_BLOCK`, `SUPP_FIXED_OFFSET_BLOCK`, `SUPP_SHUFFLED_OR_TRANSPOSED_BLOCK` (`scripts/screen_supplements.py`, auto-dispatched for `.xlsx`/`.csv`/`.tsv`) | Pure-Python stdlib (`zipfile` + `xml.etree.ElementTree` + `csv` + `struct`) supplementary spreadsheet scanner for within-sheet and cross-sheet near-duplicate rectangular blocks with single-digit edits (substitutions, transpositions, indels), exact copied blocks, constant additive-offset column copies, **order-independent numerical fingerprinting** (multiset / sorted rounded-value signatures catching shuffled-row or transposed col-vs-row copies), and **IEEE-754 `float32` precision round-trip + ADC quantization-grid step forensics** on flagged digit-swap and fixed-offset cells. Clean-room MIT implementation inspired by forensic metascience spreadsheet-block screening concepts highlighted by The Metascience Observatory. | Informative-value filter (skips zeros, small ints, years, low-sig constants); monotone arithmetic/geometric progression guard; rounding/truncation guard; metadata/axis header guard; misaligned-row empirical Fisher's exact test with Bonferroni search-space adjustment; IEEE-754 `float32` ULP and ADC quantization-step diagnostics. |
| 11 | `TORTURED_PHRASE` (`scripts/screen_papermill.py`, auto-run in `screen_paper.py`) | Deterministic paper-mill synonym-substitution detector (Cabanac, Labbe & Magazinov 2021) catching classic tortured phrases (`bosom peril`, `counterfeit consciousness`, `colossal information`, `profound neural`, `arbitrary woodland`, `flag to commotion`, `mean squared blunder`, etc.). | Meta-research context guard skips papers explicitly studying tortured phrases / paper mills. |
| 12 | `CITATION_RING_CLIQUE`, `BURSTY_SELF_CITATION`, `RECYCLED_REFERENCE_LIST` (`scripts/screen_papermill.py`, offline JSON or opt-in OpenAlex/Crossref API) | Citation-mill graph & reference-list screener computing reciprocal citation clique density (`>=3` nodes, density `>=0.65`, reciprocal `>=0.50`), bursty self-citation ratio (`>=40%`, `>=8` self-cites, `>=70%` in `<=2` years), and recycled reference-list Jaccard overlap (`>=0.60` across `>=15`-ref papers). | Excludes **co-author consortium edges** before flagging `CITATION_RING_CLIQUE` components and excludes same-author pairs from `RECYCLED_REFERENCE_LIST` so legitimate labs and consortia are never false-flagged. |
| 13 | `OUTCOME_SWITCHING` (`scripts/screen_design.py`, auto-wired; opt-in `--ctgov` live API or `--ctgov-fixture` offline JSON) | Extracts NCT IDs (`NCT\d{8}`) from JATS XML / text and compares ClinicalTrials.gov v2 registered primary/secondary outcomes and target enrollment against the paper's abstract/results primary endpoint, flagging unreported primaries, demoted primaries, promoted secondaries, and `>=25%` sample-size shortfalls. | Opt-in network (`--ctgov`) so default scans stay 100% offline/deterministic; default **own-trial NCT filter** prioritizes NCTs in abstract/trial-registration metadata or with title-to-CT.gov token overlap `>= 0.25` and skips comparator trial citations in Discussion; skips secondary measures that substantially overlap a registered primary. |
| 14 | `SUBGROUP_SPIN` (`scripts/screen_design.py`, auto-run in `screen_paper.py`) | Flags abstracts/conclusions where the stated primary endpoint is non-significant (`p > 0.05` / `"no significant difference"`) while the conclusion highlights a secondary or subgroup `p < 0.05` with celebratory framing. | Skips papers disclosing multiplicity adjustment (`Bonferroni`, `Holm`, `FDR`, `gatekeeping`, etc.) or explicit exploratory/hypothesis-generating caveats. |
| 15 | `CONSORT_ATTRITION_IMBALANCE` (`scripts/screen_design.py`, auto-run in `screen_paper.py`) | Extracts randomized vs analyzed `N` per arm from JATS XML CONSORT/disposition tables or prose and flags severe overall attrition (`>=25%`) or differential arm attrition (`>=10` percentage-point gap between arms). | Skips papers explicitly disclosing ITT missing-data imputation or attrition sensitivity analyses (`multiple imputation`, `tipping-point`, `MMRM`, `LOCF`, etc.). |
| 16 | `UNADJUSTED_MULTIPLICITY` (`scripts/screen_design.py`, auto-run in `screen_paper.py`) | Flags papers reporting `>=10` distinct hypothesis-test p-values in results/tables with borderline `0.01 <= p < 0.05` headline findings and zero mention of multiplicity adjustment. | Excludes baseline demographic tables and alpha-threshold definitions (`p < 0.05 was considered significant`); skips any paper mentioning Bonferroni, Holm, FDR, Benjamini-Hochberg, Tukey, etc. |
| 17 | `SUPP_PRNG_SEED_MATCH` (`scripts/prng_fingerprint.py`, auto-run in `screen_supplements.py`) | Affine-invariant rank-permutation PRNG seed fingerprinting over common seeds (`0..1000`, `1234`, `12345`, `2020..2027`, `9999`, etc.) across Python `random.Random` (`.random`/`.gauss`), NumPy `RandomState` MT19937 (`.rand`/`.randn`), and NumPy `default_rng` PCG64 (`.random`/`.normal`). | Requires `N >= 10`, bounded tie expansion, positive slope `a > 0`, and full-column OLS affine fit `R^2 > 0.999999` (0.0% false-positive rate on independent measurements). |
| 18 | `OOXML_VOLATILE_FORMULA`, `OOXML_HIDDEN_SHEET`, `OOXML_STYLE_FRACTURE`, `OOXML_CALCCHAIN_ANOMALY` (`scripts/ooxml_forensics.py`, auto-run on `.xlsx` in `screen_supplements.py`) | Pure-stdlib OOXML (`.xlsx`) XML tampering & provenance checks: live volatile/random formulas (`RAND`, `RANDBETWEEN`, `RANDARRAY`, `NORM.INV`, `NORMINV`) in `<f>` tags, `veryHidden` and numeric `hidden` scratch sheets, isolated `1..3` outlier style/font `s="..."` indices in `>=15`-row uniform numeric columns, and non-monotonic late-edited `calcChain.xml` anomalies. | Skips text-only/empty hidden sheets (`< 6` numeric cells), excludes Total/Mean/Summary rows and formula cells from style-fracture outliers, accepts both ascending and reverse-prepend descending `calcChain.xml` blocks, and ignores complex non-sequential formula DAGs. |

---

## Mode 2: Author / ORCID Publication Portfolio Sweep (`scripts/fetch_author_portfolio.py`)

To screen an author's open-access publication portfolio reproducibly without homonym conflation, fetch a deduplicated manifest via OpenAlex and Europe PMC (pure Python 3.10+ stdlib), optionally download open-access JATS XML, and run Stage 1 across the directory:

```bash
python3 skills/literature-audit-factory/scripts/fetch_author_portfolio.py --orcid 0000-0002-1825-0097 --limit 25 --json
python3 skills/literature-audit-factory/scripts/fetch_author_portfolio.py --author "Jane Doe" --institution "Stanford" --download-xml ./portfolio_xml/
python3 skills/literature-audit-factory/scripts/screen_paper.py ./portfolio_xml/ --json > portfolio_flags.json
```

**Mandatory Neutrality & Governance Guardrails (Mode 2):**
- **Disambiguate first:** Always prefer `--orcid`. If `--author` matches multiple distinct OpenAlex profiles, the helper halts with `DISAMBIGUATION_REQUIRED` rather than conflating homonymous researchers.
- **No accusation or targeting:** Portfolio sweeps measure mathematical reproducibility across a corpus, never intent. Every raw flag is strictly a triage candidate until verified under Stage 3 (ERROR `error.reviews` Severity Taxonomy: `Not an error` / `Minor` / `Major` / `Fatal`) and Stage 4 (dual cross-lab blind refereeing + Crossref/PubPeer erratum check).
- **Polite, flexible 2-day Fatal/Major author right-of-reply:** Dual-refereed `Fatal` AND `Major` findings (with 0 Crossref errata and 0 PubPeer threads) proceed automatically through the Stage 5 voice-gated corresponding-author notification workflow (never email authors over `Minor` typos; state the polite 2-day window and explicitly offer to wait if they need more time).

---

## Stage 2: Automated & Manual Protocol, Registry, CONSORT & Replication-Archive Checks (`scripts/screen_design.py`)

Beyond XML arithmetic, Stage 2 combines automated pure-stdlib screening (`scripts/screen_design.py`, auto-wired into `screen_paper.py`) with manual replication-archive verification:

1. **ClinicalTrials.gov v2 API Registry Comparison (`OUTCOME_SWITCHING`, `--ctgov` or `--ctgov-fixture`):**
   - Automatically extracts `NCT\d{8}` IDs with the default **own-trial NCT filter** (prioritizing NCTs in abstract/trial-registration metadata or title-to-CT.gov token overlap `>= 0.25`, skipping comparator citations in Discussion), compares registered primary/secondary outcomes against published abstract/results primary endpoints (unreported primaries, demoted primaries, promoted secondaries), and flags `>= 25%` enrollment shortfalls. Also manually check completion status for ghost trials (completed `>= 24` months ago with zero results posted or published).
2. **CONSORT Participant Flow, Attrition & Spin (`CONSORT_ATTRITION_IMBALANCE`, `SUBGROUP_SPIN`, `UNADJUSTED_MULTIPLICITY`):**
   - Automatically flags severe overall attrition (`>= 25%`) or differential arm attrition (`>= 10pp`) without ITT/sensitivity disclosure, non-significant primary endpoints spun via unadjusted subgroup/secondary `p < 0.05` conclusions, and `>= 10` unadjusted hypothesis-test p-values with borderline `0.01 <= p < 0.05` findings.
   - Manually reconcile `Assessed -> Excluded -> Randomized -> Allocated -> Lost to Follow-Up -> Analyzed` per arm and test whether restoring dropouts flips the primary outcome.
3. **Replication Archive & Source-Data Checks (`.xlsx`, `.csv`, `.dta`, `.log`, `.tex`):**
   - Scan all numeric columns (`n >= 30`, `>= 12` unique values) for exact or affine duplicates (`y = a*x + b` with residual `<= 1e-7 * ptp(y)`).
   - Check printed summary tables for feasibility (`min <= mean <= max`, `sd >= 0`, `n >= 0`) and cross-check printed table stats against raw deposited vectors.
   - Audit analysis scripts for undocumented missing or restricted inputs.

---

## Stage 3: ERROR (`error.reviews`) Severity Taxonomy & COPE Mapping

Classify every verified discrepancy by its **most severe** confirmed effect on the paper's claims using the plain-English **ERROR (`error.reviews`)** standard mapped to COPE publication outcomes:

| Severity | COPE Outcome | Legacy Alias | Definition |
|---|---|---|---|
| **`Not an error`** | No action | `Level-0` | No reproducible error after primary-source check, or apparent flag is explained by an explicit adjustment, SEM/IQR convention, subgroup denominator, or already-published erratum/retraction. |
| **`Minor`** | `Erratum` | `Level-1` | Reproducible cosmetic/display typo in labels, headers, dropped minus/decimal sign, or a secondary/baseline table cell that leaves all quantitative findings and conclusions intact. |
| **`Major`** | `Correction (Corrigendum)` | `Level-2` | Reproducible numerical, statistical, or reporting error that materially alters a reported effect size, p-value, or secondary/subgroup claim, while the primary headline conclusion survives on unaffected evidence. |
| **`Fatal`** | `Expression of Concern or Retraction` | `Level-3` | Reproducible error in the primary endpoint or ITT analysis that flips statistical significance or treatment direction of an abstract-level headline claim. |

---

## Stage 4: Dual Cross-Lab Blind Refereeing & Prior-Art Check

Never publish or escalate a raw scanner flag without completing all four gates:

1. **Exact Primary-Source Reproduction:** Write a standalone, self-contained Python script that reproduces the discrepancy directly from the archived XML/PDF/registry record.
2. **Prior-Art & Erratum Check:** Query Crossref (`api.crossref.org/works/<DOI>`) for existing corrections/retractions and check PubPeer so you never report an already-corrected error as novel.
3. **Blue Team / Red Team Adjudication:**
   - *Blue Team (Defense):* Steelman every benign explanation (SEM vs SD, adjusted vs unadjusted p-value, one-tailed test, undisclosed missingness, figure vs table contradiction, log-odds vs OR).
   - *Red Team (Verification):* Verify exact quotes, cell coordinates, and arithmetic proofs.
4. **Dual Cross-Lab Blind Refereeing:** Send the anonymized evidence packet (exact quotes, XML table, reproduction script, no prior verdict) independently to **two distinct model families** (e.g., Claude + GPT/Codex). Downgrade split `Fatal` verdicts to `Major` unless both referees independently confirm a primary conclusion reversal.

---

## Stage 5: Standing Autonomous 2-Day Author Right-of-Reply Gate (`Fatal` & `Major`)

For every **dual-refereed `Fatal` AND `Major` finding** (confirmed independently by two distinct model families, with **0 Crossref errata** and **0 PubPeer threads**; never waste authors' time on `Minor` typos), the pipeline runs autonomously without manual approval bottlenecks:

1. Extract corresponding author name and email from the primary XML/PDF.
2. Draft a polite, neutral, collegial, non-accusatory email (zero em dashes, signed `<Owner Name, PhD>`) containing:
   - Exact paper citation, journal, and DOI.
   - Plain-text factual summary of the reported number vs. recomputed result.
   - Link to the archived reproduction script and primary data.
   - Explicit question asking whether there is an unreported analysis detail, data-entry typo, or planned correction, and whether the overall conclusion still stands or changes.
   - A **polite, flexible 2-day right-of-reply notice** (*"I plan to share a brief, neutral technical note in two days; if you need more time to check your files, just let me know and I will be glad to wait"*), immediately granting any extension an author requests.
3. Gate the draft through `email-voice-gate.py --academic` (must pass with zero em dashes and proper `<Owner Name, PhD>` academic sign-off).
4. Send directly via `gmail mutate send` / `author_notify.py` without waiting for manual approval, and log the notification in an idempotent ledger keyed by DOI so no author is ever emailed twice.

---

## Stage 6: Calibration & Verification Harness (`scripts/eval_recall_precision.py`)

Verify the scanner at any time with zero external files:

```bash
python3 skills/literature-audit-factory/scripts/eval_recall_precision.py --self-test
```

Evaluate against your own labeled gold-set manifest of real papers (Positives + Clean Controls):

```bash
python3 skills/literature-audit-factory/scripts/eval_recall_precision.py --manifest path/to/gold_manifest.json --json
```

When auditing a new corpus at scale, always run **both**:
1. **Synthetic XML Mutation Injection-Recovery** (`N >= 100`, 50 mutated across detector classes + 50 untouched controls) to measure conditional recall and expose blind spots.
2. **Unflagged Sample Audit** (`N >= 50` scanner-clean papers audited manually/by AI referees) to bound the False Omission Proportion (FOP).

### Reference Calibration Performance (`scripts/screen_paper.py`)

Evaluated on three benchmarks (Python 3.10+ stdlib only, zero external dependencies):

| Benchmark | Positives / Negatives | Precision | Recall (95% Wilson CI) | F1 | Notes |
|---|---:|---:|---:|---:|---|
| Built-in `--self-test` | 32 / 15 | 100.0% | 100.0% | 100.0% | Reproducible out of the box; covers all 8 non-Carlisle XML detector categories + 4 supplementary spreadsheet duplication classes + affine-invariant PRNG seed fingerprinting + 4 OOXML `.xlsx` tampering/provenance checks + paper-mill/citation-mill checks + 4 Stage-2 design/selective-reporting detectors (`OUTCOME_SWITCHING`, `SUBGROUP_SPIN`, `CONSORT_ATTRITION_IMBALANCE`, `UNADJUSTED_MULTIPLICITY`) + all regression guards |
| Internal development gold set (real verified-error corpus + unflagged controls) | 69 / 50 | 97.2% | 100.0% (94.7–100.0%) | 98.6% | 100.0% detector-family recall (69/69); 2 flagged controls conservatively scored as FP against frozen labels |
| Conditional synthetic XML mutation injection-recovery (`seed=20261230`) | 50 / 50 | 96.2% | 100.0% (92.9–100.0%) | 98.0% | 10/10 across all 5 injected mutation classes (`CI_OUTSIDE`, `DUPLICATED_COLUMN`, `TABLE_2X2_FLIP`, `TABLE_MEAN_SD_FLIP`/`TABLE_ANOVA_FLIP`, `PCT_GT_100`/`TABLE_PCT_MISMATCH`) |

**Methodological caveats (mandatory disclosure):**
- **Base-rate / selection bias:** The internal gold set is enriched (58% positives). At realistic open-literature error prevalence (~1%), a ~4% false-positive rate yields ~20% raw scanner precision — which is why **Stage 4 blind adjudication is mandatory** before any external claim.
- **Development-set separation:** Detector thresholds and guards were hill-climbed on the internal 69-paper gold set; always re-calibrate on an independent unseen holdout when entering a new journal family or discipline.

