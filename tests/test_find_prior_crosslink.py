"""Tests for sub-topic-strict prior cross-link matching."""

from tools.find_prior_crosslink import rank_prior_crosslinks


def test_aliens_matches_dyson_not_black_hole_flare():
    roots = [
        {"id": "2139360602183135443", "text": "A giant black hole 1.5 billion light-years away flared in 2011 and again in 2016 in NASA NEOWISE infrared photos across 169 galaxies."},
        {"id": "2131033859324354938", "text": "Remember the 7 stars in the Milky Way that made headlines as possible alien Dyson spheres? I checked all 7 with NASA SPHEREx."},
        {"id": "2132644325448171531", "text": "I had AI agents check 1 million star spectra, 67 published alien-signal claims, and partial Dyson spheres."},
    ]
    query = "Are we alone? I audited 22 astronomy surveys on Dyson spheres (Project Hephaistos), SETI, and Webb K2-18b."
    matches = rank_prior_crosslinks(query, roots)
    ids = [m["id"] for m in matches]
    assert "2139360602183135443" not in ids, "Black-hole flare must NOT match aliens/Dyson spheres!"
    assert ids[0] in ("2131033859324354938", "2132644325448171531")
    assert len(ids) == 2
