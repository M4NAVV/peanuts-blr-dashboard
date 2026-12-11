"""mohey_mix (8 Dec 2026): the arithmetic of the Mohey Mix report, on made-up rows — no feed needed."""
import pandas as pd

import mohey_mix as MM


def _row(store, area, m_area, nsv, m_nsv, c_ty, c_ly, cm_ty, cm_ly, no_l2l=False, region="South"):
    return {"code": 1, "store": store, "region": region, "area": area, "mohey_area": m_area, "nsv": nsv,
            "m_nsv": m_nsv, "c_ty": c_ty, "c_ly": c_ly, "cm_ty": cm_ty, "cm_ly": cm_ly, "l2l_from": None,
            "no_l2l": no_l2l}


def test_derive_matches_the_sa_sheet_definitions():
    r = MM._derive(_row("Grand", 22363, 4679, 276_000_000, 67_820_000, 110, 100, 52, 50))
    assert round(r["prod"], 1) == round(276_000_000 / 22363, 1)           # NSV ÷ carpet
    assert round(r["m_prod"]) == round(67_820_000 / 4679)
    assert round(r["m_area_pct"], 1) == 20.9 and round(r["m_sale_pct"], 1) == 24.6
    assert round(r["goly"], 1) == 10.0 and round(r["m_goly"], 1) == 4.0


def test_a_store_without_last_year_shows_no_goly_and_stays_out_of_the_totals_goly():
    rows = pd.DataFrame([_row("Old", 1000, 0, 100.0, 0, 100.0, 80.0, 0, 0),
                         _row("New", 1000, 500, 50.0, 20.0, 0.0, 0.0, 0, 0, no_l2l=True)])
    assert MM._derive(rows.iloc[1].to_dict())["goly"] is None
    t = MM._derive(MM._total(rows, "TOTAL"))
    assert t["nsv"] == 150.0                                              # its sales still count
    assert round(t["goly"], 1) == 25.0                                    # 100 vs 80, the new store left out


def test_mohey_totals_only_over_stores_with_a_mohey_area():
    rows = pd.DataFrame([_row("M&M", 2000, 1000, 200.0, 50.0, 1, 1, 1, 1),
                         _row("Manyavar only", 1000, 0, 100.0, 3.0, 1, 1, 0, 0)])   # a stray Mohey sale, no area
    t = MM._derive(MM._total(rows, "TOTAL"))
    assert t["mohey_area"] == 1000 and t["m_nsv"] == 53.0                 # 10 Dec 2026: womenswear NSV, every store
    assert round(t["m_prod"], 3) == 0.05                                  # …but the stray ₹3 is not per women's sq ft
    assert t["n_nsv"] + t["m_nsv"] == t["nsv"]


def test_menswear_is_the_store_less_womenswear_kids_included():
    """10 Dec 2026 (Manav): "Do it menswear and womenswear and incorporate kids wear into menswear data"."""
    r = MM._derive(_row("A", 1000, 300, 100.0, 25.0, 110, 100, 30, 20))
    assert (r["n_area"], r["n_nsv"]) == (700, 75.0)
    assert round(r["n_area_pct"], 1) == 70.0 and round(r["n_sale_pct"], 1) == 75.0
    assert round(r["n_goly"], 1) == round((80 / 80 - 1) * 100, 1)        # (110-30) vs (100-20)
    assert round(r["n_prod"], 4) == round(75 / 700, 4)
    assert len(MM.COLS) == 17 and len(MM._fmt_row(dict(r, kind="store"))) == 17


def test_areas_file_has_jayanagar_mohey_at_2036():
    a = MM.areas()
    assert int(a.loc[112, "mohey_area"]) == 2036                          # Manav, 8 Dec 2026 (not the SA sheet's 2,178)
    assert int(a.loc[107, "area"]) == 22363 and int(a.loc[107, "mohey_area"]) == 4679


def test_a_line_is_red_when_mohey_sells_less_than_its_share_of_the_floor():
    """9 Dec 2026 (Manav): "if a stores area is 30% but if its sales for mohey are like 25%, so the line is red"."""
    red = MM._derive(_row("A", 1000, 300, 100.0, 25.0, 1, 1, 1, 1))      # 30% of the floor, 25% of sales
    ok = MM._derive(_row("B", 1000, 300, 100.0, 31.0, 1, 1, 1, 1))       # 30% of the floor, 31% of sales
    none = MM._derive(_row("C", 1000, 0, 100.0, 2.0, 1, 1, 0, 0))        # no Mohey area: never red
    assert red["under"] and not ok["under"] and not none["under"]


def test_ttm_is_the_365_days_to_the_latest_day():
    s, e = MM.ttm_window(pd.Timestamp("2026-12-08"))
    assert (s, e) == (pd.Timestamp("2025-12-09"), pd.Timestamp("2026-12-08")) and (e - s).days + 1 == 365
