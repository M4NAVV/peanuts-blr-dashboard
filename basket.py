"""BASKET & SINGLE BILLS — store by store, MTD and YTD, for East & NE, South and overall (9 Dec 2026).

Manav, 9 Dec 2026: "need another report to go out every morning from VFL's side, Store name MTD basket YTD basket MTD
single bill YTD single bill, this is again for east and south and overall. different reports."

★ THE STORE SHEET'S OWN MEASURES, so this can never disagree with the "seven measures" a manager already reads:
  · basket       = pieces per bill — loader.sold_units ÷ loader.bill_count (exchanges netted, every bill)
  · single bill  = single-piece bills ÷ all bills (a bill whose pieces add to one or fewer) — snapshots._one_kpi
  · MTD / YTD    = loader.report_frames: each store's window anchored to its takeover (South YTD from 19 Apr),
                   closure-capped — the same windows the store sheets and the region report use
Totals are computed over the pooled rows (all the region's bills), never an average of store ratios.

    python basket.py [out_dir]          today's three PDFs (VFL feed)
"""
from __future__ import annotations

import os
import sys

import pandas as pd

REGIONS = (("East & NE", "EAST & NE"), ("South", "SOUTH"), ("ALL", "OVERALL"))
COLS = [("STORE", "l"), ("MTD\nBASKET", "r"), ("YTD\nBASKET", "r"), ("MTD\nSINGLE BILL %", "r"), ("YTD\nSINGLE BILL %", "r")]


def _measures(L, d) -> dict:
    """{basket, single %, bills} for one slice — the store sheet's _one_kpi."""
    import snapshots as SN
    k = SN._one_kpi(L, d, {}, None, 0)
    return {"basket": k["abs"] if k["bills"] else None,
            "single": k["single"] / k["bills"] * 100 if k["bills"] else None, "bills": k["bills"]}


def table(L, df, asof) -> pd.DataFrame:
    """One row per store that billed this year (MTD or YTD): region, MTD/YTD basket and single-bill %."""
    asof = pd.Timestamp(asof)
    m_cur, _ = L.report_frames(df, "MTD", asof=asof)
    y_cur, _ = L.report_frames(df, "YTD", asof=asof)
    master = L.load_store_master()
    reg = dict(zip(L.store_label(master["tableau_name"]), master["region"]))
    # open stores only, as every VFL report: a store closed on or before the as-of is left out, rows and totals
    closed = {lab for lab, c in zip(L.store_label(master["tableau_name"]), master["code"].astype(int))
              if c in L.closed_map() and L.closed_map()[c] <= asof}
    m_cur = m_cur[~m_cur[L.COL_STORE_LABEL].isin(closed)]
    y_cur = y_cur[~y_cur[L.COL_STORE_LABEL].isin(closed)]
    rows = []
    for store in sorted(set(y_cur[L.COL_STORE_LABEL]) | set(m_cur[L.COL_STORE_LABEL])):
        m = _measures(L, m_cur[m_cur[L.COL_STORE_LABEL] == store])
        y = _measures(L, y_cur[y_cur[L.COL_STORE_LABEL] == store])
        if not (m["bills"] or y["bills"]):
            continue
        rows.append({"store": store, "region": reg.get(store, ""), "m_basket": m["basket"], "y_basket": y["basket"],
                     "m_single": m["single"], "y_single": y["single"], "m_bills": m["bills"], "y_bills": y["bills"]})
    t = pd.DataFrame(rows)
    t.attrs["frames"] = (m_cur, y_cur)
    return t


def _total(L, tab, stores, label) -> dict:
    """A total over the pooled rows of `stores` (not an average of their ratios)."""
    m_cur, y_cur = tab.attrs["frames"]
    m = _measures(L, m_cur[m_cur[L.COL_STORE_LABEL].isin(stores)])
    y = _measures(L, y_cur[y_cur[L.COL_STORE_LABEL].isin(stores)])
    return {"store": label, "m_basket": m["basket"], "y_basket": y["basket"], "m_single": m["single"],
            "y_single": y["single"], "kind": "total"}


