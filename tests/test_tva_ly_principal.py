"""Target vs achievement: last year + like-to-like GD%, and the parent-company page (Manav, 12 Nov 2026).
"Add LY MTD and GD% | LY YTD GD%" · "one more page … PARENT COMPANY WISE | LIKE SABHYATA/VFL/ABFRL" · principal from
the store master · South LY from the VFL feed's previous operator · GD% like to like."""
import pandas as pd

import report_td as R


def _rows():
    base = dict(mtd_target=100.0, ytd_target=1000.0, year_target=2000.0, mtd_bal=0.0, ytd_bal=0.0, ttm=0.0,
                region="East & NE", city="X", name="L", **{"from": pd.Timestamp("2026-04-01")})
    return [
        {**base, "code": 1, "brand": "MANYAVAR", "principal": "VFL", "mtd": 120.0, "ytd": 1100.0,
         "mtd_ty_l2l": 120.0, "mtd_ly": 100.0, "ytd_ty_l2l": 1100.0, "ytd_ly": 1000.0},
        {**base, "code": 2, "brand": "SABHYATA", "principal": "SAB", "mtd": 50.0, "ytd": 400.0,
         "mtd_ty_l2l": 50.0, "mtd_ly": 100.0, "ytd_ty_l2l": 400.0, "ytd_ly": 500.0},
        # a new store: no comparable last year — blank GD%, and it must NOT enter any total's pair
        {**base, "code": 3, "brand": "TURTLE", "principal": "TL", "mtd": 80.0, "ytd": 300.0,
         "mtd_ty_l2l": None, "mtd_ly": None, "ytd_ty_l2l": None, "ytd_ly": None},
    ]


def test_gd_is_from_the_pair_and_blank_without_last_year():
    r = _rows()
    assert R._tva_gd(r[0], "mtd") == "+20.0" and R._tva_gd(r[1], "ytd") == "-20.0"
    assert R._tva_gd(r[2], "mtd") == ""


def test_a_totals_gd_is_like_to_like_never_an_average_of_percentages():
    t = R._tva_total(_rows(), "G. TOTAL")
    assert t["mtd_ty_l2l"] == 170.0 and t["mtd_ly"] == 200.0          # the new store is out of the pair
    assert R._tva_gd(t, "mtd") == "-15.0"                              # (170-200)/200, not avg(+20, -50)
    assert t["mtd"] == 250.0                                           # but its sales are in ACHIEVED


def test_the_parent_page_renders_one_row_per_principal():
    sheet = {"rows": _rows(), "asof": pd.Timestamp("2026-11-11"), "principal_read": True}
    img = R.render_tva_principal(sheet)
    assert img.width > img.height                                      # a landscape table


def test_the_report_is_two_pages_store_sheet_then_parent_company():
    from pathlib import Path
    src = Path("report_td.py").read_text()
    assert "render_tva_principal(sheet, fill_w=main.width)" in src
    assert "render_target_vs_ach(sheet, by=\"principal\")" in src
    assert "own_heights=True" in src


def test_page_three_groups_stores_under_their_principal_with_a_total():
    """Manav, 12 Nov 2026: "the first page, but with brands as the subtotals. so, vfl and all under VFL"."""
    g = R._tva_group_principal(_rows())
    kinds = [(k, r.get("name") if k == "subtotal" else r["principal"]) for k, r in g]
    assert ("subtotal", "VFL TOTAL") in kinds and ("subtotal", "SAB TOTAL") in kinds
    first_total = next(i for i, (k, _) in enumerate(kinds) if k == "subtotal")
    assert all(p == kinds[first_total][1].replace(" TOTAL", "") for k, p in kinds[:first_total])


