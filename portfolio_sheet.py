"""PORTFOLIO STORE SHEETS — the manager pack ("Store sheet") for a whole region as if it were ONE store (8 Dec 2026).

Manav, 8 Dec 2026: "can u make this same report for me, but at a south portfolio level" → "east also, and one
combined" → "u can push this for morning pack daily which is the director pack". Three files a morning: East & NE,
South and all stores — SM EAST / SM SOUTH / SM OVERALL, in the VFL PDFs of the WhatsApp pack (9 Dec 2026: "these are
part of VFL pack, not portfolio pack, since its only VFL data").

★ THE STORE SHEET'S OWN GENERATOR, UNCHANGED. Only its INPUTS are combined: the region's stores' rows relabelled as one
store (code 999), their month/year targets and A/B/C slabs summed (a slab kept only when every store with a target
this month has it), their Google reviews summed (rating weighted by review count). The generator itself — slabs,
like-to-like growth, the seven measures, the team stars — is snapshots_a4 / salespeople, exactly as for one store.

★ EVERY SWAP IS UNDONE. Feeding the combined store in needs a few module functions replaced for the length of one
build (the store master, slabs, the review readers, and the team page's fit and page break). They are put back in a
`finally`, so the morning sender — which builds twenty other reports in the same process — never sees them.

★ LIKE TO LIKE, the region report's rules: a store with no last year (Dibrugarh, opened 23 Jan 2026) is left out,
target too; Silchar (opened 1 Jun 2025) is compared from 1 Jun; a closed store keeps last year only for the months it
also traded this year; South (taken over 19 Apr 2026) starts at 19 Apr in both years. Tie-out 7 Dec 2026: South YTD
₹45.45 Cr vs ₹41.95 Cr, East ₹24.89 Cr vs ₹24.15 Cr (= the region report's like-to-like), all ₹70.35 Cr vs ₹66.09 Cr.

★ THE TEAM PAGE RUNS OVER PAGES. One store has 15-25 salespeople; a region has 80-160. The one-page fit would print
them unreadably small, so here the table is sized for three pages and cut at a row line, the follow-on pages titled
"team detail (continued)".
"""
from __future__ import annotations

import contextlib

import pandas as pd

CODE = 999
NO_L2L = (106,)                                 # Dibrugarh: no last year
REGIONS = (("South", "South", "South"), ("East & NE", "East & NE", "East & NE"), ("ALL", "Peanuts", "ALL"))


def _frame(L, df, asof, region):
    """(combined df, store-master rows of the stores in, display name)."""
    name = dict((r, n) for r, n, _ in REGIONS)[region]
    master = L.load_store_master()
    closed = L.closed_map()
    reg = ["South", "East & NE"] if region == "ALL" else [region]
    mine = master[master["region"].isin(reg)].copy()
    mine["_c"] = mine["code"].astype(int)
    mine = mine[~mine["_c"].isin(NO_L2L)]
    mine = mine[~mine["_c"].map(lambda c: c in closed and closed[c] < asof - pd.DateOffset(years=1))]
    lab_of = dict(zip(mine["_c"], L.store_label(mine["tableau_name"])))
    take = dict(zip(mine["_c"], pd.to_datetime(mine["takeover_date"], errors="coerce")))
    is_s = df[L.COL_STORE_LABEL].isin(lab_of.values())
    drop = pd.Series(False, index=df.index)
    for c, lab in lab_of.items():
        rows = df[L.COL_STORE_LABEL] == lab
        if c == 105:                            # Silchar: this year's Apr–May have no last year (it opened 1 Jun 2025)
            drop |= rows & (df["date"] >= "2026-04-01") & (df["date"] < "2026-06-01")
        if c in closed:                         # closed: last year only up to its closing date's anniversary
            drop |= rows & (df["date"] > closed[c] - pd.DateOffset(years=1)) & (df["date"] < "2026-04-01")
        tk = take.get(c)
        if tk is not None and pd.notna(tk) and tk > pd.Timestamp("2026-04-01"):   # South: from 19 Apr both years
            drop |= rows & (((df["date"] >= "2026-04-01") & (df["date"] < tk))
                            | ((df["date"] >= "2025-04-01") & (df["date"] < tk - pd.DateOffset(years=1))))
    out = df[~(drop & is_s)].copy()
    is_s = out[L.COL_STORE_LABEL].isin(lab_of.values())
    out.loc[is_s, L.COL_STORE_LABEL] = name
    out.loc[is_s, L.COL_STORE] = "Peanuts-" + name
    out.loc[is_s, "region"] = "South" if region == "South" else "East & NE"
    return out, mine, lab_of, name


def _pct(ty, ly):
    return None if not ly else (ty - ly) / ly * 100


