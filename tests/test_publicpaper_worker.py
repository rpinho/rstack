"""Unit tests for deterministic fast-paths and validation in tools/publicpaper_worker.py."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import publicpaper_worker as pw


def test_titleless_stub_detection() -> None:
    stubs = [
        "Cho CT, Wenner HA. Bacteriol. 1973. p. 1. COI number [1:CAS:528:DyaE3sXks1Ggtrw%3D]",
        "Cecic I, Korbelik M. Cancer Lett. 2002. p. 43. COI number [1:CAS:528:DC%2BD38XlvVWgsbc%3D]",
        "Masala O, Seshadri R. Annu. 2004. p. 41",
        "[EMBL:SRP017681] [https://www.ebi.ac.uk/ena/browser/view/SRP017681]",
    ]
    for stub in stubs:
        mode, ext, reason = pw.try_deterministic_reference_parse(stub)
        assert mode == "release"
        assert ext is None
        assert reason == "cannot_process"


def test_titled_references_parse_cleanly() -> None:
    real_ref = (
        "Smith J, Doe A. Longitudinal outcomes of early intervention in pediatric asthma. "
        "Lancet. 2021;398:102-110."
    )
    mode, ext, _ = pw.try_deterministic_reference_parse(real_ref)
    assert mode == "candidate"
    assert ext is not None
    assert ext["year"] == 2021
    assert "Longitudinal outcomes" in ext["title"]

    jats_ref = (
        "( , Kim , H. E. , Shim , H. J. , Jung , C. , Shin , I. S. , & Kim , J. M. 2022 ). "
        "Correlations of psychological distress with quality of life in cancer patients. "
        "Psycho-Oncology, 31(4), 600-608."
    )
    mode, ext, _ = pw.try_deterministic_reference_parse(jats_ref)
    assert mode == "candidate"
    assert ext is not None
    assert ext["year"] == 2022
    assert "Correlations of psychological distress" in ext["title"]

    etal_ref = (
        "[8] Zhu B, Finch.-Edmondson M, Leong KW, Zhang X, Lin QXX, et al. "
        "LncRNA SFTA1P mediates positive feedback regulation of the Hippo-YAP pathway. "
        "Cell Death Dis. 2021;12(1):55."
    )
    mode, ext, _ = pw.try_deterministic_reference_parse(etal_ref)
    assert mode == "candidate"
    assert ext is not None
    assert ext["year"] == 2021
    assert "LncRNA SFTA1P" in ext["title"]


def test_deterministic_statistic_pvalue_fast_path() -> None:
    hit = pw.try_deterministic_statistic_pvalue("Group A scored higher than Group B, t(18) = 2.10, p = 0.050.")
    assert hit is not None
    assert hit[0]["check"] == "pvalue"
    assert hit[0]["test"] == "t"
    assert hit[0]["df"] == 18

    hit_f = pw.try_deterministic_statistic_pvalue("ANOVA showed a main effect, F(2, 45) = 3.45, p = 0.040.")
    assert hit_f is not None
    assert hit_f[0]["test"] == "f"
    assert hit_f[0]["df2"] == 45

    # Mismatches, multiplicity corrections, one-tailed, and multi-test snippets must fall back to LLM
    assert pw.try_deterministic_statistic_pvalue("t(18) = 2.10, p = 0.001") is None
    assert pw.try_deterministic_statistic_pvalue("After Bonferroni correction, t(18) = 2.10, p = 0.050.") is None
    assert pw.try_deterministic_statistic_pvalue("One-tailed test gave t(18) = 2.10, p = 0.025.") is None
    assert pw.try_deterministic_statistic_pvalue("t(18) = 2.10, p = 0.050 and t(20) = 2.09, p = 0.050.") is None


def test_deterministic_table_na_fast_path() -> None:
    na_hit = pw.try_deterministic_table_na(
        "Table 1. Inclusion criteria and qualitative themes across 2020 and 2022 cohorts. "
        "Theme A: trust; Theme B: access."
    )
    assert na_hit is not None
    assert na_hit[0]["check"] == "not_applicable"

    # Numeric, NCT, and URL tables must never hit the NA fast-path
    assert pw.try_deterministic_table_na("Table 1. Responders 48 (40.0%) of 120.") is None
    assert pw.try_deterministic_table_na("Table 1. Trial NCT01234567 protocol summary.") is None
    assert pw.try_deterministic_table_na("Supplementary Table 1. Data at https://example.org/data.csv") is None


def test_discovery_auto_materials() -> None:
    ext, lbl, _, _, _ = pw.compute_extraction_label(
        {
            "check": "discovery",
            "verdict": "lead",
            "claim": "Sample-specific adoption increased from 10% to 36%.",
            "reasoning": "Discussion reports 10% in 2018 and 36% in 2022.",
            "how_to_check": "Check Table 2 and Discussion.",
            "materials": [],
        },
        "See 10.1098/rsos.250826 for details.",
        "lease-1",
        None,
        pw.PRIMARY_MODEL,
        None,
    )
    assert lbl == "lead"
    assert len(ext["materials"]) == 1
    assert ext["materials"][0]["doi"] == "10.1098/rsos.250826"


def test_split_author_rejects_isolated_initials() -> None:
    # Broken JATS string with odd comma parts must return [] so it falls back to LLM
    assert pw._split_author_segment("Perez , M. C. , & Neves , R. I. Sondak , V. K.") == []
    # Clean paired authors still work
    assert pw._split_author_segment("Kim , H. E. , Shim , H. J.") == ["Kim, H. E", "Shim, H. J"]

