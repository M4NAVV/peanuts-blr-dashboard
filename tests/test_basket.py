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
    tab.attrs["frames"] = (frame, frame)
    t = B._total(L, tab, ["A", "B"], "TOTAL")
    assert seen[-1] == ["A", "B"] and t["m_basket"] == 10.0              # one pooled slice of both stores' rows
    rows = B.lines(L, tab, "ALL")
    assert [r["kind"] for r in rows] == ["head", "store", "store", "total", "grand"]


def test_red_below_two_pieces_or_above_half_single_bills():
    """9 Dec 2026 (Manav): "below 2 in basket, and above 50 in single bills, it goes red"."""
    assert B.breach("m_basket", 1.99) and not B.breach("y_basket", 2.0)
    assert B.breach("m_single", 50.1) and not B.breach("y_single", 50.0)
    assert not B.breach("m_basket", None)
    assert not B.breach("m_basket", 1.996) and not B.breach("m_single", 50.04)   # prints 2.00 / 50.0%: not red
