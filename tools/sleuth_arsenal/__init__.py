"""52-Sleuth Open-Science Forensic Arsenal for rpinho/rstack.

Deterministic, zero-API-key forensic screening modules:
  - phacking: Caliper/bunching, p-curve evidential ratio, spin & subgroup/stopping flags
  - statcheck_grim: Pure-Python exact t/F/chi2/r/z -> p recomputation, GRIM, GRIMMER
  - carlisle_rng: Carlisle/Stouffer/Fisher baseline uniformity, PRNG seed-42, digits, duplicates
  - papermill_synthetic: Cabanac tortured phrases & undisclosed synthetic Kaggle datasets
  - image_dup: Fast local perceptual-hash + sliding-window NCC panel duplication screener
  - scan: Unified CLI orchestrator returning structured JSON receipts
"""

from .carlisle_rng import analyze_carlisle_rng
from .image_dup import scan_image_directory
from .papermill_synthetic import analyze_papermill_synthetic
from .phacking import analyze_phacking
from .scan import scan_target
from .statcheck_grim import analyze_statcheck_grim, grim_test, grimmer_test

__all__ = [
    "analyze_carlisle_rng",
    "analyze_papermill_synthetic",
    "analyze_phacking",
    "analyze_statcheck_grim",
    "grim_test",
    "grimmer_test",
    "scan_image_directory",
    "scan_target",
]
