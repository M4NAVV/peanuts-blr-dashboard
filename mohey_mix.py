"""MOHEY AREA VS SALES % (was "Mohey Mix"; renamed by Manav, 9 Dec 2026) — store and Mohey area, sales, growth and productivity, region by region (8 Dec 2026).

Manav, 8 Dec 2026, with "BLR stores - Details SA.xlsx" (sheet "Mohey Mix") and "MOHEY AREA.xlsx": "Pls create a new
report in VFL with region wise block | daily whatsapp needed". His answers: part of the morning WhatsApp pack;
Jayanagar's Mohey area is 2,036 sq ft. ★ 9 Dec 2026: "TTM, nothing else" (was YTD + MTD), and a store's line is RED
when Mohey's share of its sales is below Mohey's share of its floor.

★ THE SHEET'S OWN DEFINITIONS, REBUILT EXACTLY. On FY 2025-26 (its period) this module reproduces the sheet to the
decimal — Grand Kamraj Road NSV ₹2,760.0 L, Mohey ₹678.2 L, productivity ₹12,342/sq ft:
  · NSV          = Bill Amount (the VFL feed's sale, GST included) — the sheet's figure, not ex-GST
  · Mohey NSV    = the dashboard's MOHEY brand line (loader.brand_line) — NOT Twamev Women, NOT Mebaz
  · productivity = NSV ÷ carpet area (₹ per sq ft for the period); Mohey productivity = Mohey NSV ÷ Mohey area
  · Mohey area % = Mohey area ÷ store area;  Mohey sale % = Mohey NSV ÷ store NSV
  · areas        = mohey_area.csv (carpet; from MOHEY AREA.xlsx)

★ LIKE TO LIKE, the house rules (region report): a store's GOLY compares its own comparable days — South from the
19 Apr takeover both years, a store opened inside last year (Silchar 1 Jun 2025) from its first anniversary, a store
with no last year at all (Dibrugarh) shows no GOLY and is left out of every total's GOLY (its sales still count).
Closed stores are left out. Totals' GOLY = like-to-like stores only, TY against LY on the same days.

★ 10 DEC 2026 — MENSWEAR AND WOMENSWEAR (Manav: "Do it menswear and womenswear and incorporate kids wear into
menswear data"). The Mohey columns became two blocks, by the product's own gender tag (loader.brand_gender — the rule
every gender report uses):
  · womenswear   = WOMEN: Mohey, Twamev Women, Mebaz.  Its floor = the Mohey area (the store's women's section)
  · menswear     = MEN + KIDS: Manyavar, Twamev Men, Manthan and kids.  Its floor = store area − Mohey area
  Menswear + womenswear = the store, to the rupee and the sq ft. Stores without a Mohey floor sell almost no women's
  wear (₹2.3 L over the TTM to 9 Dec 2026); their womenswear NSV still shows and still counts in the totals.
  · red line     = unchanged: womenswear's share of the sales below its share of the floor (= menswear above its)

    python mohey_mix.py [out.pdf]          build today's report (VFL feed) as a PDF
"""
from __future__ import annotations

import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
AREA_CSV = os.path.join(HERE, "mohey_area.csv")
MOHEY = "MOHEY"
REGIONS = ("South", "East & NE")


def areas() -> pd.DataFrame:
    a = pd.read_csv(AREA_CSV, comment="#")
    a["code"] = a["code"].astype(int)
    a["closure_date"] = pd.to_datetime(a["closure_date"], errors="coerce")
    return a.set_index("code")


def _takeovers(L) -> dict:
    """{code: takeover date} from the store master (loader.takeover_map is keyed by store NAME)."""
    m = L.load_store_master()
    return {int(c): pd.Timestamp(t) for c, t in zip(m["code"], m["takeover_date"]) if pd.notna(t)}


def _first_l2l_day(code, L) -> pd.Timestamp | None:
    """The first day this store has a last year to compare with (takeover or opening + 1 year); None = never."""
    tk = _takeovers(L).get(int(code))
    doo = L.doo_map().get(int(code))
    tk = pd.Timestamp(tk) if tk is not None and pd.notna(tk) else None
    doo = pd.Timestamp(doo) if doo is not None and pd.notna(doo) else None
    # ★ A TAKEOVER IS NOT AN OPENING. South's "date of opening" is recorded as the 19 Apr takeover, but those stores
    # traded before (the previous operator's year is in the feed) — compare from the takeover. Only a store that
    # really opened AFTER we took it over (Silchar 1 Jun 2025, Dibrugarh 23 Jan 2026) waits for its anniversary.
    if doo is not None and (tk is None or doo > tk):
        return doo + pd.DateOffset(years=1)
    return tk


