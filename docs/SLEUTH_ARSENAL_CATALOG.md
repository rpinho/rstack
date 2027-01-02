# 52-Sleuth Open-Science Forensic Arsenal Catalog

**Source Ledger:** `rpinho/science/prevalence_meta_audit/detectives_ledger.json` (`v4`, `52` projects, investigators, and datasets)
**Implementation Package:** `tools/sleuth_arsenal/`
**CLI Entrypoint:** `python3 tools/sleuth_arsenal/scan.py --input <xml_or_text_or_csv_or_dir>`

This document catalogs every distinct forensic technique surveyed across the 52 open-science audit projects and sleuths in our ledger, and maps each project to the deterministic detectors implemented in `tools/sleuth_arsenal/`. All detectors run locally with zero API keys, zero network calls, and zero `assert` statements (`python3 -O` safe).

---

## 1. Forensic Technique Taxonomy

Across all 52 projects, forensic methods group into 8 distinct technical families. Five high-yield deterministic families are implemented directly in `tools/sleuth_arsenal/`, while the remaining three rely on external registries, code execution, or BLAST/vendor databases.

| Family | Forensic Techniques | Local Module | Status |
|---|---|---|---|
| **F1. P-Hacking & Statistical Spin** | Caliper/bunching test (`[0.040, 0.050)` vs `[0.050, 0.060)`), p-curve evidential ratio (`p < 0.005` vs `0.005-0.05`), spin-phrase detection (`"marginally significant"`, `"trend toward significance"`), post-hoc subgroup-slicing and optional-stopping flags | `tools/sleuth_arsenal/phacking.py` | Implemented |
| **F2. NHST Recomputation & Granularity Arithmetic** | Exact pure-Python `t`, `F`, `chi2`, `r`, `z` to two-sided `p` recalculation with rounding-tolerant decision-error detection (`statcheck`), integer-scale mean granularity (`GRIM`), SD granularity and parity (`GRIMMER`) | `tools/sleuth_arsenal/statcheck_grim.py` | Implemented |
| **F3. Baseline Randomization, PRNG & Tabular Anomalies** | Carlisle/Stouffer/Fisher baseline p-value uniformity and excess-similarity tests, `np.random.seed` PRNG sequence fingerprinting (common seeds on Uniform/Normal), terminal-digit uniformity, duplicate rows/columns, impossible/zero variance | `tools/sleuth_arsenal/carlisle_rng.py` | Implemented |
| **F4. Paper-Mill Tortured Phrases & Synthetic Datasets** | Cabanac-style tortured-phrases dictionary (45+ canonical substitutions), undisclosed synthetic Kaggle healthcare dataset fingerprinting (El Kharoua Alzheimer's/CKD/Parkinson's/Diabetes, Sleep Health & Lifestyle, Prasad Patil Healthcare, Synthea) | `tools/sleuth_arsenal/papermill_synthetic.py` | Implemented |
| **F5. Image & Panel Duplication Screening** | Perceptual hashing (`dHash` / `aHash` with flip and rotation invariance) plus high-variance sliding-window normalized cross-correlation (`NCC r >= 0.90`) across and within extracted figure panels | `tools/sleuth_arsenal/image_dup.py` | Implemented |
| **F6. ML Data Leakage & Scientific Software Audits** | Train/test leakage taxonomy (Kapoor & Narayanan 8-class), benchmark/evaluation harness audits, upstream library bug reproduction | External / Code-Audit Lanes | Roadmap |
| **F7. Nucleotide & Commercial Reagent Verification** | `Seek & Blastn` primer/reagent sequence verification, commercial antibody catalog blot matching | External / BLAST & Vendor APIs | Roadmap |
| **F8. Registries, Retraction Tracking & Severity Taxonomy** | ERROR (`Minor`/`Major`/`Fatal`) severity classification, PubPeer/Crossref/Retraction Watch prior-art checks | Integrated via `scan.py` severity schema + `rpinho/science` prior-art scripts | Integrated |

---

## 2. Complete 52-Project Coverage Map

Every entry from `detectives_ledger.json` (`#1` through `#52`) is mapped below to its section, primary forensic method, and corresponding `tools/sleuth_arsenal/` coverage.

