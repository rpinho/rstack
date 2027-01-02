#!/usr/bin/env python3
"""Update Backlog Ranker genre heat from the local x-hot-watch queue."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile


HOT_JSONL = Path("~/.local/state/x-hot-watch/hot.jsonl")
REPLY_DRAFTS = Path("~/.local/share/x-engage/REPLY_DRAFTS.md")
OUT = Path(__file__).resolve().parents[1] / "state" / "trend_heat.json"
HALF_LIFE_HOURS = 36.0
MAX_AGE_HOURS = 168.0
PROVIDER = "gemini"
MODEL = "gemini-decision-1"
DIGEST_LIMIT = 20

# Only these bounded vocabulary matches may enter the external digest.
TERMS = {
    "space": r"space|nasa|esa|spacex|jwst|hubble|astronomy|astrophysics|telescopes?|"
             r"stars?|galaxies|galaxy|planets?|exoplanets?|mars|moon|lunar|solar|"
             r"asteroids?|comets?|black holes?|rockets?|satellites?|supernova",
    "medical": r"medical|medicine|health|clinical|trials?|rcts?|patients?|diseases?|"
               r"cancer|diabetes|vaccines?|drugs?|covid|oncology|cardiology|fda|nih|cdc",
    "physics": r"physics|quantum|particles?|cern|lhc|collider|photons?|electrons?|"
               r"neutrinos?|gravity|relativity|thermodynamics|fusion|plasma|higgs|"
               r"gravitational waves?|spacetime|fluid dynamics|aerodynamics|wave packets?",
    "ai_benchmark": r"ai|artificial intelligence|machine learning|benchmarks?|evals?|"
                    r"llms?|gpt|chatgpt|gemini|claude|openai|anthropic|deepmind|"
                    r"deepseek|grok|language models?|leaderboards?|swe bench",
    "earth": r"earth|climate|weather|ocean|geology|earthquakes?|quakes?|seismic|"
             r"volcanoes|volcano|volcanic|tsunamis?|hurricanes?|tornadoes|floods?|"
             r"storms?|lightning|wildfires?|noaa|usgs",
    "sports": r"sports?|espn|nba|nfl|mlb|nhl|fifa|olympics?|soccer|football|"
              r"basketball|baseball|hockey|tennis|cricket|boxing|athletes?|world cup",
}
GENRES = tuple(TERMS)
PATTERNS = {g: re.compile(r"\b(?:" + terms + r")\b") for g, terms in TERMS.items()}
HOT_HEADER = re.compile(r"^## HOT \S+ @\w+ https?://\S+/status/(\d+)\b")


def decay_weight(age_hours):
    return 0.5 ** (max(0.0, age_hours) / HALF_LIFE_HOURS)


def _lines(path):
    try:
        with Path(path).expanduser().open(encoding="utf-8", errors="replace") as stream:
            yield from stream
    except FileNotFoundError:
        return


def _active_posts(path, now):
    """Count JSON objects scanned and keep the newest valid entry per active ID."""
    scanned = 0
    posts = {}
    for line in _lines(path):
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                continue
            scanned += 1
            post_id = str(row["post_id"])
            queued = datetime.fromisoformat(str(row["queued_utc"]).replace("Z", "+00:00"))
            age = (now - queued).total_seconds() / 3600
        except (KeyError, TypeError, ValueError):
            continue
        if not post_id.isdecimal() or age > MAX_AGE_HOURS:
            continue
        if post_id not in posts or age < posts[post_id][0]:
            posts[post_id] = (age, row)
    return scanned, posts


def _draft_text(path, posts):
    """Read the first quote or plain paragraph after a HOT heading and status."""
    bodies = {}
    post_id = None
    for line in _lines(path):
        if line.startswith("## "):
            match = HOT_HEADER.match(line)
            post_id = match[1] if match and match[1] in posts else None
            quoted = False
        elif not post_id:
            continue
        elif line.startswith(">"):
            quoted = True
            bodies.setdefault(post_id, []).append(line[1:].strip())
        elif quoted or (post_id in bodies and not line.strip()):
            post_id = None
        elif line.strip() and not line.startswith("Status:"):
            bodies.setdefault(post_id, []).append(line.strip())
    return {key: " ".join(lines) for key, lines in bodies.items()}


def _topics(author, text):
    # Keep compound organization names and also split handles like NASAEarth.
    words = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", author)
    source = re.sub(r"[-_\s]+", " ", f"{author} {words} {text}".lower())
    return {g: sorted(set(matches)) for g, pattern in PATTERNS.items()
            if (matches := pattern.findall(source))}


def _decision(digest):
    questions = {"genre": {
        "type": "choice",
        "instructions": "Which genre dominates these recent posts? Each row gives a "
                        "recency weight and topic keywords. Weight posts accordingly.",
        "criteria": {g: g.replace("_", " ") for g in GENRES},
    }}
    try:
        if __package__:
            from . import decision_client
        else:
            import decision_client
        result = decision_client.try_decide(json.dumps(digest), questions,
                                            provider=PROVIDER, model=MODEL)
        if not result["available"] or result["provider"] != PROVIDER or result["model"] != MODEL:
            return None
        probs = result["answers"]["genre"]["probabilities"]
        if probs.keys() != TERMS.keys() or any(
            type(p) not in (int, float) or not 0 <= p <= 1 for p in probs.values()
        ):
            return None
        total = sum(probs.values())
        if total:
            return {g: probs[g] / total for g in GENRES}
    except Exception:
        # The optional client must never interrupt a local update or leak its errors.
        return None


def build_trend_heat(hot_jsonl=HOT_JSONL, reply_drafts=REPLY_DRAFTS, *, offline=False, now=None):
    """Give each matched post one decayed vote. Gemini contributes 25% when available."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    scanned, posts = _active_posts(hot_jsonl, now)
    quotes = _draft_text(reply_drafts, posts) if posts and reply_drafts else {}
    scores = dict.fromkeys(GENRES, 0.0)
    digest = []
    for post_id, (age, row) in sorted(posts.items(), key=lambda item: item[1][0]):
        topics = _topics(str(row.get("author", "")), quotes.get(post_id) or row.get("text", ""))
        if not topics:
            continue
        weight = decay_weight(age)
        if not offline and len(digest) < DIGEST_LIMIT:
            keywords = [term for terms in topics.values() for term in terms]
            digest.append((round(weight, 6), keywords[:12]))
        # One decayed vote per post, split equally across matching genres.
        for genre in topics:
            scores[genre] += weight / len(topics)

    probs = _decision(digest) if digest else None
    # Normalize to shares, retaining decay when less than one fresh vote remains.
    total = sum(scores.values())
    heat = {}
    for genre, score in scores.items():
        if probs:
            score = 0.75 * score + 0.25 * total * probs[genre]
        heat[genre] = round(score / max(1.0, total), 6)
    return {
        "updated_at_utc": now.isoformat().replace("+00:00", "Z"),
        "half_life_hours": HALF_LIFE_HOURS,
        "max_age_hours": MAX_AGE_HOURS,
        "items_scanned": scanned,
        "active_items": len(posts),
        "decision_used": bool(probs),
        "decision_provider": PROVIDER if probs else None,
        "decision_model": MODEL if probs else None,
        "genre_heat": heat,
        "genre_boost": {g: round(4.0 * heat[g], 2) for g in GENRES},
    }


def update_trend_heat(hot_jsonl=HOT_JSONL, reply_drafts=REPLY_DRAFTS, out=OUT, *,
                      offline=False, now=None):
    result = build_trend_heat(hot_jsonl, reply_drafts, offline=offline, now=now)
    out = Path(out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=out.parent, encoding="utf-8", delete=False) as tmp:
        json.dump(result, tmp, indent=2, allow_nan=False)
        tmp.write("\n")
    Path(tmp.name).replace(out)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hot-jsonl", type=Path, default=HOT_JSONL)
    parser.add_argument("--reply-drafts", type=Path, default=REPLY_DRAFTS)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--offline", action="store_true", help="Skip Gemini scoring")
    update_trend_heat(**vars(parser.parse_args(argv)))


if __name__ == "__main__":
    main()