def table(L, df: pd.DataFrame, start, end, asof=None, from_takeover: bool = True) -> pd.DataFrame:
    """One row per open VFL store with an area: sales and Mohey sales over [start, end], GOLY on the store's own
    comparable days, productivity and shares. `start`/`end` inclusive.

    from_takeover  True: a store's window starts at its takeover (South 19 Apr — YTD-style, ours only). False (TTM,
                   9 Dec 2026): every store over the full 365 days, so area productivity compares like with like —
                   South's then includes the previous operator's months, as the SA sheet's FY 2025-26 did.
    GOLY only counts days that HAVE a last year in the feed (it starts 1 Apr 2025): a TTM window's last year is
    partly before that, so its GOLY runs from 1 Apr 2026 (South 19 Apr, Silchar 1 Jun) until Apr 2027."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    asof = pd.Timestamp(asof or end)
    ar = areas()
    master = L.load_store_master()
    master["code"] = master["code"].astype(int)
    lab = dict(zip(master["code"], L.store_label(master["tableau_name"])))
    reg = dict(zip(master["code"], master["region"]))
    take = _takeovers(L)
    d = df[[L.COL_STORE_LABEL, "date", L.COL_AMOUNT]].copy()
    # ★ 10 Dec 2026: womenswear by the gender tag (Mohey + Twamev Women + Mebaz); the rest — men's and kids' — is
    # menswear. The "mohey" names below now carry womenswear (its floor is the Mohey area).
    d["mohey"] = L.brand_gender(df).astype(str).str.upper().eq("WOMEN").values
    floor = pd.Timestamp(d["date"].min()) + pd.DateOffset(years=1)       # first day the feed has a last year for
    rows = []
    for code, a in ar.iterrows():
        if pd.notna(a["closure_date"]) and a["closure_date"] <= end:
            continue                                            # closed: not part of the estate any more
        if code not in lab:
            continue
        s = d[d[L.COL_STORE_LABEL] == lab[code]]
        tk = take.get(int(code))
        t0 = max(start, pd.Timestamp(tk)) if from_takeover and tk is not None and pd.notna(tk) else start
        ty = s[(s["date"] >= t0) & (s["date"] <= end)]
        if ty.empty:
            continue
        l2l = _first_l2l_day(code, L)
        g0 = max(t0, l2l, floor) if l2l is not None else None   # comparable window start (TY dates)
        if g0 is not None and g0 <= end:
            tyc = s[(s["date"] >= g0) & (s["date"] <= end)]
            lyc = s[(s["date"] >= g0 - pd.DateOffset(years=1)) & (s["date"] <= end - pd.DateOffset(years=1))]
        else:
            tyc = lyc = s.iloc[0:0]
        r = {"code": int(code), "store": lab[code], "region": reg.get(code, ""), "area": float(a["area"]),
             "mohey_area": float(a["mohey_area"] or 0), "nsv": float(ty[L.COL_AMOUNT].sum()),
             "m_nsv": float(ty.loc[ty["mohey"], L.COL_AMOUNT].sum()),
             "c_ty": float(tyc[L.COL_AMOUNT].sum()), "c_ly": float(lyc[L.COL_AMOUNT].sum()),
             "cm_ty": float(tyc.loc[tyc["mohey"], L.COL_AMOUNT].sum()), "cm_ly": float(lyc.loc[lyc["mohey"], L.COL_AMOUNT].sum()),
             # marked only when later than the store's own start (South's takeover is already in the title)
             # marked only when later than expected (the feed's first last-year day, and the takeover — South's
             # 19 Apr is said once in the page note, not on eight rows)
             "l2l_from": g0 if (g0 is not None and g0 > max([t0, floor] + ([pd.Timestamp(tk)] if tk is not None
                                                                       and pd.notna(tk) else []))) else None,
             "no_l2l": not (lyc[L.COL_AMOUNT].sum() > 0)}
        rows.append(r)
    return pd.DataFrame(rows)


def _derive(r: dict) -> dict:
    """GOLY, productivity and shares from the sums in r (a store or a total)."""
    g = lambda ty, ly: (ty / ly - 1) * 100 if ly else None
    return {**r,
            "goly": None if r.get("no_l2l") else g(r["c_ty"], r["c_ly"]),
            "m_goly": None if r.get("no_l2l") or not r["mohey_area"] else g(r["cm_ty"], r["cm_ly"]),
            "prod": r["nsv"] / r["area"] if r["area"] else None,
            "m_prod": r.get("m_nsv_floor", r["m_nsv"]) / r["mohey_area"] if r["mohey_area"] else None,
            "m_area_pct": r["mohey_area"] / r["area"] * 100 if r["area"] and r["mohey_area"] else None,
            "m_sale_pct": r["m_nsv"] / r["nsv"] * 100 if r["nsv"] else None,
            # ★ 9 Dec 2026 (Manav: "if a stores area is 30% but if its sales for mohey are like 25%, so the line is
            # red"): Mohey earns a smaller share of the sales than it takes of the floor
            "under": bool(r["mohey_area"] and r["area"] and r["nsv"]
                          and r["m_nsv"] / r["nsv"] < r["mohey_area"] / r["area"]),
            **_mens(r, g)}


def _mens(r: dict, g) -> dict:
    """★ 10 Dec 2026: menswear (men's + kids') = the store less womenswear — sales, floor, GOLY, productivity, shares."""
    area, nsv = r["area"] - r["mohey_area"], r["nsv"] - r["m_nsv"]
    return {"n_area": area, "n_nsv": nsv,
            "n_goly": None if r.get("no_l2l") else g(r["c_ty"] - r["cm_ty"], r["c_ly"] - r["cm_ly"]),
            "n_prod": nsv / area if area else None,
            "n_area_pct": area / r["area"] * 100 if r["area"] else None,
            "n_sale_pct": nsv / r["nsv"] * 100 if r["nsv"] else None}


def _total(rows: pd.DataFrame, label: str) -> dict:
    """A total: sales and areas of every row; GOLY on the like-to-like rows only (their own comparable days)."""
    if rows.empty:
        return {}
    t = {k: float(rows[k].sum()) for k in ("area", "mohey_area", "nsv", "m_nsv", "c_ty", "c_ly", "cm_ty", "cm_ly")}
    # ★ 10 Dec 2026: womenswear NSV over EVERY store (menswear + womenswear = the total); its productivity only over
    # the stores that HAVE a women's floor (a stray Mebaz sale in a Manyavar-only store is not sales per women's sq ft)
    mo = rows[rows["mohey_area"] > 0]
    t["m_nsv_floor"] = float(mo["m_nsv"].sum())
    return {**t, "store": label, "no_l2l": not t["c_ly"]}


def blocks(tab: pd.DataFrame) -> list[tuple[str, list[dict]]]:
    """[(region, [rows… , total, M&M-only total])…, ("ALL", [total, M&M-only total])] — every row already derived."""
    out = []
    for region in REGIONS:
        r = tab[tab["region"] == region].sort_values("nsv", ascending=False)
        if r.empty:
            continue
        lines = [dict(_derive(x), kind="store") for x in r.to_dict("records")]
        lines.append(dict(_derive(_total(r, f"{region.upper()} TOTAL")), kind="total"))
        mm = r[r["mohey_area"] > 0]
        if len(mm):
            lines.append(dict(_derive(_total(mm, f"{region} — Manyavar & Mohey stores only")), kind="sub"))
        out.append((region, lines))
    if len(out) > 1:
        lines = [dict(_derive(_total(tab, "ALL STORES")), kind="total")]
        mm = tab[tab["mohey_area"] > 0]
        lines.append(dict(_derive(_total(mm, "All — Manyavar & Mohey stores only")), kind="sub"))
        out.append(("All stores", lines))
    return out


# ------------------------------------------------------------------ drawing (report_td house style)
UNDER_BG = (253, 228, 228)                    # a red line: Mohey's share of sales < its share of the floor
_SIX = [("AREA\n(SQ FT)", "r"), ("NSV\n(₹ L)", "r"), ("GOLY\n%", "r"), ("PROD.\n(₹/SQ FT)", "r"),
        ("AREA\n%", "r"), ("SALE\n%", "r")]
COLS = ([("STORE", "l"), ("AREA\n(SQ FT)", "r"), ("NSV\n(₹ L)", "r"), ("GOLY\n%", "r"), ("PROD.\n(₹/SQ FT)", "r")]
        + [("MENS " + h, a) for h, a in _SIX] + [("WOMENS " + h, a) for h, a in _SIX])
GOLY_COLS = (3, 7, 13)                        # printed red when negative


def _fmt_row(r: dict) -> list[str]:
    n = lambda v, f: "" if v is None or (isinstance(v, float) and pd.isna(v)) else f.format(v)
    mo = r["mohey_area"] > 0
    sells = r["m_nsv"] > 0 or mo               # women's sales without a women's floor: NSV and sale % only
    _lf = r.get("l2l_from")
    flag = r.get("kind") == "store" and ((_lf is not None and pd.notna(_lf)) or r.get("no_l2l"))
    return [r["store"] + (" ·" if flag else ""),
            n(r["area"], "{:,.0f}"), n(r["nsv"] / 1e5, "{:,.1f}"),
            ("no LY" if r.get("no_l2l") and r.get("kind") == "store" else n(r["goly"], "{:+.1f}%")),
            n(r["prod"], "{:,.0f}"),
            n(r["n_area"], "{:,.0f}"), n(r["n_nsv"] / 1e5, "{:,.1f}"),
            ("no LY" if r.get("no_l2l") and r.get("kind") == "store" else n(r["n_goly"], "{:+.1f}%")),
            n(r["n_prod"], "{:,.0f}"), n(r["n_area_pct"], "{:.1f}%"), n(r["n_sale_pct"], "{:.1f}%"),
            n(r["mohey_area"], "{:,.0f}") if mo else "", n(r["m_nsv"] / 1e5, "{:,.1f}") if sells else "",
            n(r["m_goly"], "{:+.1f}%") if mo else "", n(r["m_prod"], "{:,.0f}") if mo else "",
            n(r["m_area_pct"], "{:.1f}%") if mo else "", n(r["m_sale_pct"], "{:.1f}%") if sells else ""]


def render(bl, title: str):
    import report_td as R
    rows = []
    for region, lines in bl:
        hdr = [R.cell(region.upper(), align="l", fill=R.HDR_BG, bold=True)] + [R.cell(fill=R.HDR_BG) for _ in COLS[1:]]
        rows.append((hdr, R.ROW_H))
        for r in lines:
            vals = _fmt_row(r)
            fill = R.TOTAL_BG if r["kind"] == "total" else (R.LOC_BG if r["kind"] == "sub" else None)
            bold = r["kind"] != "store"
            under = r.get("under")
            if under and r["kind"] == "store":
                fill = UNDER_BG                       # the whole line red: Mohey sale % below Mohey area %
            cells = []
            for i, (v, (_, al)) in enumerate(zip(vals, COLS)):
                ink = R.NEG_INK if under else R.INK
                if i in GOLY_COLS and v.startswith("-"):
                    ink = R.NEG_INK
                cells.append(R.cell(v, align=al, fill=fill, bold=bold or under, ink=ink))
            rows.append((cells, R.ROW_H))
    header = [h for h, _ in COLS]
    return R._draw_grid(header, rows, title=title, landscape=True)


def _notes(tab: pd.DataFrame) -> str:
    """One short line: which stores are marked · and why."""
    bits = []
    for r in tab.itertuples():
        if r.no_l2l:
            bits.append(f"{r.store} no last year")
        elif r.l2l_from is not None and pd.notna(r.l2l_from):
            bits.append(f"{r.store} from {pd.Timestamp(r.l2l_from):%d %b}")
    return ("· GOLY later: " + ", ".join(bits)) if bits else ""


def title(start, end) -> str:
    return f"MENSWEAR & WOMENSWEAR AREA VS SALES % — TTM  ·  {start:%d %b %Y} to {end:%d %b %Y} (365 days)"


def ttm_window(asof) -> tuple[pd.Timestamp, pd.Timestamp]:
    """TTM = the 365 days to the latest data day (the dashboard's rule, feedback 22 Oct 2026)."""
    asof = pd.Timestamp(asof)
    return asof - pd.Timedelta(days=364), asof


def build_pdf(df: pd.DataFrame, asof, basis_label: str = "") -> tuple[str, bytes]:
    """★ 9 Dec 2026 (Manav: "this we need to do TTM, nothing else"): ONE page, the last 365 days, region blocks."""
    import loader as L
    import report_td as R
    start, asof = ttm_window(asof)
    tab = table(L, df, start, asof, asof, from_takeover=False)
    floor = pd.Timestamp(df["date"].min()) + pd.DateOffset(years=1)
    img = render(blocks(tab), title(start, asof))
    note = _notes(tab)
    pages = [(f"Mens = men's + kids' · womens = Mohey, Twamev Women, Mebaz (floor = Mohey area) · red = womens sale % "
              f"below womens area % · GOLY from {floor:%d %b %Y}, South 19 Apr"
              + (f" {note}" if note else ""), img)]
    with R._LOCK:
        pdf = R._pdf_from(pages, f"As of {asof:%d %b %Y} · NSV incl. GST · South TTM incl. previous operator"
                          + (f" · {basis_label}" if basis_label else ""))
    return (f"VFL MOHEY AREA VS SALES TTM {asof:%d %b %Y}.pdf".upper(), pdf)


if __name__ == "__main__":
    import loader as L
    os.chdir(HERE)
    df = L.load_data(pf=None)
    name, pdf = build_pdf(df, L.as_of(df))
    out = sys.argv[1] if len(sys.argv) > 1 else name
    open(out, "wb").write(pdf)
    print("wrote", out)