### Section A: Seeded Synthetic Data (PRNG) Wave (12 Entries)

| # | ID | Project / Investigator | Primary Forensic Technique | Arsenal Module Coverage |
|---:|---|---|---|---|
| 1 | `blacklight_science` | Blacklight Science (Derik Kauffman) | Large-scale PRNG seed matching (`NumPy`, `MATLAB`, `R`) on deposited source data | `carlisle_rng.py` (PRNG seed fingerprinting) |
| 2 | `metascience_observatory` | The Metascience Observatory (Dan Elton & Greg Fitzgerald) | PMC PRNG scanning, spreadsheet copy-paste detection, retracted-author image screening | `carlisle_rng.py`, `image_dup.py` |
| 3 | `chris_deweese` | Chris DeWeese | Exact `np.random.seed(42)` replay on education/survey CSVs | `carlisle_rng.py` (PRNG seed fingerprinting) |
| 4 | `sergei_pond` | Sergei Kosakovsky Pond (Temple Univ.) | Generator-family share analysis (`NumPy` vs `MATLAB`) across detected RNG hits | `carlisle_rng.py` (PRNG generator metadata) |
| 5 | `sina_booeshaghi` | Sina Booeshaghi | Peer-review distribution anomaly inspection paired with PRNG verification | `carlisle_rng.py` |
| 6 | `lior_pachter` | Lior Pachter (Caltech) | Constant-multiplier fabrication in source tables + image panel duplication | `carlisle_rng.py`, `image_dup.py` |
| 7 | `matteo_lisi` | Matteo Lisi (Royal Holloway) | Parameterized scatterplot coordinate search against `np.random.seed(42)` | `carlisle_rng.py` (linear-invariant PRNG correlation) |
| 8 | `neuroskeptic_neurostorm_catalyst` | Anonymous PubPeer Commenter & Neuroskeptic | PDF vector coordinate extraction matched to `np.random.seed(42)` Normal/Uniform calls | `carlisle_rng.py` |
| 9 | `integrityworthy` | Integrity (`@integrityworthy`) | Seed-42 replay + upper-bound AUC impossibility check on deposited data | `carlisle_rng.py`, `statcheck_grim.py` |
| 10 | `discover_dvu` | DVU (`@DiscoverDVU`) | Independent `np.random.seed(42)` replication on particle-size source data | `carlisle_rng.py` |
| 11 | `rhys_aldous` | Rhys Aldous (`@Rhysaldous`) | Repeat-author cluster mapping across PRNG-flagged papers | Registry / metadata layer (F8) |
| 12 | `david_devpsych_rng` | 'David' (Dev. Psych `rngdetect` Scanner) | Domain-wide `rngdetect` scan of developmental psychology datasets | `carlisle_rng.py` |

### Section B: Systematic AI Scanners & Open Platforms (14 Entries)

