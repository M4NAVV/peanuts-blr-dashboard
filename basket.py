"""BASKET & SINGLE BILLS — store by store, MTD and YTD, this year against last year (VFL 12a / 12b / 12c).

Manav, 9 Dec 2026: "need another report to go out every morning from VFL's side, Store name MTD basket YTD basket MTD
single bill YTD single bill, this is again for east and south and overall. different reports."

★ 15 Dec 2026 (Manav: "instead of making it absolute, like below 2 goes red for ABS, we need to do this on a comparision
basis, so compare stores mtd and ytd metrics this year to last year, and give the growth degrowth percentage, and red if
its degrowth … instead of coming as pdfs on whatsapp, better if they come as images"). His answers that day:
  · each measure shows THIS YEAR | LAST YEAR | G/D % (MTD basket, YTD basket, MTD single bill %, YTD single bill %)
  · red = WORSE than last year: basket DOWN, single-bill share UP (more one-piece bills is worse)
  · region / OVERALL totals compare ALL stores (each year's own stores), not like-to-like — the footer says so
  · sent as PICTURES (PNG), one per region, the report's own look; red is INK on the G/D figure only (report laws)

★ THE STORE SHEET'S OWN MEASURES, so this can never disagree with the "seven measures" a manager already reads:
  · basket       = pieces per bill — loader.sold_units ÷ loader.bill_count (exchanges netted, every bill)
  · single bill  = single-piece bills ÷ all bills (a bill whose pieces add to one or fewer) — snapshots._one_kpi
  · MTD / YTD    = loader.report_frames: each store's window anchored to its takeover (South YTD from 19 Apr),
                   closure-capped, and the SAME window one year earlier for last year
  · G/D %        = this year ÷ last year − 1 (a percentage change, as every G/D in the house — not points)
Totals are computed over the pooled rows (all the region's bills), never an average of store ratios.

    python basket.py [out_dir]          today's three PNGs (VFL feed)
"""
from __future__ import annotations

import io
import os
import sys

import pandas as pd

REGIONS = (("East & NE", "EAST & NE"), ("South", "SOUTH"), ("ALL", "OVERALL"))
MEASURES = (("m_basket", "MTD BASKET"), ("y_basket", "YTD BASKET"), ("m_single", "MTD SINGLE BILL %"),
            ("y_single", "YTD SINGLE BILL %"))
COLS = [("STORE", "l")] + [(f"{lab}\n{w}", "r") for _, lab in MEASURES for w in ("TY", "LY", "G/D %")]


def _measures(L, d) -> dict:
    """{basket, single %, bills} for one slice — the store sheet's _one_kpi."""
    import snapshots as SN
    if d is None or len(d) == 0:
        return {"basket": None, "single": None, "bills": 0}
    k = SN._one_kpi(L, d, {}, None, 0)
    return {"basket": k["abs"] if k["bills"] else None,
            "single": k["single"] / k["bills"] * 100 if k["bills"] else None, "bills": k["bills"]}


def gd(ty, ly):
    """this year ÷ last year − 1, in %; None when either side is missing or last year is 0."""
    if ty is None or ly is None or pd.isna(ty) or pd.isna(ly) or not ly:
        return None
    return (ty / ly - 1) * 100


def table(L, df, asof) -> pd.DataFrame:
    """One row per open store that billed this year (MTD or YTD): region, each measure this year and last year."""
    asof = pd.Timestamp(asof)
    m_cur, m_ly = L.report_frames(df, "MTD", asof=asof)
    y_cur, y_ly = L.report_frames(df, "YTD", asof=asof)
    master = L.load_store_master()
    reg = dict(zip(L.store_label(master["tableau_name"]), master["region"]))
    # open stores only, as every VFL report: a store closed on or before the as-of is left out, rows and totals
    closed = {lab for lab, c in zip(L.store_label(master["tableau_name"]), master["code"].astype(int))
              if c in L.closed_map() and L.closed_map()[c] <= asof}
    keep = lambda f: f[~f[L.COL_STORE_LABEL].isin(closed)]
    m_cur, m_ly, y_cur, y_ly = keep(m_cur), keep(m_ly), keep(y_cur), keep(y_ly)
    of = lambda f, s: f[f[L.COL_STORE_LABEL] == s]
    rows = []
    for store in sorted(set(y_cur[L.COL_STORE_LABEL]) | set(m_cur[L.COL_STORE_LABEL])):
        m, y = _measures(L, of(m_cur, store)), _measures(L, of(y_cur, store))
        if not (m["bills"] or y["bills"]):
            continue
        ml, yl = _measures(L, of(m_ly, store)), _measures(L, of(y_ly, store))
        rows.append({"store": store, "region": reg.get(store, ""),
                     "m_basket": m["basket"], "m_basket_ly": ml["basket"], "y_basket": y["basket"], "y_basket_ly": yl["basket"],
                     "m_single": m["single"], "m_single_ly": ml["single"], "y_single": y["single"], "y_single_ly": yl["single"],
                     "m_bills": m["bills"], "y_bills": y["bills"]})
    t = pd.DataFrame(rows)
    t.attrs["frames"] = (m_cur, y_cur, m_ly, y_ly)
    return t


