#!/usr/bin/env python3
"""Verify exact-cell consensus. Accept a list or a mapping of check names to lists.

Freeze claim_id and cell_anchor before review. Referees must copy them, adjudicate
only that target and put unrelated discoveries in incidental_findings. For old
single-candidate dossiers only, infer a common anchor from the original quotes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

MISMATCH = "CELL_MISMATCH_OR_PIVOT"
CONFIRM = {"CONFIRMED", "CONFIRMED_DISCREPANCY"}
REJECT = {"REJECTED", "REJECTED_BENIGN_OR_NUANCE", "REJECT"}
PIVOT = re.compile(
    r"\b(?:would (?:be )?reject(?:ed)?|(?:separate|different|another|unrelated) "
    r"(?:discrepancy|error|finding|issue)|(?:reject(?:ed)?|dismiss(?:ed)?) "
    r"(?:the )?(?:flagged|original)|(?:flagged|original) (?:cell|claim|finding) "
    r"(?:is |was )?(?:benign|rejected|correct)|pivot(?:ed|ing)? to)\b", re.I
)
NUMBER = r"(?:\d+(?:\.\d+)?|\.\d+)"
CELL = re.compile(
    rf"(?<![\w.])(\d+)(?:\s*(?:/|of)\s*(\d+)(?:\s+[a-z-]+)?)?"
    rf"\s*\(\s*({NUMBER})\s*%?\s*\)"
)


def digest(value):
    data = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def clean(proof):
    text = unicodedata.normalize("NFKC", proof).casefold()
    text = re.sub(r"</?[a-z][^>]*>", " ", text)
    text = re.sub(r"(?<=\d)[–-](?=\d)", " to ", text)
    return " ".join(text.replace("−", "-").replace("–", "-").split())


def numbers(text):
    text = re.sub(r"\b(?:table|appendix|week|row|column)\s*\d+|95\s*%", "", text)
    return tuple(re.findall(rf"(?<!\w)[+-]?{NUMBER}", text))


def contains(seq, part):
    return any(seq[i:i + len(part)] == part for i in range(len(seq) - len(part) + 1))


def column_anchor(rows, proofs):
    """Legacy population discrepancy: same quoted table statement, arm and both Ns.

    A prose-only quote cannot validate a percentage. It can identify a column
    header if the narrower proof quotes the full population statement and both
    rationales independently identify the same stated and implied sizes.
    """
    quote = min(proofs, key=len)
    if not (re.match(r"table \d+\b", quote) and len(quote.split()) >= 10
            and all(quote in p for p in proofs) and not numbers(quote)):
        return None
    rationales = [clean(r.get("rationale", "")) for r in rows]
    shared = set.intersection(*(set(numbers(r)) for r in rationales))
    for proof in proofs:
        for arm, n in re.findall(r"\b([a-z]{2,})\s*\(n\s*=\s*(\d+)\)", proof):
            implied = shared - {n}
            if (n in shared and len(implied) == 1
                    and all(re.search(rf"\b{arm}\b", p + " " + r)
                            for p, r in zip(proofs, rationales))):
                return ("column", quote, arm, n, *implied)
    return None


def endpoint_anchor(proofs):
    # Compare the registry primary and the publication independently, even
    # when the two referees quote them in opposite order.
    sections = []
    for proof in proofs:
        registry = re.search(r"(?:clinicaltrials\.gov|ct\.gov)(?: nct\d+)?"
                             r'(?: primary(?:outcomes)?)?:\s*"([^"]+)"', proof)
        article = re.search(r'(?:article|publication|xml):\s*"([^"]+)"', proof)
        if not registry or not article:
            return None
        sections.append((registry[1].split(". ")[0], article[1].split(". ")[0]))
    registered, published = zip(*sections)
    short = min(registered, key=len)
    if not all(short in text for text in registered):
        return None
    words = set.intersection(*(set(re.findall(r"[\w-]{4,}", s)) for s in published))
    words -= set("primary outcome outcomes endpoint study trial this that with were from group groups".split())
    if len(words) >= 2:
        return ("endpoint", short, sorted(words))
    return None


def common_anchor(check, rows):
    proofs = [clean(r.get("verbatim_proof", "")) for r in rows]
    if not all(proofs):
        return None
    target = clean(rows[0].get("cell_anchor", ""))
    for label in ("table", "appendix", "row", "column", "cell"):
        locations = [set(re.findall(rf"\b{label}\s*[:#]?\s*([a-z]?\d+[a-z]?|[a-z])\b", p))
                     for p in [*proofs, target]]
        stated = [s for s in locations if s]
        if stated and not set.intersection(*stated):
            return None

    # Reject explicitly contradictory row labels even when the numbers repeat.
    labels = set()
    for proof in [*proofs, target]:
        row = re.search(r"\brow\s*[:=]\s*['\"]?([a-z][a-z -]*?)(?=['\"|:,;]|\s+\d)", proof)
        if row:
            labels.add(row[1].strip())
        elif check == "check_2" and len(CELL.findall(proof)) == 1:
            named = re.fullmatch(r"([a-z][a-z -]*?)\s*[:|]?\s*" + CELL.pattern, proof)
            if named:
                labels.add(named[1].strip())
    if len(labels) > 1:
        return None

    if check == "check_4":
        if len(set(proofs)) == 1:
            return ("endpoint", proofs[0])
        return endpoint_anchor(proofs)

    if check == "check_2":
        # A percentage and its count form a unit. A shared sample size,
        # comparator or table number alone cannot establish a match.
        cells = [set(CELL.findall(p)) for p in proofs]
        if any(cells):
            if not all(cells):
                if not any("claim_id" in r or "cell_anchor" in r for r in rows):
                    return column_anchor(rows, proofs)
                return None
            sizes = [set(re.findall(r"\bn\s*=\s*(\d+)", p)) for p in proofs]
            stated = [s for s in sizes if s]
            if stated and not set.intersection(*stated):
                return None
            shared = set.intersection(*cells)
            target_cells = CELL.findall(target)
            if target_cells:
                shared &= set(target_cells)
            if not shared:
                return None
            # Both may quote extra cells (e.g. one quotes the whole row,
            # another the whole column). Require corroborating rationales
            # when neither quote is a subset of the other.
            if not target_cells and not any(s == shared for s in cells):
                cited = [set(numbers(clean(r.get("rationale", "")))) for r in rows]
                shared = {cell for cell in shared if all(set(cell) & nums for nums in cited)}
                if not shared:
                    return None
            return ("count_percentage", sorted(shared))

    # Preserve signs, order, repeated values and the reported p-value.
    # One quote can contain additional context around the complete shorter one.
    sequences = [numbers(p) for p in proofs]
    short = min(sequences, key=len)
    if check == "check_2" and CELL.search(target):
        return None
    if check == "check_1" and len(numbers(target)) >= 3:
        if not all(contains(seq, numbers(target)) for seq in sequences):
            return None
    if check == "check_3":
        reported = [set(re.findall(rf"\bp\s*([<=>≤≥]+)\s*({NUMBER})", p)) for p in proofs]
        stated = [s for s in reported if s]
        if stated and not set.intersection(*stated):
            return None
        if re.fullmatch(rf"(?:p\s*)?[<=>≤≥]*\s*{NUMBER}", target):
            if not all(contains(seq, numbers(target)) for seq in sequences):
                return None
        normalized = [re.sub(r"\s*([<=>≤≥]+)\s*", r"\1", p) for p in proofs]
        if len(set(normalized)) == 1 and short and stated:
            return ("reported_p", normalized[0])
    minimum = 3 if check in ("check_1", "check_3") else 2
    if len(short) >= minimum and all(contains(s, short) for s in sequences):
        return ("numeric", short)
    return None


def records(source):
    if isinstance(source, list):
        source = {None: source}
    if not isinstance(source, dict):
        raise ValueError("expected a list or check groups")
    for group, rows in source.items():
        if not isinstance(rows, list):
            raise ValueError("expected a list of adjudications")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("expected an adjudication object")
            doc = row.get("doc_id", row.get("pmcid"))
            check = row.get("check", group)
            verdict = row.get("verdict")
            if not all(isinstance(s, str) and s.strip() for s in (doc, check, verdict)):
                raise ValueError("missing document, check or verdict")
            check = check.lower()
            if row.get("pmcid", doc) != doc or (group and group.lower() != check):
                raise ValueError("conflicting document or check")
            if not re.fullmatch(r"check_[1-4]", check):
                raise ValueError("unknown check")
            if verdict not in CONFIRM | REJECT:
                raise ValueError("unknown verdict")
            for field in ("claim_id", "cell_anchor", "verbatim_proof", "rationale"):
                if field in row and (not isinstance(row[field], str)
                                     or field in ("claim_id", "cell_anchor") and not row[field].strip()):
                    raise ValueError(f"invalid {field}")
            if not isinstance(row.get("incidental_findings", []), list):
                raise ValueError("invalid incidental_findings")
            # Namespace anchor-only and legacy inputs to prevent ID collisions.
            if "claim_id" in row:
                key = ("id", row["claim_id"])
            elif "cell_anchor" in row:
                key = ("anchor", row["cell_anchor"])
            else:
                key = ("legacy", "")
            yield (doc, check, key), row


def adjudicate(*sources):
    """Yield adjudications, including splits, with a separate failure reason list.

    Legacy buckets are only for finding possible comparisons. They cannot
    establish consensus without a shared proof-derived identity.
    """
    if len(sources) < 2:
        raise ValueError("at least two referees required")
    indexes = []
    for source in sources:
        index = defaultdict(list)
        for key, row in records(source):
            index[key].append(row)
        if not index:
            raise ValueError("empty referee input")
        indexes.append(index)

    for doc, check, key in sorted(set().union(*indexes)):
        groups = [idx.get((doc, check, key), []) for idx in indexes]
        reasons = []
        if any(len(g) != 1 for g in groups):
            reasons.append("missing_or_duplicate_claim")
        rows = [g[0] for g in groups if g]
        raw_unanimous = not reasons and all(r["verdict"] in CONFIRM for r in rows)
        if len({r.get("cell_anchor") for r in rows}) != 1:
            reasons.append("cell_anchor_disagreement")
        pivots = [i for i, r in enumerate(rows)
                  if r["verdict"] in CONFIRM and PIVOT.search(r.get("rationale", ""))]
        if pivots:
            reasons.append("rationale_pivot")
        anchor = common_anchor(check, rows) if raw_unanimous else None
        if raw_unanimous and not anchor:
            reasons.append("proof_anchor_disagreement")
        claim = key[1] or ("legacy:" + digest(anchor) if anchor else None)
        yield {
            "doc_id": doc, "check": check, "claim_id": claim, "rows": rows,
            "raw_unanimous": raw_unanimous, "unanimous": raw_unanimous and not reasons,
            "reasons": reasons, "pivots": pivots,
            "basis": anchor[0] if anchor else None,
        }


def verify(*sources):
    matches, mismatches = [], []
    total = 0
    for decision in adjudicate(*sources):
        total += decision["raw_unanimous"]
        identity = {k: decision[k] for k in ("doc_id", "check", "claim_id")}
        if decision["reasons"]:
            mismatches.append(dict(identity, code=MISMATCH, reasons=decision["reasons"],
                                   pivot_referees=[i + 1 for i in decision["pivots"]]))
        elif decision["unanimous"]:
            matches.append(dict(identity, basis=decision["basis"]))
    return {"unanimous_pairs": total, "verified_count": len(matches),
            "unique_documents": len({m["doc_id"] for m in matches}),
            "mismatch_count": len(mismatches), "mismatches": mismatches, "verified": matches}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--referee-a", type=Path, required=True)
    parser.add_argument("--referee-b", type=Path, required=True)
    parser.add_argument("--referee", type=Path, action="append", default=[], help="additional referee")
    parser.add_argument("--report-json", type=Path)
    args = parser.parse_args(argv)
    paths = [args.referee_a, args.referee_b, *args.referee]
    try:
        report = verify(*(json.loads(p.read_text(encoding="utf-8")) for p in paths))
    except (OSError, ValueError) as error:
        report = {"mismatch_count": 1, "mismatches": [{"code": MISMATCH, "error": str(error)}]}
    output = json.dumps(report, indent=2) + "\n"
    if args.report_json:
        if args.report_json.resolve() in {p.resolve() for p in paths}:
            parser.error("report must not overwrite a referee file")
        try:
            args.report_json.write_text(output, encoding="utf-8")
        except OSError as error:
            parser.error(str(error))
    sys.stdout.write(output)
    return 2 if report["mismatches"] else 0


if __name__ == "__main__":
    sys.exit(main())