def _br(v, unit="%"):
    return "" if v is None else f" ({v:+.1f}{unit})" if unit == "%" else f" ({v:+.0f} {unit})"


def with_change(which, t, l, sub: str) -> str:
    """The card's 'was …' line with the change in brackets: 'was 2.20 (-9.1%)'."""
    if which in ("sale", "abv", "abs", "asp"):
        return sub + _br(_pct(t[which], l[which]))
    if which == "bills":
        first, _, second = sub.partition("\n")
        return (first + _br(_pct(t["bills"], l["bills"]))
                + ("\n" + second + _br(_pct(t["units"], l["units"])) if second else ""))
    if which == "single" and t.get("bills") and l.get("bills"):
        pts = t["single"] / t["bills"] * 100 - l["single"] / l["bills"] * 100
        return sub + _br(pts, "pts")
    return sub


@contextlib.contextmanager
def _patched(L, SN, SL, A4, SP, master_row, codes, lab_of, name, targets):
    """Feed the combined store to the generator for one build; restore everything after."""
    import numpy as np
    from PIL import Image
    keep = {"master": L.load_store_master, "slabs": SL.for_store, "rv_in": A4.reviews_inputs,
            "reading": A4._reading, "fit": SP._fit_table, "new": A4._Sheet._new, "put": A4._Sheet.put}
    if SN is not None:
        keep["fmt"] = SN._fmt_kpi
    master = keep["master"]()
    m2 = pd.concat([master, master_row.to_frame().T], ignore_index=True)
    title = {"t": "morning briefing (continued)"}

    def _slabs(code, a):
        if code != CODE:
            return keep["slabs"](code, a)
        per = [keep["slabs"](c, a) for c in codes if c in targets and targets[c].get("mtd")]
        if not per or not all(per):
            return {}
        both = set.intersection(*(set(p) for p in per))
        return {k: sum(p[k] for p in per) for k in SL.SLABS if k in both}

    def _rv_inputs(Lm, d):
        got = keep["rv_in"](Lm, d)
        if got is None:
            return None
        rv, bills = got
        rv = rv.copy()
        rv.loc[rv["store"].isin(set(lab_of.values())), "store"] = name
        num = [c for c in rv.columns if pd.api.types.is_numeric_dtype(rv[c])]
        rv = rv.groupby([c for c in rv.columns if c not in num], as_index=False)[num].sum()
        return rv, bills

    def _read(store, a):
        if store != name:
            return keep["reading"](store, a)
        tot, wsum = 0, 0.0
        for n in lab_of.values():
            r, n_ = keep["reading"](n, a)
            if r is not None and n_ is not None and pd.notna(r) and pd.notna(n_):
                tot += int(n_)
                wsum += float(r) * int(n_)
        return (wsum / tot, tot) if tot else (None, None)

    def _new(self):
        self._img = Image.new("RGB", (A4.PAGE_W, self._page_h()), (255, 255, 255))
        self._y = A4.MARGIN
        self.pages.append(self._img)
        if len(self.pages) > 1:
            keep["put"](self, A4._heading(A4.CONTENT_W, f"{self.store} — {title['t']}", self.context))

    def _cut_rows(img):
        a = np.asarray(img.convert("L"))
        dark = (a < 200).mean(axis=1)
        return [y for y in range(len(dark)) if dark[y] > 0.85]          # full-width table rules

    def _put(self, img, gap=26):
        cap = self._page_h() - 2 * A4.MARGIN - self._foot_h() - 140
        if not self.bounded or img.height <= cap:
            return keep["put"](self, img, gap)
        lines, top = _cut_rows(img), 0
        while img.height - top > 0:
            room = self.room() if self._img is not None else cap
            if room < 200:
                self._new()
                room = self.room()
            if img.height - top <= room:
                keep["put"](self, img.crop((0, top, img.width, img.height)), gap)
                break
            cuts = [y for y in lines if top < y <= top + room]
            cut = (cuts[-1] + 1) if cuts else top + room
            keep["put"](self, img.crop((0, top, img.width, cut)), 0)
            self._new()
            top = cut

    def _fmt(which, t, l):
        """★ 9 Dec 2026 (Manav: "the data boxes to the bottom of the sheet … a small bracket with percentages … if ABS
        degrows from 2.2 to 2, then it shows that and a small percentage of degrowth also"). The SM sheets ONLY — the
        managers' store sheets keep the plain "was". A share (single-piece bills) moves in points, not percent."""
        head, sub = keep["fmt"](which, t, l)
        return head, with_change(which, t, l, sub)

    L.load_store_master = lambda: m2.copy()
    if SN is not None:
        SN._fmt_kpi = _fmt
    SL.for_store = _slabs
    A4.reviews_inputs = _rv_inputs
    A4._reading = _read
    SP._fit_table = lambda disp, money, pct, num, w, usable, fixed, **k: keep["fit"](
        disp, money, pct, num, w, usable * 3 + fixed * 2, fixed, **k)
    A4._Sheet._new = _new
    A4._Sheet.put = _put
    try:
        yield title
    finally:
        L.load_store_master = keep["master"]
        SL.for_store = keep["slabs"]
        A4.reviews_inputs = keep["rv_in"]
        A4._reading = keep["reading"]
        SP._fit_table = keep["fit"]
        A4._Sheet._new = keep["new"]
        A4._Sheet.put = keep["put"]
        if SN is not None:
            SN._fmt_kpi = keep["fmt"]