def _total(L, tab, stores, label) -> dict:
    """A total over the pooled rows of `stores` (not an average of their ratios) — this year and last year, ALL the
    listed stores on both sides (Manav, 15 Dec 2026: totals compare all stores, not like-to-like)."""
    m_cur, y_cur, m_ly, y_ly = tab.attrs["frames"]
    pick = lambda f: f[f[L.COL_STORE_LABEL].isin(stores)]
    m, y, ml, yl = (_measures(L, pick(f)) for f in (m_cur, y_cur, m_ly, y_ly))
    return {"store": label, "m_basket": m["basket"], "m_basket_ly": ml["basket"], "y_basket": y["basket"],
            "y_basket_ly": yl["basket"], "m_single": m["single"], "m_single_ly": ml["single"], "y_single": y["single"],
            "y_single_ly": yl["single"], "kind": "total"}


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
        out.append(_total(L, tab, list(mine["store"]), f"{r.upper()} TOTAL"))     # house words: <REGION> TOTAL
    if region == "ALL":
        out.append(dict(_total(L, tab, list(tab[tab["region"].isin(regions)]["store"]), "OVERALL TOTAL"), kind="grand"))
    return out


def worse(key: str, g) -> bool:
    """★ 15 Dec 2026: red = worse than last year — basket DOWN, single-bill share UP. Judged on the G/D AS PRINTED
    (one decimal): -0.04% prints "-0.0%" and is not shown red."""
    if g is None or pd.isna(g):
        return False
    g = round(g, 1)
    return g < 0 if key.endswith("basket") else g > 0


def render(rows, title):
    import report_td as R
    n = lambda v, f: "–" if v is None or pd.isna(v) else f.format(v)
    grid = []
    for r in rows:
        if r["kind"] == "head":
            grid.append(([R.cell(r["store"], align="l", fill=R.HDR_BG, bold=True)]
                         + [R.cell(fill=R.HDR_BG) for _ in COLS[1:]], R.ROW_H))
            continue
        fill = R.TOTAL_BG if r["kind"] in ("total", "grand") else None
        bold = r["kind"] != "store"
        cells = [R.cell(r["store"], align="l", fill=fill, bold=bold)]
        for key, _ in MEASURES:
            fmt = "{:.2f}" if key.endswith("basket") else "{:.1f}%"
            ty, ly = r.get(key), r.get(key + "_ly")
            g = gd(ty, ly)
            bad = worse(key, g)
            cells += [R.cell(n(ty, fmt), align="r", fill=fill, bold=bold),
                      R.cell(n(ly, fmt), align="r", fill=fill, bold=bold),
                      R.cell(n(g, "{:+.1f}%"), align="r", fill=fill, bold=bold or bad, ink=R.NEG_INK if bad else R.INK)]
        grid.append((cells, R.ROW_H))
    grid.append(([R.cell("TY = this year · LY = the same dates last year · G/D % = change on last year · red = worse than "
                         "last year (basket down, single-bill share up) · basket = pieces per bill · single bill = share of "
                         "bills with one piece · totals: every open store, each year's own bills (not like-to-like) · "
                         "– = no bills that year",
                         align="l", span=len(COLS), wrap=True)], R.ROW_H))
    return R._draw_grid([h for h, _ in COLS], grid, title=title, landscape=True)


def page_png(img, section, label) -> bytes:
    """The report's own page (maroon frame, period band, as-of, footer) around the table — as ONE picture."""
    import report_td as R
    PP = R.PP
    page_w = img.width + 2 * (PP.MARGIN + PP.FRAME + PP.PAD)
    chrome = PP.MARGIN + PP.FRAME + PP.HEADER_H + PP.PAD + PP.FOOTER_H + PP.FRAME + PP.MARGIN
    page = PP._compose(img, section, label, 1, 1, page_w, footer_right=R.FOOTER_RIGHT, page_h=img.height + chrome)
    buf = io.BytesIO()
    page.convert("RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()


def region_pdfs(L, df, asof) -> tuple[list, list]:
    """[(file name, PNG, tag)] for East & NE, South and overall — the sender's VFL 12a / 12b / 12c. ★ 15 Dec 2026: pictures
    (Manav: "better if they come as images"); the name is kept because the sender calls it."""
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
            per = (f"MTD to {asof:%d %b} · YTD from {fy0:%d %b}" + (" (South 19 Apr)" if region in ("South", "ALL") else "")
                   + " · against the same dates last year")
            with R._LOCK:
                img = render(rows, f"BASKET & SINGLE BILLS — {label} · THIS YEAR vs LAST YEAR")
                png = page_png(img, per, f"As of {asof:%d %b %Y}")
            out.append((RN.name("basket", asof, ".png", code=RN.VARIANT_CODES[("basket", region)],
                                label=RN.VARIANT_LABELS[("basket", region)]), png, region))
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
