---
name: astronomy-earth-factory
description: Modular Space & Earth primary-archive discovery factory on the Universal Factory Chassis (`tools/factory_core.py`). Make sure to use this skill whenever the user wants to sweep NASA Roman, Gaia DR4, AllWISE, TESS, CALIPSO, EMIT, GOES, USGS, or NOAA archives, verify a physical discovery candidate or null result with synthetic injection-recovery and Monte Carlo/Poisson missing-data bounds, or prepare a Skydex/Earthdex PR and Zenodo DOI. Don't use for biomedical papers (`literature-audit-factory`), AI model leaderboards (`benchmark-factory`), or pure math proofs (`math-proof-factory`).
---

# `astronomy-earth-factory`: Space & Earth Primary-Archive Discovery Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`). Runs multi-sensor cross-verification and astronomical catalog sweeps on raw public archives with strict false-positive stress testing.

---

## 1. Intake
- **Space archives:** NASA Roman Space Telescope (Program 1083 / 1400 S3 FITS/ASDF), ESA Gaia DR4 TAP, AllWISE/CatWISE, TESS/Kepler, ZTF/ANTARES, GOES X-ray.
- **Earth archives:** NASA CALIPSO space LiDAR, NASA EMIT methane plumes, USGS seismic/tilt/GPS, NOAA BlueTopo/BAG bathymetry, CDIP 1.28 Hz raw ocean buoys, EPA GHGRP.
- **Provenance lock:** Download every raw file into `raw_sources/` with a 64-hex SHA-256 manifest. Working from raw primary files rather than web-search summaries ensures every downstream plot and statistic is independently reproducible.

## 2. Domain Line (Raised Scientific Bar)
Catalog anomalies frequently turn out to be diffraction spikes, blending, telemetry dropouts, or look-elsewhere noise. Every candidate discovery passes four empirical stress tests before promotion:
1. **Primary-Archive & Pixel/Waveform Verification:** Inspect raw FITS/HDF5/time-series data directly (not derived catalog rows alone) to reject instrument artifacts and blending.
2. **Synthetic Injection-Recovery & Blending Stress Test:** Inject synthetic signals into real archive noise (`>= 20` injections) and confirm recovery efficiency (`>= 80%`) alongside false-alarm rate.
3. **Statistical Null & Missing-Data Bounds:** Run `>= 1,000` shifted-sky/spatial-permutation trials (target `50,000–100,000` Monte Carlo trials for flagship claims) with exact Garwood Poisson bounds for missing epochs/coverage, verifying empirical `p <= 0.001`.
4. **Multi-Sensor / Multi-Catalog Cross-Check & Negative Controls:** Confirm across `>= 2` independent sensors or catalogs (e.g., 5 bathymetry catalogs for seamounts; seismic + tilt + orbital thermal for eruptions) and verify a low negative-control false-alarm rate (`<= 5%`).

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
Calibrated against real verified discoveries (Skydex TNOs `4/4`, Kilauea `20/20` eruptions, Gaia DR4 `K2A0` / `WDS 21179+2630` sextuple & runaway stars, Roman Program 1400 5 lens candidates, Ocean Station Papa `24.13 m` rogue wave, Antarctic uncataloged seamount, NASA EMIT vs EPA GHGRP plumes) versus real verified nulls and held-back controls (L'Aquila 2009 radon precursor claim, Earthdex 1699 CE orphan shock `REVISE`, Sentinel-1 dark ships conditional-major unfinalized, Gaia DR4 Dyson 150-pc null, Borra-Trottier spectral modulation null, uncalibrated single-sensor spike). `eval_factory.py` computes actual SHA-256 format validity, injection recovery rate, empirical MC p-values, negative-control false-alarm rates, sensor deduplication, and multi-lab referee consensus.

```bash
python3 skills/astronomy-earth-factory/scripts/eval_factory.py
```

## 4. Universal QA Gate
- **Cross-lab blind referee:** Require `>= 2` independent labs returning `ACCEPT`; any `REVISE` or `CONDITIONAL` verdict holds the study until fixed and re-refereed.
- **`egress-gate scan <study_dir>`:** Confirm exit `0` (`PASS`) with zero hardcoded local paths.
- **Neutral scientific naming:** Route into `rpinho/space` or `rpinho/earth` with descriptive, neutral folder names.

## 5. Compliance & Right-of-Reply
- Redact exact wreck coordinates when required by maritime heritage or safety norms (e.g., NOAA seabed wreck audits).
- Respect any active social embargo (e.g., `rpinho/mh370`).

## 6. Shipping Dock / Release Queue
- Push the clean subfolder to `rpinho/space` or `rpinho/earth`, mint a Zenodo DOI (`CC-BY-4.0`, HTTP 200), open a validated PR to `WoshuaJolk/skydex` or `WoshuaJolk/earthdex` (both positive discoveries and verified nulls are valuable contributions), and register via `python3 tools/backlog_ranker.py --register <study.json> --check-preempt`.