def build(L, df, asof, region) -> tuple[bytes, list[str]]:
    """One region ("South" | "East & NE" | "ALL") → (PDF bytes, [what failed]). Half a pack is still a pack, and said."""
    import salespeople as SP
    import slabs as SL
    import snapshots as SN
    import snapshots_a4 as A4
    asof = pd.Timestamp(asof)
    cdf, mine, lab_of, name = _frame(L, df, asof, region)
    codes = list(lab_of)
    row = mine.drop(columns="_c").iloc[0].copy()
    row["tableau_name"], row["code"] = name, CODE
    row["location"] = f"{name} portfolio ({len(codes)} stores)"
    row["format"] = "MANYAVAR & MOHEY"
    row["takeover_date"] = mine["takeover_date"].min()
    row["region"] = "South" if region == "South" else "East & NE"
    for c in ("sb", "ca"):
        if c in mine:
            row[c] = pd.to_numeric(mine[c], errors="coerce").sum()
    t = dict(SN._targets_for(asof))                                     # a copy: the shared cache is never touched
    t[CODE] = {"mtd": sum(t[c]["mtd"] for c in codes if c in t and "mtd" in t[c]),
               "ytd": sum(t[c]["ytd"] for c in codes if c in t and "ytd" in t[c])}
    failed = []
    brief = bg = cats = team = []
    with _patched(L, SN, SL, A4, SP, row, codes, lab_of, name, t) as title:
        try:
            brief = A4.store_sheet(L, cdf, asof, name, CODE, ff={}, targets=t, fmt="pages")[1]
        except Exception as e:
            failed.append(f"morning briefing — {type(e).__name__}: {e}")
        try:
            bg = A4.brand_gender_page(L, cdf, asof, name, CODE)
        except Exception as e:
            failed.append(f"targets, brand & gender — {type(e).__name__}: {e}")
        try:
            cats = A4.category_sheet_print(L, cdf, asof, name, CODE, ff={}, targets=t) or []
        except Exception as e:
            failed.append(f"categories — {type(e).__name__}: {e}")
        try:
            title["t"] = "team detail (continued)"
            made = SP.detailed_sheet(L, cdf, asof, name, CODE, fmt="pages")
            team = made[1] if made else []
        except Exception as e:
            failed.append(f"team detail — {type(e).__name__}: {e}")
        finally:
            title["t"] = "morning briefing (continued)"
        pages = A4.PACK_ORDER(brief, bg, cats, team)
        if not pages:
            return b"", failed or ["nothing built"]
        try:
            pages = A4.with_reviews(pages, L, cdf, asof, name, inputs=A4.reviews_inputs(L, cdf))
        except Exception as e:
            failed.append(f"Google reviews — {type(e).__name__}: {e}")
        return A4.pages_pdf(pages), failed


def region_pdfs(L, df, asof) -> tuple[list, list]:
    """[(file name, PDF, tag)] for South, East & NE, all stores — the sender's VFL 11a / 11b / 11c (East & NE / South / Overall)."""
    import report_names as RN
    out, failed = [], []
    for region, _name, tag in REGIONS:
        try:
            pdf, f = build(L, df, asof, region)
        except Exception as e:                  # one region must not sink the others
            failed.append(f"{region}: {type(e).__name__}: {e}")
            continue
        failed += [f"{region}: {x}" for x in f]
        if pdf:
            out.append((RN.name("portfolio_sheet", asof, ".pdf", code=RN.VARIANT_CODES[("portfolio_sheet", tag)], label=RN.VARIANT_LABELS[("portfolio_sheet", tag)]),
                        pdf, tag))
    return out, failed


if __name__ == "__main__":
    import os
    import sys
    import loader as L
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    d = L.load_data(pf=None)
    files, bad = region_pdfs(L, d, L.as_of(d))
    for n, b, _ in files:
        open(os.path.join(sys.argv[1] if len(sys.argv) > 1 else ".", n), "wb").write(b)
        print("wrote", n, len(b))
    print("failed:", bad or "none")
