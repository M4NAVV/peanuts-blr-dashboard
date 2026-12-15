"""basket (9 Dec 2026): totals pool the region's bills — never an average of store ratios — and the three files are
named VFL 12a / 12b / 12c (11 Dec 2026; were VFL 12 EAST / SOUTH / OVERALL, before that BASKET …). No feed needed."""
import types

import pandas as pd

import basket as B
import report_names as RN


def test_three_regions_have_their_own_codes():
    assert [RN.VARIANT_CODES[("basket", r)] for r, _ in B.REGIONS] == ["VFL 12a", "VFL 12b", "VFL 12c"]


def test_a_total_pools_the_bills_not_the_store_ratios(monkeypatch):
    L = types.SimpleNamespace(COL_STORE_LABEL="store")
    frame = pd.DataFrame({"store": ["A"] * 9 + ["B"]})                     # A: 9 rows, B: 1 row
    seen = []

    def fake(Lm, d):                                                      # stands in for the store sheet's _one_kpi
        seen.append(sorted(set(d["store"])))
        return {"basket": float(len(d)), "single": 50.0, "bills": len(d)}

    monkeypatch.setattr(B, "_measures", fake)
    tab = pd.DataFrame([{"store": "A", "region": "South"}, {"store": "B", "region": "South"}])
    tab.attrs["frames"] = (frame, frame, frame, frame)           # MTD, YTD, MTD last year, YTD last year
    t = B._total(L, tab, ["A", "B"], "TOTAL")
    assert seen[-1] == ["A", "B"] and t["m_basket"] == 10.0              # one pooled slice of both stores' rows
    rows = B.lines(L, tab, "ALL")
    assert [r["kind"] for r in rows] == ["head", "store", "store", "total", "grand"]


def test_red_means_worse_than_last_year():
    """★ 15 Dec 2026 (Manav): growth / degrowth on last year, red if degrowth — basket DOWN, single-bill share UP."""
    assert round(B.gd(2.0, 2.5), 6) == -20.0 and B.gd(2.0, None) is None and B.gd(2.0, 0) is None
    assert B.worse("m_basket", -0.1) and not B.worse("y_basket", 0.3)
    assert B.worse("m_single", 0.1) and not B.worse("y_single", -5.0)
    assert not B.worse("m_basket", -0.04) and not B.worse("m_single", 0.04)   # prints -0.0% / +0.0%: not red
    assert not B.worse("m_basket", None)


def test_every_measure_has_this_year_last_year_and_gd():
    assert len(B.COLS) == 13 and [h.split("\n")[-1] for h, _ in B.COLS[1:4]] == ["TY", "LY", "G/D %"]
