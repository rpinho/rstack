#!/usr/bin/env python3
"""Rotate bounded public archive probes and send reviewed packets to the publish queue."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import hashlib
import io
import json
import math
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys

if __package__:
    from . import consensus_cell_gate, factory_seed_gate
else:
    import consensus_cell_gate, factory_seed_gate

HERE = Path(__file__).resolve()
ROOT = HERE.parents[1]
SEED = ROOT / "docs/COSMIC_WISHLIST_SEED.md"
STATE = "cosmic_wishlist_state.json"
LIMIT = 50
ALERCE = "https://tap.alerce.online/tap/sync"
ESA = "https://gea.esac.esa.int/tap-server/tap/sync"
MAST = "https://mast.stsci.edu/vo-tap/api/v0.1/caom/sync"
EUCLID = "https://eas.esac.esa.int/tap-server/tap/sync"
HEASARC = "https://heasarc.gsfc.nasa.gov/xamin/vo/tap/sync"
GAVO = "https://dc.zah.uni-heidelberg.de/tap/sync"


@dataclass(frozen=True)
class Probe:
    archive: str
    endpoint: str
    table: str
    columns: str
    condition: str
    epoch: str = ""
    kind: str = "source"

    def query(self, cursor):
        key = self.columns.split(",")[0]
        where = self.condition
        if cursor is not None:
            # Only a typed archive key can be interpolated into the next request.
            if key in {"oid_catalog", "detuid", "designation"}:
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", cursor):
                    raise ValueError("Invalid text cursor")
                literal = f"'{cursor}'"
            else:
                literal = str(int(cursor))
            where += f" AND {key} > {literal}"
        return (f"SELECT TOP {LIMIT} {self.columns} FROM {self.table} "
                f"WHERE {where} ORDER BY {key}")


def mast(collection, condition):
    return Probe(collection, MAST, "ivoa.obscore", "objid,obs_id,t_max,t_exptime",
                 f"obs_collection='{collection}' AND {condition}", "t_max", "observation")


def orbit(release):
    return Probe(f"Gaia {release} NSS", ESA, f"gaia{release.lower()}.nss_two_body_orbit",
                 "source_id,period,significance", "period > 100")


# Insertion order is the science priority from the seed. Rotate releases independently.
PROBES = {
    "mass-gap-bh": (
        Probe("Gaia DR3", ALERCE, "alerce_tap.gaiadr3_source",
              "oid_catalog,parallax,parallax_error,ruwe", "non_single_star > 0"),
        orbit("DR3"), orbit("DR4")),
    "d6-wd": (
        Probe("Gaia DR3", ALERCE, "alerce_tap.gaiadr3_source",
              "oid_catalog,pm,parallax,parallax_error,bp_rp", "pm > 100 AND parallax > 0"),
        Probe("Gaia DR4", ESA, "gaiadr4.gaia_source",
              "source_id,pm,parallax,parallax_error,bp_rp", "pm > 100 AND parallax > 0")),
    "dippers": (
        Probe("ZTF", ALERCE, "alerce_tap.ztf_object",
              "oid,reference_change,ndethist,mjdendhist", "stellar = 'true' AND diffpos = 'false'", "mjdendhist"),
        mast("TESS", "dataproduct_type='timeseries' AND t_exptime=120")),
    "exomoons": (mast("TESS", "dataproduct_type='timeseries' AND t_exptime=120"),),
    "etnos": (
        Probe("MPC", GAVO, "mpc.mpcorb", "designation,semimaj_ax,eccentricity,orb_epoch,n_obs",
              "semimaj_ax > 250 AND semimaj_ax*(1-eccentricity) > 50", "orb_epoch", "known_orbit"),),
    "rogue-planets": (
        Probe("Euclid Q1", EUCLID, "q1.mer_catalogue",
              "object_id,flux_j_2fwhm_aper,flux_h_2fwhm_aper,det_quality_flag",
              "flux_h_2fwhm_aper > flux_j_2fwhm_aper AND flux_j_2fwhm_aper > 0"),
        mast("JWST", "dataproduct_type='image' AND obs_id LIKE 'jw01256%'")),
    "lisa-dwd": (mast("TESS", "dataproduct_type='timeseries' AND t_exptime=20"),),
    "little-red-dots": (
        mast("JWST", "dataproduct_type='image' AND instrument_name LIKE 'NIRCAM%' "
             "AND (obs_id LIKE 'jw01180%' OR obs_id LIKE 'jw01210%')"),),
    "interstellar": (
        Probe("MPC", ALERCE, "alerce_tap.lsst_mpc_orbits",
              "ssobjectid,designation,e,e_unc,epoch_mjd,nobs_total", "e > 1", "epoch_mjd", "known_orbit"),),
    "fast-transients": (
        Probe("Rubin", ALERCE, "alerce_tap.lsst_dia_object",
              "oid,firstdiasourcemjdtai,lastdiasourcemjdtai,ndiasources",
              "ndiasources BETWEEN 2 AND 5", "lastdiasourcemjdtai"),
        Probe("eROSITA DR1", HEASARC, "erass1main", "detuid,end_time,source_extent",
              "end_time > 0", "end_time", "counterpart")),
}


def parse_seed(path=None):
    path = SEED if path is None else path
    targets = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not re.match(r"^\|\s*\d+\s*\|", line):
            continue
        rank, key, title, question, archives = (s.strip() for s in line.strip("|").split("|"))
        if key in targets or int(rank) != len(targets) + 1 or not all((title, question, archives)):
            raise ValueError("Duplicate, out-of-order or incomplete cosmic target")
        targets[key] = dict(target_id=key, rank=int(rank), title=title,
                            question=question, archives=archives)
    if targets.keys() != PROBES.keys():
        raise ValueError("Seed must contain the ten supported target IDs")
    return targets


def fetch(probe, query):
    fmt = "text" if probe.endpoint == HEASARC else "csv"
    cmd = ["curl", "-q", "--fail", "--silent", "--show-error", "--max-time", "30",
           "--max-filesize", "262144", "--get", probe.endpoint]
    for part in ("REQUEST=doQuery", "LANG=ADQL", f"FORMAT={fmt}", f"MAXREC={LIMIT}", f"QUERY={query}"):
        cmd.extend(["--data-urlencode", part])
    return subprocess.run(cmd, capture_output=True, timeout=30, check=True).stdout


def parse_page(probe, raw):
    text = raw.decode("utf-8-sig").replace("\r\n", "\n")
    delimiter = ","
    if probe.endpoint == HEASARC:
        text, _, footer = text.partition("\n\n")
        delimiter = "|"
        count = re.search(r"Number of rows:\s*(\d+)", footer)
        if not count:
            raise ValueError("Missing HEASARC footer")
    reader = csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
    fields = probe.columns.split(",")
    if [s.strip().lower() for s in next(reader, [])] != fields:
        raise ValueError("Unexpected TAP schema or error response")
    rows = []
    for values in reader:
        if len(values) != len(fields) or len(rows) >= LIMIT or not values[0].strip():
            raise ValueError("Malformed or oversized TAP page")
        rows.append(dict(zip(fields, (v.strip() for v in values))))
    if probe.endpoint == HEASARC and len(rows) != int(count[1]):
        raise ValueError("Truncated HEASARC page")
    if len(rows) == LIMIT:
        probe.query(rows[-1][fields[0]])  # Validate before persisting the cursor.
    return rows


def number(row, field):
    value = float(row[field])
    if not math.isfinite(value):
        raise ValueError("Nonfinite measurement")
    return value


def veto(target, probe, row):
    """First failed follow-up cut. These are coarse filters, never confirmation."""
    if probe.endpoint == MAST:
        if not row["obs_id"] or number(row, "t_exptime") <= 0:
            return "missing_exposure"
    elif probe.endpoint == HEASARC:
        if number(row, "source_extent") != 0:
            return "extended_xray_source"
    elif probe.table.endswith("nss_two_body_orbit"):
        if number(row, "significance") < 10:
            return "weak_orbit"
    elif target in ("mass-gap-bh", "d6-wd"):
        parallax, error = number(row, "parallax"), number(row, "parallax_error")
        if error <= 0 or parallax < 5 * error:
            return "weak_parallax"
        if target == "d6-wd":
            if number(row, "bp_rp") > 1:
                return "red_source"
            if 4.74047 * number(row, "pm") / parallax <= 1000:
                return "low_tangential_speed"
        elif number(row, "ruwe") < 1.4:
            return "low_astrometric_residual"
    elif target == "dippers":
        if row["reference_change"].lower() not in {"false", "0", "f"}:
            return "unstable_reference"
        if number(row, "ndethist") < 2:
            return "single_detection"
    elif probe.archive == "MPC":
        if number(row, "n_obs" if target == "etnos" else "nobs_total") < 10:
            return "sparse_orbit"
        if target == "interstellar" and number(row, "e") - 3 * number(row, "e_unc") <= 1:
            return "uncertain_eccentricity"
    elif target == "rogue-planets":
        if number(row, "det_quality_flag") != 0:
            return "flagged_photometry"
    elif target == "fast-transients":
        duration = number(row, probe.epoch) - number(row, "firstdiasourcemjdtai")
        if not 0 < duration <= 1:
            return "outside_one_day"
    return None


def screen(target, probe, rows):
    counts = Counter()
    survivors = []
    epochs = []
    seen = set()
    for row in rows:
        key = next(iter(row.values()))
        if key in seen:
            counts["duplicate"] += 1
            continue
        seen.add(key)
        try:
            if probe.epoch:
                epochs.append(number(row, probe.epoch))
            reason = veto(target, probe, row)
        except ValueError:
            reason = "missing_measurement"
        if reason:
            counts[reason] += 1
        else:
            survivors.append(row)
    epoch = {"archive": probe.archive}
    if probe.epoch:
        unit = "max_julian_year" if probe.epoch == "orb_epoch" else "max_mjd"
        epoch[unit] = max(epochs, default=None)
    return dict(kind=probe.kind, rows=len(rows), survival_count=len(survivors),
                false_positive_vetoes=dict(counts), survivors=survivors,
                last_archive_epoch=epoch)


def prescreen(target, result, enabled=False):
    baseline = {"tier": 0, "follow_up": result["survival_count"] > 0}
    if not enabled or not baseline["follow_up"]:
        return baseline
    if __package__:
        from .factory_decision_prescreen import prescreen_candidate
    else:
        from factory_decision_prescreen import prescreen_candidate
    summary = {key: result[key] for key in ("kind", "rows", "survival_count", "false_positive_vetoes")}
    advice = prescreen_candidate(target, json.dumps(summary, sort_keys=True))
    return {"tier": 1, **advice} if advice["available"] else baseline


def load_state(directory):
    path = directory / STATE
    if not path.exists():
        return {"version": 1, "sequence": 0, "targets": {
            key: {"attempts": 0, "last_turn": 0, "status": "pending",
                  "archives": {p.archive: {} for p in plans}}
            for key, plans in PROBES.items()}}
    state = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(state, dict) or state.get("version") != 1
            or set(state.get("targets", {})) != set(PROBES)):
        raise ValueError("Incompatible cosmic state, refusing to overwrite it")
    return state


def next_target(state):
    # Least recently attempted. A manual scan also counts as a turn.
    return min(PROBES, key=lambda key: state["targets"][key]["last_turn"])


def run_probe(directory, target=None, use_decision_api=False):
    review = factory_seed_gate.check_factory_seed(SEED)
    if not review["ok"]:
        raise ValueError(" ".join(review["errors"]))
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / (STATE + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = load_state(directory)
        key = target or next_target(state)
        entry = state["targets"][key]
        plans = PROBES[key]
        probe = plans[entry["attempts"] % len(plans)]
        archive = entry["archives"][probe.archive]
        query = probe.query(archive.get("cursor"))
        state["sequence"] += 1
        entry.update(attempts=entry["attempts"] + 1, last_turn=state["sequence"],
                     last_archive=probe.archive)
        try:
            raw = fetch(probe, query)
            rows = parse_page(probe, raw)
            page = screen(key, probe, rows)
        except (subprocess.SubprocessError, OSError, ValueError, csv.Error) as exc:
            if isinstance(exc, subprocess.CalledProcessError):
                error = f"curl exit {exc.returncode}: {exc.stderr.decode(errors='replace')[:200]}"
            else:
                error = f"{type(exc).__name__}: {exc}"
            attempt = dict(status="error", error=error)
        else:
            digest = hashlib.sha256(raw).hexdigest()
            sources = directory / "raw_sources" / "cosmic_wishlist"
            sources.mkdir(parents=True, exist_ok=True)
            source = sources / digest
            if not source.exists():
                source.write_bytes(raw)
            cursor = next(iter(rows[-1].values())) if len(rows) == LIMIT else None
            page.update(query=query, sha256=digest, checked_at=now(),
                        prescreen=prescreen(key, page, use_decision_api))
            archive.update(last_success=page, cursor=cursor)
            attempt = dict(status="ok", survival_count=page["survival_count"],
                           false_positive_vetoes=page["false_positive_vetoes"])
        entry.update(status=attempt["status"], attempted_at=now())
        archive["last_attempt"] = dict(attempt, at=entry["attempted_at"])
        temp = directory / (STATE + ".tmp")
        temp.write_text(json.dumps(state, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        temp.replace(directory / STATE)
        return dict(attempt, target_id=key, archive=probe.archive, next_target=next_target(state))


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def required_text(data, key):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {key}")
    return value


def verify_packet(packet):
    if not isinstance(packet, dict) or required_text(packet, "target_id") not in PROBES:
        raise ValueError("Expected a launch packet with a cosmic target_id")
    if any(packet.get(flag) for flag in ("owner_override", "no_github", "no_zenodo")):
        raise ValueError("Queue gate overrides are unavailable")
    doc = required_text(packet, "id")
    claim = required_text(packet, "claim_id")
    anchor = required_text(packet, "cell_anchor")
    checks = packet.get("verification")
    if (packet.get("verified") is not True or not isinstance(checks, dict)
            or not all(checks.get(k) is True for k in (
                "novelty", "pixel_vetting", "independent_observations",
                "injection_recovery", "poisson_bounds"))
            or type(checks.get("null_trials")) is not int or checks["null_trials"] < 100_000):
        raise ValueError("Verified evidence and 100000 null trials required")
    votes = packet.get("referees")
    if not isinstance(votes, list) or len(votes) < 2:
        raise ValueError("Two blind cross-lab reviews required")
    labs, sources = set(), []
    for vote in votes:
        if (not isinstance(vote, dict) or vote.get("blind") is not True
                or vote.get("verdict") != "ACCEPT" or vote.get("doc_id") != doc
                or vote.get("claim_id") != claim or vote.get("cell_anchor") != anchor
                or vote.get("verbatim_proof") != anchor):
            raise ValueError("Every blind referee must accept the same frozen candidate")
        labs.add(required_text(vote, "lab").strip().casefold())
        # check_4 compares exact textual evidence. Adapt the factory verdict only
        # after checking the original ACCEPT, preserving proof and rationale.
        sources.append([dict(vote, check="check_4", verdict="CONFIRMED")])
    if len(labs) < 2 or consensus_cell_gate.verify(*sources)["verified_count"] != 1:
        raise ValueError("Missing cross-lab consensus on the evidence cell")


def enqueue_verified(packet, directory):
    verify_packet(packet)
    payload = json.dumps(dict(packet, source_factory="cosmic_wishlist"), allow_nan=False)
    subprocess.run([sys.executable, str(ROOT / "rstack/tools/egress-gate"), "check-text"],
                   input=payload, text=True, check=True, timeout=30, stdout=subprocess.DEVNULL)
    cmd = [sys.executable, str(HERE.with_name("publish_queue.py")), "--state-dir", str(directory),
           "enqueue", "--packet", "-", "--json"]
    proc = subprocess.run(cmd, input=payload, text=True, capture_output=True, timeout=120,
                          env={**os.environ, "RSTACK_USE_DECISION_API": "0"})
    if proc.returncode:
        raise ValueError("Queue rejected packet: " + (proc.stdout or proc.stderr).strip())
    result = json.loads(proc.stdout)
    if result.get("ok") is not True or result.get("id") != packet["id"] or result.get("status") != "READY":
        raise ValueError("Missing READY acknowledgment from publish_queue")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    for flag in ("status", "list-targets", "next-target", "tick", "launchd-plist"):
        action.add_argument("--" + flag, action="store_true")
    action.add_argument("--run-probe", metavar="TARGET_ID")
    action.add_argument("--enqueue-verified", type=Path, metavar="PACKET_JSON")
    parser.add_argument("--state-dir", type=Path, default=os.environ.get(
        "RSTACK_STATE_DIR", Path.home() / ".local/state/rstack"))
    parser.add_argument("--use-decision-api", action="store_true", help="Optional Tier 1 probe advice")
    args = parser.parse_args(argv)
    try:
        targets = parse_seed()
        if args.list_targets:
            output = list(targets.values())
        elif args.launchd_plist:
            job = {"Label": "org.rstack.cosmic-wishlist", "RunAtLoad": True, "StartInterval": 900,
                   "ProgramArguments": [sys.executable, str(HERE), "--tick", "--state-dir",
                                        str(args.state_dir.resolve())]}
            print(plistlib.dumps(job).decode(), end="")
            return 0
        elif args.enqueue_verified:
            packet = json.loads(args.enqueue_verified.read_text(encoding="utf-8"))
            output = enqueue_verified(packet, args.state_dir)
        elif args.status or args.next_target:
            state = load_state(args.state_dir)
            key = next_target(state)
            if args.next_target:
                print(key)
                return 0
            output = dict(state, next_target=key)
        else:
            target = args.run_probe
            if target is not None and target not in targets:
                target = next((k for k, v in targets.items() if str(v["rank"]) == target), None)
                if target is None:
                    parser.error("Unknown target ID. See --list-targets")
            output = run_probe(args.state_dir, target, args.use_decision_api)
        print(json.dumps(output, indent=2, allow_nan=False))
        return int(isinstance(output, dict) and output.get("status") == "error")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"cosmic wishlist: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