def test_projected_mtd_is_the_snapshots_rule():
    """22 Dec 2026 (Manav): TTM/PROJECTED MTD sits between MTD GD % and YTD TARGET on all three tables, and follows
    the snapshot's own MONTH TO DATE projection: MTD / days traded x days in the month."""
    import pandas as pd
    import report_td as R
    for heads in ([h for h, _ in R._tva_cols()], [h for h, _ in R.TVA_PRIN_COLS]):
        i = heads.index("TTM/PROJECTED MTD")
        assert heads[i - 2:i] == ["MTD GD %", "LY TOTAL MTD"] and heads[i + 1] == "YTD TARGET"
    asof = pd.Timestamp("2026-12-21")
    f = lambda mtd, start: round(R._tva_proj_mtd({"mtd": mtd, "from": pd.Timestamp(start)}, asof))
    assert f(94491467, "2026-04-01") == 139487404
    # opened mid-month: its own six days, over the 16 it can trade in December
    assert f(456077, "2026-12-16") == 1216205
    # a total is the sum of its store rows, on every grouping
    st = [{"mtd": 100.0, "ytd": 1.0, "from": pd.Timestamp("2026-04-19"), "city": "X", "name": "A", "code": 1, "principal": "P"},
          {"mtd": 50.0, "ytd": 1.0, "from": pd.Timestamp("2026-12-16"), "city": "X", "name": "B", "code": 2, "principal": "P"}]
    for r in st:
        r["mtd_proj"] = R._tva_proj_mtd(r, asof)
    want = st[0]["mtd_proj"] + st[1]["mtd_proj"]
    assert R._tva_total(st, "T")["mtd_proj"] == want
    for g in (R._tva_group(st), R._tva_group_principal(st)):
        assert [r["mtd_proj"] for k, r in g if k == "subtotal"][-1] == want


def test_ly_totals_are_last_years_whole_month_and_year():
    """22 Dec 2026 (Manav): LY TOTAL MTD just before TTM/PROJECTED MTD, LY TOTAL YTD just before the year-end column
    (on the parent page too, since 25 Dec). Whole periods; no last year = blank, never 0; totals = sum of rows."""
    heads = [h for h, _ in R._tva_cols()]
    assert heads[-2] == "LY TOTAL YTD" and heads[-1] in ("TTM SALES", "TTM/PROJECTED")
    assert [h for h, _ in R._tva_cols(R.TVA_PRIN_COLS)][-2:] == heads[-2:]
    asof, fy = pd.Timestamp("2026-12-21"), pd.Timestamp("2026-04-01")
    ts = pd.Timestamp
    east = pd.DataFrame([(ts(d), 1, s, "East & NE") for d, s in (
        ("2025-03-31", 1.0), ("2025-04-01", 10.0), ("2025-12-01", 100.0), ("2025-12-21", 200.0), ("2025-12-31", 400.0),
        ("2026-01-01", 1000.0), ("2026-03-31", 2000.0), ("2026-04-01", 9.0), ("2026-12-20", 50.0))]
        + [(ts("2026-12-20"), 2, 70.0, "East & NE"), (ts("2025-12-05"), 2, 0.0, "East & NE")],
        columns=["date", "code", "sales", "region"]).assign(brand="B", city="X", location="L", takeover_date=pd.NaT)
    ly = R._tva_ly(east, asof, {}, fy, vfl_df=pd.DataFrame())
    assert ly[1]["mtd_ly_total"] == 700.0 and ly[1]["ytd_ly_total"] == 3710.0
    assert ly[1]["mtd_ly"] == 300.0                                    # the like-to-like column is untouched
    assert "mtd_ly_total" not in ly.get(2, {}) and "ytd_ly_total" not in ly.get(2, {})
    r = _rows()
    r[0]["mtd_ly_total"], r[1]["mtd_ly_total"] = 700.0, 5.0
    t = R._tva_total(r, "T")
    assert t["mtd_ly_total"] == 705.0 and t["ytd_ly_total"] is None