| # | ID | Project / Investigator | Primary Forensic Technique | Arsenal Module Coverage |
|---:|---|---|---|---|
| 13 | `scienceaudit_ai` | Science Audit (`scienceaudit.ai` / Jack Yuan) | Dual-AI screening of OA papers with source data (tables, NHST, images) | `statcheck_grim.py`, `carlisle_rng.py`, `image_dup.py` |
| 14 | `audit_science_marcus_buffett` | Audit Science (`audit.science` / Marcus Buffett) | Multi-modal PMC/OA pipeline: image dupes, vector/data dupes, PRNG, NHST | `scan.py` (full unified suite) |
| 15 | `melissa_duped` | DUPED (`rtrd.dev/duped/` / Melissa) | Large-scale within-paper and cross-paper figure duplication scanning | `image_dup.py` |
| 16 | `imagetwin_genai_2026` | ImageTwin (GenAI White Paper) | Figure duplication + AI-generated/edited figure disclosure screening | `image_dup.py` (duplication); GenAI classifier (external) |
| 17 | `publicpaper` | PublicPaper (`publicpaper.org` / Ben Silone) | Multi-model consensus checking of statistics, clinical tables, and citations | `statcheck_grim.py`, `phacking.py`, `carlisle_rng.py` |
| 18 | `strangemodels` | strangemodels (`strangemodels.com/index/`) | Cross-paper oncology figure region matching | `image_dup.py` |
| 19 | `casey_handmer` | Casey Handmer (Astro + Biomed Audits) | Deep quantitative recomputation + biomedical image duplication screening | `statcheck_grim.py`, `image_dup.py` |
| 20 | `anomalies_io` | anomalies.io | Searchable anomaly database across figures, statistics, and deposited data | `scan.py` (structured JSON receipt) |
| 21 | `rpinho_science` | Ricardo Pinho (`rpinho/science`) | Deterministic JATS XML arithmetic/statcheck/GRIM/Carlisle + synthetic Kaggle audit | `scan.py` (all 5 modules) |
| 22 | `simmons_llm_audits` | Simmons AI Audits (Dr. Josh C. Simmons) | High-citation social science/psychology statistical and reporting audits | `statcheck_grim.py`, `phacking.py` |
| 23 | `bunsen_pubbug` | Bunsen & PubBug (Donncha O'Toole) | Source-data recomputation + scientific software bug audits (`statsmodels`, etc.) | `statcheck_grim.py`, `carlisle_rng.py`; code audits (F6) |
| 24 | `paper_broadside` | Paper Broadside (`stlin256/paper-broadside`) | AI/ML and embodied-AI table, code, and benchmark evaluation audits | Code/benchmark leakage lane (F6) |
| 25 | `proofig_ai` | Proofig AI | Pre-publication pixel-level Western blot, microscopy, splicing, rotation/scale screening | `image_dup.py` |
| 26 | `clear_skies_papermill_alarm` | Clear Skies (`Papermill Alarm` / `Oversight`) | Paper-mill text signals + authorship/citation network risk scoring | `papermill_synthetic.py` (text signals); graph (F8) |

### Section C: Classic Peer-Reviewed Corpus Audits & Administrative Registries (9 Entries)

| # | ID | Project / Investigator | Primary Forensic Technique | Arsenal Module Coverage |
|---:|---|---|---|---|
| 27 | `carlisle_2017_anaesthesia` | John Carlisle (2017, *Anaesthesia*) | Stouffer/Fisher baseline p-value distribution test across published RCTs | `carlisle_rng.py` |
| 28 | `carlisle_2021_ipd_zombie` | John Carlisle (2020/2021, *Anaesthesia* IPD) | Pre-publication IPD duplicate rows, variance anomalies, and baseline uniformity | `carlisle_rng.py` |
| 29 | `acuna_2018_pmc_images` | Daniel Acuna, Paul Brookes & Konrad Kording (2018) | Automated PMC figure copy-move / panel reuse detection | `image_dup.py` |
| 30 | `park_byrne_labbe_seek_blastn_2022` | Yasunori Park, Jennifer Byrne & Cyril Labbe (`Seek & Blastn`) | Automated nucleotide reagent / primer BLAST verification | External BLAST lane (F7) |
| 31 | `bik_mbio_2016` | Elisabeth Bik, Arturo Casadevall & Ferric Fang (2016) | Category I/II/III Western blot and microscopy duplication screening | `image_dup.py` |
| 32 | `statcheck` | Nuijten, Hartgerink, van Assen, Epskamp & Wicherts (2016) | Automated APA NHST `t`/`F`/`chi2`/`r`/`z` p-value recalculation and decision errors | `statcheck_grim.py` |
| 33 | `grim_brown_heathers_2017` | Nick Brown & James Heathers (`GRIM` / `SPRITE`, 2017) | Integer-scale mean granularity (`GRIM`) and SD granularity (`GRIMMER`) | `statcheck_grim.py` |
| 34 | `pps_cabanac` | Problematic Paper Screener (Cabanac, Labbe & Magazinov) | Tortured phrases, SCIgen detection, and retracted-citation monitoring | `papermill_synthetic.py` |
| 35 | `retraction_watch_crossref` | Retraction Watch / Crossref (Oransky & Marcus) | Administrative retraction registry and flow tracking | Registry / prior-art layer (F8) |

### Section D: Targeted Sleuths, Investigative Projects & Bug Bounties (17 Entries)

| # | ID | Project / Investigator | Primary Forensic Technique | Arsenal Module Coverage |
|---:|---|---|---|---|
| 36 | `data_colada` | Data Colada (Simonsohn, Nelson & Simmons) | P-curve, caliper/p-hacking diagnostics, Excel/metadata tampering forensics | `phacking.py`, `carlisle_rng.py` |
| 37 | `mathluvr3000` | mathluvr3000 | Omitted patient data-point and plot-vs-table sample-size forensics | `statcheck_grim.py`, `carlisle_rng.py` |
| 38 | `american_debunk` | AmericanDebunk (AmeriFraud) | Targeted cancer-study image and panel reuse forensics | `image_dup.py` |
| 39 | `cinna_davis` | Cinna Davis | Excel exact-average formula/precision artifact forensics | `carlisle_rng.py` (duplicate/precision checks) |
| 40 | `asturias_project` | The Asturias Project | Retraction tracking + 1-in-17 NHST decision-error synthesis | `statcheck_grim.py`, `phacking.py` |
| 41 | `error_reviews` | ERROR (`error.reviews`: Elson, Arslan & Hussey) | Canonical 5-level severity taxonomy (`Not an error` to `Fatal`) + opt-in audits | `scan.py` (ERROR severity taxonomy) |
| 42 | `pubpeer` | PubPeer | Crowdsourced post-publication peer-review clearinghouse | Registry / prior-art layer (F8) |
| 43 | `kapoor_narayanan_2023` | Sayash Kapoor & Arvind Narayanan (2023) | 8-class ML data-leakage reproducibility taxonomy | ML leakage lane (F6) |
| 44 | `black_spatula_project` | The Black Spatula Project (Newman & Gibb) | Arithmetic and unit-conversion error screening | `statcheck_grim.py` |
| 45 | `yesnoerror` | YesNoError (`$YNE`) | Automated mathematical and statistical inconsistency screening | `statcheck_grim.py` |
| 46 | `sholto_david` | Sholto David | Western blot/IF duplication + commercial antibody vendor catalog audits | `image_dup.py`; vendor catalogs (F7) |
| 47 | `reese_richardson` | Reese Richardson | Paper-mill templates, tortured phrases, and antibody vendor forensics | `papermill_synthetic.py`, `image_dup.py` |
| 48 | `mu_yang` | Mu Yang | Neuroscience blot duplication and statistical consistency forensics | `image_dup.py`, `statcheck_grim.py` |
| 49 | `kevin_patrick_cheshire` | Kevin Patrick (`Cheshire`) | Western blot, microscopy, flow cytometry, and paper-mill template forensics | `image_dup.py`, `papermill_synthetic.py` |
| 50 | `leonid_schneider` | Leonid Schneider (`For Better Science`) | Institutional integrity and paper-mill case investigations | `image_dup.py`, `papermill_synthetic.py` |
| 51 | `dorothy_bishop` | Dorothy Bishop (Univ. of Oxford) | Paper-mill rings, tortured phrases, and methodological/statistical flaws | `papermill_synthetic.py`, `phacking.py` |
| 52 | `nick_wise` | Nick Wise (Univ. of Cambridge) | Paper-mill templates, tortured phrases, and citation-ring forensics | `papermill_synthetic.py` |

---

## 3. Factory Integration Guide

`tools/disease_rct_factory.py` and `tools/assembly_line.py` can invoke the full arsenal with a single deterministic CLI call or direct Python import:

```bash
# Scan a single PMC JATS XML file
python3 tools/sleuth_arsenal/scan.py --input path/to/PMC1234567.xml

# Scan a CSV source-data deposit
python3 tools/sleuth_arsenal/scan.py --input path/to/source_data.csv

# Scan an entire paper bundle (XML + CSV + extracted figure PNGs)
python3 tools/sleuth_arsenal/scan.py --input path/to/paper_dir/ --output receipt.json
```

```python
from tools.sleuth_arsenal import scan_target

receipt = scan_target("path/to/paper_dir/")
print(receipt["severity_summary"])
```

Every finding follows the ERROR severity taxonomy (`Fatal`, `Major`, `Minor`, `Info`) and emits machine-readable evidence payloads for downstream dual-referee verification (`Opus 5.6` + `GPT-6.3 Astra`).
