#!/usr/bin/env python3
"""Ground-truth Precision/Recall evaluator for `astronomy-earth-factory`.

Computes actual SHA-256 hex provenance validity, synthetic injection-recovery
rate, empirical Monte Carlo p-value, negative-control false-alarm rate,
canonical deduplicated independent sensor count, surviving-candidate count,
and >=2 distinct independent lab blind referee consensus.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import factory_core as fc  # noqa: E402

FACTORY_ID = "astronomy-earth-factory"
GOLD_SET_PATH = Path(__file__).resolve().parents[1] / "gold_set.json"

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
AGENCY_PREFIX_RE = re.compile(r"^(?:esa|nasa|noaa|usgs|ingv|jaxa|eso|csa|cnes|isro)\s+", re.I)
DENIAL_SUMMARY_RE = re.compile(
    r"\b(not\s+inspected|no\s+pixels|never\s+inspected|uninspected|skipped|none|n/a|todo)\b",
    re.I,
)
MIN_INJECTION_TOTAL = 20
MIN_INJECTION_RECOVERY = 0.80
MIN_MC_TRIALS = 1000
MAX_EMPIRICAL_P = 0.001
MIN_NEG_CONTROL_TRIALS = 20
MAX_NEG_CONTROL_FPR = 0.05


def _canonical_sensor(raw: str) -> str:
    s = re.sub(r"[^a-z0-9]+", " ", raw.strip().lower()).strip()
    s = AGENCY_PREFIX_RE.sub("", s).strip()
    return s


def _is_placeholder_sha256(h: str) -> bool:
    if len(set(h)) <= 2:
        return True
    if h[:32] == h[32:]:
        return True
    return False


def verify_discovery_candidate(item: Dict) -> Tuple[bool, List[str]]:
    """Deterministic Space/Earth raised-bar quantitative verification gate."""
    if not isinstance(item, dict):
        return False, ["invalid_item_object"]
    failures: List[str] = []

    hashes = item.get("raw_sha256_entries")
    if not isinstance(hashes, list) or not hashes:
        failures.append("missing_or_invalid_sha256_manifest")
    else:
        for h in hashes:
            if not isinstance(h, str):
                failures.append("non_string_sha256_entry")
                break
            hc = h.strip().lower()
            if not SHA256_RE.match(hc) or _is_placeholder_sha256(hc):
                failures.append("invalid_or_placeholder_sha256_entry")
                break

    raw_summary = item.get("pixel_or_waveform_summary")
    summary = raw_summary.strip() if isinstance(raw_summary, str) else ""
    if len(summary) < 15 or DENIAL_SUMMARY_RE.search(summary):
        failures.append("missing_or_denied_pixel_or_waveform_inspection")

    surv = fc.parse_strict_int(item.get("surviving_candidates"))
    if surv is None or surv < 1:
        failures.append("zero_or_invalid_surviving_candidates")

    inj_tot = fc.parse_strict_int(item.get("injection_total"))
    inj_rec = fc.parse_strict_int(item.get("injection_recovered"))
    if inj_tot is None or inj_rec is None or inj_tot < MIN_INJECTION_TOTAL:
        failures.append(f"insufficient_or_invalid_injection_trials:{inj_tot}")
    elif inj_rec < 0 or inj_rec > inj_tot:
        failures.append(f"impossible_injection_counts:{inj_rec}/{inj_tot}")
    else:
        rec_rate = inj_rec / inj_tot
        if rec_rate < MIN_INJECTION_RECOVERY:
            failures.append(f"low_injection_recovery:{rec_rate:.2f}<{MIN_INJECTION_RECOVERY:.2f}")

    mc_trials = fc.parse_strict_int(item.get("mc_trials"))
    mc_exc = fc.parse_strict_int(item.get("mc_exceedances"))
    if mc_trials is None or mc_exc is None or mc_trials < MIN_MC_TRIALS:
        failures.append(f"insufficient_or_invalid_mc_trials:{mc_trials}")
    elif mc_exc < 0 or mc_exc > mc_trials:
        failures.append(f"impossible_mc_exceedances:{mc_exc}/{mc_trials}")
    else:
        emp_p = (mc_exc + 1) / (mc_trials + 1)
        if emp_p > MAX_EMPIRICAL_P:
            failures.append(f"mc_null_not_rejected:p={emp_p:.5f}>{MAX_EMPIRICAL_P}")

    nc_trials = fc.parse_strict_int(item.get("neg_control_trials"))
    nc_fa = fc.parse_strict_int(item.get("neg_control_false_alarms"))
    if nc_trials is None or nc_fa is None or nc_trials < MIN_NEG_CONTROL_TRIALS:
        failures.append(f"insufficient_or_invalid_neg_control_trials:{nc_trials}")
    elif nc_fa < 0 or nc_fa > nc_trials:
        failures.append(f"impossible_neg_control_counts:{nc_fa}/{nc_trials}")
    else:
        fpr = nc_fa / nc_trials
        if fpr > MAX_NEG_CONTROL_FPR:
            failures.append(f"high_neg_control_fpr:{fpr:.3f}>{MAX_NEG_CONTROL_FPR:.2f}")

    raw_sensors = item.get("independent_sensors")
    if not isinstance(raw_sensors, list):
        failures.append("independent_sensors_must_be_list")
    else:
        sensors = set()
        bad_sensor = False
        for s in raw_sensors:
            if not isinstance(s, str) or not s.strip():
                bad_sensor = True
                break
            cs = _canonical_sensor(s)
            if cs:
                sensors.add(cs)
        if bad_sensor:
            failures.append("invalid_sensor_entry_in_list")
        elif len(sensors) < 2:
            failures.append(f"insufficient_independent_sensors:{len(sensors)}<2")

    ref_ok, ref_detail, _labs = fc.check_referee_consensus(item.get("referee_verdicts"))
    if not ref_ok:
        failures.append(ref_detail)

    if not failures:
        return True, ["pass:all_raised_bar_quantitative_gates"]
    return False, failures


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Evaluate {FACTORY_ID} against gold_set.json or a single --item")
    parser.add_argument("--item", type=Path, help="Evaluate a single candidate JSON file (exit 0=accept, 1=reject)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    if args.item is not None:
        item = json.loads(args.item.read_text(encoding="utf-8"))
        flag, reasons = verify_discovery_candidate(item)
        out = {"factory_id": FACTORY_ID, "accepted": flag, "reasons": reasons}
        print(json.dumps(out, indent=2) if args.json else f"[{FACTORY_ID}] {'ACCEPT' if flag else 'REJECT'}: {reasons}")
        return 0 if flag else 1

    gold = fc.load_gold_set(GOLD_SET_PATH, expected_factory_id=FACTORY_ID)
    pos_items = gold["positives"]
    neg_items = gold["negatives"]

    predicted: List[str] = []
    diagnostics: Dict[str, List[str]] = {}
    for item in pos_items + neg_items:
        flag, reasons = verify_discovery_candidate(item)
        diagnostics[item["id"]] = reasons
        if flag:
            predicted.append(item["id"])

    res = fc.eval_precision_recall(
        [x["id"] for x in pos_items],
        [x["id"] for x in neg_items],
        predicted,
        target_precision=gold.get("target_precision", 0.90),
        target_recall=gold.get("target_recall", 0.85),
    )

    payload = {
        "factory_id": FACTORY_ID,
        "status": "PASS" if res.meets_targets else "NEEDS_HILL_CLIMB",
        "calibration": res.to_dict(),
        "diagnostics": diagnostics,
    }

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(fc.format_pr_summary(FACTORY_ID, res))
    return 0 if res.meets_targets else 1


if __name__ == "__main__":
    raise SystemExit(main())