def lines(L, tab, region) -> list[dict]:
    """The rows of one report: the region's stores and its total; OVERALL = every store, each region's subtotal, all."""
    out = []
    regions = ["East & NE", "South"] if region == "ALL" else [region]
    for r in regions:
        mine = tab[tab["region"] == r]
        if mine.empty:
            continue
        if region == "ALL":
            out.append({"store": r.upper(), "kind": "head"})
        out += [dict(x, kind="store") for x in mine.to_dict("records")]
        out.append(_total(L, tab, list(mine["store"]), f"{r.upper()} TOTAL" if region == "ALL" else "TOTAL"))
    if region == "ALL":
        out.append(dict(_total(L, tab, list(tab[tab["region"].isin(regions)]["store"]), "OVERALL TOTAL"), kind="grand"))
    return out


# ★ 9 Dec 2026 (Manav: "if a store is below 2 in basket, and above 50 in single bills, it goes red"). Cell by cell,
# MTD and YTD each on their own, totals too.
BASKET_MIN, SINGLE_MAX = 2.0, 50.0
BAD_BG = (253, 228, 228)


def breach(key: str, v) -> bool:
    if v is None or pd.isna(v):
        return False
    # judged on the number AS PRINTED: 1.996 prints "2.00" and must not show red as if below 2
    return round(v, 2) < BASKET_MIN if key.endswith("basket") else round(v, 1) > SINGLE_MAX


def render(rows, title):
    import report_td as R
    n = lambda v, f: "" if v is None or pd.isna(v) else f.format(v)
    grid = []
    for r in rows:
        if r["kind"] == "head":
            grid.append(([R.cell(r["store"], align="l", fill=R.HDR_BG, bold=True)]
                         + [R.cell(fill=R.HDR_BG) for _ in COLS[1:]], R.ROW_H))
            continue
        fill = R.TOTAL_BG if r["kind"] in ("total", "grand") else None
        bold = r["kind"] != "store"
        vals = [r["store"], n(r["m_basket"], "{:.2f}"), n(r["y_basket"], "{:.2f}"),
                n(r["m_single"], "{:.1f}%"), n(r["y_single"], "{:.1f}%")]
        bad = [False, *(breach(k, r.get(k)) for k in ("m_basket", "y_basket", "m_single", "y_single"))]
        grid.append(([R.cell(v, align=a, fill=BAD_BG if x else fill, bold=bold or x, ink=R.NEG_INK if x else R.INK)
                      for v, (_, a), x in zip(vals, COLS, bad)], R.ROW_H))
    grid.append(([R.cell("Basket = pieces per bill  ·  single bill = share of bills with one piece  ·  red = basket "
                         "below 2.00 or single bills above 50%  ·  open stores",
                         align="l", span=len(COLS), wrap=True)], R.ROW_H))
    return R._draw_grid([h for h, _ in COLS], grid, title=title, landscape=False)


def region_pdfs(L, df, asof) -> tuple[list, list]:
    """[(file name, PDF, tag)] for East & NE, South and overall — the sender's VFL 12a / 12b / 12c (East & NE / South / Overall)."""
    import report_names as RN
    import report_td as R
    asof = pd.Timestamp(asof)
    tab = table(L, df, asof)
    fy0 = pd.Timestamp(asof.year if asof.month >= 4 else asof.year - 1, 4, 1)
    out, failed = [], []
    for region, label in REGIONS:
        try:
            rows = lines(L, tab, region)
            if not [r for r in rows if r["kind"] == "store"]:
                failed.append(f"{region}: no store billed")
                continue
            img = render(rows, f"BASKET & SINGLE BILLS — {label}")
            per = f"MTD to {asof:%d %b} · YTD from {fy0:%d %b}" + (" (South 19 Apr)" if region in ("South", "ALL") else "")
            with R._LOCK:
                pdf = R._pdf_from([(per, img)], f"As of {asof:%d %b %Y}")
            out.append((RN.name("basket", asof, ".pdf", code=RN.VARIANT_CODES[("basket", region)], label=RN.VARIANT_LABELS[("basket", region)]), pdf, region))
        except Exception as e:                   # one region must not sink the others
            failed.append(f"{region}: {type(e).__name__}: {e}")
    return out, failed


if __name__ == "__main__":
    import loader as L
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    d = L.load_data()
    files, bad = region_pdfs(L, d, L.as_of(d))
    for name, b, _ in files:
        open(os.path.join(sys.argv[1] if len(sys.argv) > 1 else ".", name), "wb").write(b)
        print("wrote", name)
    print("failed:", bad or "none")
