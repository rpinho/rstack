---
name: astronomy-earth-factory
description: Modular Space & Earth primary-archive discovery factory on the Universal Factory Chassis (tools/factory_core.py). Sweeps NASA Roman, Gaia DR4, CALIPSO, GOES, USGS, and NOAA archives with synthetic injection-recovery, Monte Carlo/Poisson missing-data bounds, and negative controls before routing to Skydex/Earthdex PRs and Zenodo DOIs.
---

# `astronomy-earth-factory`: Space & Earth Primary-Archive Discovery Factory

Built on the 6-stage Universal Factory Chassis (`tools/factory_core.py`). Runs MH370-style multi-sensor cross-verification and astronomical catalog sweeps on raw public archives with strict false-positive stress testing.

---

## 1. Intake
- **Space archives:** NASA Roman Space Telescope (Program 1083 / 1400 S3 FITS/ASDF), ESA Gaia DR4 TAP, AllWISE/CatWISE, TESS/Kepler, ZTF/ANTARES, GOES X-ray.
- **Earth archives:** NASA CALIPSO space LiDAR, NASA EMIT methane plumes, USGS seismic/tilt/GPS, NOAA BlueTopo/BAG bathymetry, CDIP 1.28 Hz raw ocean buoys, EPA GHGRP.
- **Provenance lock:** Every raw file is downloaded into `raw_sources/` with a SHA-256 manifest. Never substitute web-search summaries for primary archive files.

## 2. Domain Line (Raised Scientific Bar)
Before promoting any candidate discovery (or verified null):
1. **Primary-Archive & Pixel/Waveform Verification:** Inspect raw FITS/HDF5/time-series data directly (not derived catalog rows alone) to reject diffraction spikes, blending, cosmic rays, or telemetry dropouts.
2. **Synthetic Injection-Recovery & Blending Stress Test:** Inject synthetic signals into real archive noise and measure exact recovery efficiency and false-alarm rate.
3. **Statistical Null & Missing-Data Bounds:** Run `>= 50,000–100,000` Monte Carlo trials (or `>= 1,000`-trial shifted-sky / spatial-permutation nulls) with exact Garwood Poisson bounds for missing epochs/coverage.
4. **Multi-Sensor / Multi-Catalog Cross-Check & Negative Controls:** Require independent sensor or catalog confirmation (e.g., 5 bathymetry catalogs for seamounts; seismic + tilt + orbital thermal for eruptions) AND verify clean separation against matched negative-control windows.

## 3. Ground-Truth Calibration (`gold_set.json` + `scripts/eval_factory.py`)
Calibrated against our real verified discoveries (Skydex TNOs `4/4`, Kilauea `20/20` eruptions, Gaia DR4 `K2A0` / `WDS 21179+2630` sextuple & runaway stars, Roman Program 1400 5 lens candidates, Ocean Station Papa `24.13 m` rogue wave, Antarctic uncataloged seamount, NASA EMIT vs EPA GHGRP plumes) versus real verified nulls and held-back/failed controls (L'Aquila 2009 radon precursor claim, Earthdex 1699 CE orphan shock `VERDICT: REVISE`, Sentinel-1 dark ships conditional-major unfinalized, Gaia DR4 Dyson 150-pc null, Borra-Trottier spectral modulation null, uncalibrated single-sensor spike).

```bash
python3 skills/astronomy-earth-factory/scripts/eval_factory.py
```

## 4. Universal QA Gate
- **Cross-lab blind referee:** 2+ independent labs (`ACCEPT`). Any `REVISE` (such as `earthdex_orphan_shocks_2026`) blocks shipping until resolved.
- **`egress-gate scan <study_dir>`:** must exit `0` (`PASS`), zero hardcoded local paths.
- **Neutral scientific naming:** route strictly into `rpinho/space` or `rpinho/earth` (never sensationalist folder names).

## 5. Compliance & Right-of-Reply
- Redact exact wreck coordinates when required by maritime heritage/safety norms (e.g., NOAA seabed wreck audit).
- Respect any active social embargo (e.g., `rpinho/mh370`).

## 6. Shipping Dock / Release Queue
- Push clean subfolder to `rpinho/space` or `rpinho/earth`, mint Zenodo DOI (`CC-BY-4.0`, HTTP 200), open validated PR to `WoshuaJolk/skydex` or `WoshuaJolk/earthdex` (both positive discoveries and verified nulls accepted), and register via `python3 tools/backlog_ranker.py --register <study.json> --check-preempt`.