def test_exec_snapshot_ly_total_is_the_tables_own_total():
    """24 Dec 2026 (Manav): LY TOTAL just before the projected column, in the EXECUTIVE and the VFL snapshot. Month
    rows = the table's LY TOTAL MTD, year rows = its LY TOTAL YTD, for the total and each region."""
    import pandas as pd
    heads = [h for h, _ in R._tva_exec_cols()]
    assert heads[-2] == "LY TOTAL" and heads[-1].startswith("PROJECTED")

    def row(region, m, y):
        return {"region": region, "brand": "MANYAVAR", "mtd": 10, "ytd": 50, "mtd_target": 20, "year_target": 200,
                "from": pd.Timestamp("2026-04-01"), "ttm": 60.0, "mtd_ly_total": m, "ytd_ly_total": y}
    rows = [row("East & NE", 100.0, 1000.0), row("East & NE", None, 7.0), row("South", 30.0, 300.0), row("South", None, None)]
    rows.append({**row("South", 5.0, 9.0), "brand": "TURTLE"})
    sheet = {"rows": rows, "asof": pd.Timestamp("2026-12-22"), "fy_start": pd.Timestamp("2026-04-01")}
    got = [(r["label"], r["ly_total"]) for k, r in R.tva_exec_rows(sheet) if k != "head"]
    assert got == [("OVERALL", 135.0), ("EAST & NE", 100.0), ("SOUTH", 35.0),
                   ("OVERALL", 1316.0), ("EAST & NE", 1007.0), ("SOUTH", 309.0)]
    assert got[0][1] == R._tva_total(rows, "G. TOTAL")["mtd_ly_total"] and got[3][1] == R._tva_total(rows, "G. TOTAL")["ytd_ly_total"]
    vfl = [r["ly_total"] for k, r in R.tva_exec_rows(sheet, R.is_vfl) if k != "head"]
    assert vfl == [130.0, 100.0, 30.0, 1307.0, 1007.0, 300.0]                       # Turtle left out
    for keep in (None, R.is_vfl):                                                   # and it draws, every row as wide as the head
        assert R.render_tva_exec(sheet, keep, fill_w=3000).width == 3000


def test_parent_page_ends_with_page_1s_ttm_and_ties_to_it(monkeypatch):
    """25 Dec 2026 (Manav): TTM as the LAST column of the parent company page = the figure that ends page 1's table.
    Same heading, same stores' `ttm`; region totals and G. TOTAL are printed identically on both pages."""
    rows = [{**r, "ttm": t, "region": g, "mtd_proj": 1.0} for r, t, g in
            zip(_rows() + _rows()[:1], (1234567.4, 7654321.3, None, 500.4), ("East & NE", "East & NE", "South", "South"))]
    sheet = {"rows": rows, "asof": pd.Timestamp("2026-12-24"), "principal_read": True, "months": ["Apr", "Dec"]}
    seen = []

    def grab(header, grid, **k):
        seen.append((header, [[c["text"] if isinstance(c, dict) else c for c in cells] for cells, _h in grid]))
        return None
    monkeypatch.setattr(R, "_draw_grid", grab)
    monkeypatch.setattr(R, "_cells", lambda values, *a, **k: [v[0] if isinstance(v, tuple) else v for v in values])
    R.render_target_vs_ach(sheet)
    R.render_tva_principal(sheet)
    (h1, g1), (h2, g2) = seen
    assert h1[-1] == h2[-1] and h1[-1] in ("TTM SALES", "TTM/PROJECTED")
    assert h2[-2] == "LY TOTAL YTD" and h2.count("TTM/PROJECTED MTD") == 1
    assert all(len(r) == len(h2) for r in g2)
    last = lambda g: {r[0]: r[-1] for r in g if r[0] in ("EAST & NE TOTAL", "SOUTH TOTAL", "G. TOTAL")}
    assert len(last(g1)) == 3 and last(g1) == last(g2)
    assert {r[0]: r[-1] for r in g2}["VFL"] == R._money(1234567.4 + 500.4)
