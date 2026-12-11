"""VFL loyalty report — redemptions against sales, and what looks unusual (Manav, 11 Dec 2026, building on the 10 Dec
one-off "Loyalty points check"): "start 17th oct … add sale amount and Redemption val and % on total sales for the
period · three blocks All / South / East & NE · after that start the report South, East and North East: Category, Staff
Number on Bills, Unusual redemptions … regular. part of the VFL pack."

PAGES (house report style, report_td, landscape):
  1. Redemptions against sales, 17 Oct → the latest day: every store, region blocks, region totals, OVERALL — sales
     (NSV incl. GST, the VFL feed), bills, bills with points redeemed, per 100 bills, redemption ₹, % of sales.
  then for South, then East & NE:
  2. What was found (four checks, one line each) + Category: sales, redemption ₹ (a bill's redemption spread over its
     lines by their amounts), % of sales, redemption bills.
  3. Staff numbers on bills · salespeople with an unusual share of redemptions · numbers redeeming again and again ·
     points used from another number or a dummy number.

SOURCES: each store's newest Customers_FY file (the agents' daily file: bill, buyer's mobile, the mobile the points came
from, discount against points = LPDiscountAmt) joined bill by bill to the VFL feed (store, bill no → salesperson, lines,
category). The POS records the rupee discount, not points earned, so accruals are not shown. Staff numbers: the staff
list (STAFF_CSV, else the private copy of 11 Nov 2026) — a private file, never in this public repo.

RULES (as the 10 Dec report): a staff number on 5+ bills, 80%+ with no customer name, rung up by 3+ salespeople =
standing in for customers. A salesperson with 5+ redemption bills holding a quarter or more of the store's redemptions
and twice their share of its bills. A number redeeming on 3+ days or at 2+ stores. Points from a number other than the
buyer's, or from a number that is not a real mobile. Customer numbers are shown by their last 4 digits only.

    python loyalty_report.py [out.pdf]
"""
from __future__ import annotations

import collections as C
import csv
import datetime as dt
import io
import os
import re
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
START = dt.date(2026, 10, 17)            # the first redemption in the POS (Grand Kamraj Road) — Manav: "start 17th oct"
REGIONS = ("South", "East & NE")         # his order for the region sections
PRIVATE_STAFF = HERE.parent / "_private_keys" / "staff_list_2026-11-11.csv"


def mob(x) -> str:
    d = re.sub(r"\D", "", str(x or ""))
    return d[-10:] if len(d) >= 10 else d


def real(m: str) -> bool:
    return len(m) == 10 and m[0] in "6789" and len(set(m)) > 2


def mask(m: str) -> str:
    return ("••••" + m[-4:]) if m else "–"


def _date(s):
    s = str(s or "").strip().split(" ")[0]
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def _num(x) -> float:
    try:
        return float(str(x).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


# ---------------------------------------------------------------- inputs
def customer_bills(texts: dict) -> pd.DataFrame:
    """{code: Customers_FY csv text} → one row per bill: code, date, bill, cust, red, cname, net, lp."""
    rows = []
    for code, text in texts.items():
        for r in csv.DictReader(io.StringIO(text.lstrip("﻿"))):
            d = _date(r.get("BillDate"))
            if d is None:
                continue
            rows.append({"code": code, "date": d, "bill": (r.get("BillNo") or "").strip(),
                         "cust": mob(r.get("CustomerMobile")), "red": mob(r.get("RedMobileNumber")),
                         "cname": (r.get("CustomerName") or "").strip().title(), "net": _num(r.get("NetAmt")),
                         "lp": _num(r.get("LPDiscountAmt"))})
    return pd.DataFrame(rows, columns=["code", "date", "bill", "cust", "red", "cname", "net", "lp"]).drop_duplicates(["code", "bill", "date"])


# ★ 11 Dec 2026 (Manav: "a system to keep updating staff phone numbers, maybe we can do that on sheets"): the list lives
# in a PRIVATE Google Sheet in his Drive, "VFL Staff List (private)", shared read-only with the store-intake@ robot —
# the same key the alteration books use, which the morning job and the dashboard Space both hold. Edit the Sheet and
# the next report uses it. The id alone opens nothing (the Sheet is not shared with anyone else).
STAFF_SHEET = os.environ.get("STAFF_SHEET_ID", "1gDNjdZBRRWeRj3IhL9qcsGykSfPEvdY7yOwUl2BbGGk")
STAFF_SOURCE = ""          # what the last staff_list() read, for the card: "Google Sheet, edited 11 Dec 2026"


def _sheet_csv():
    """(csv text, 'Google Sheet, edited dd Mon yyyy') via the robot, or (None, why)."""
    try:
        import tailoring as T
        key = T.creds_path()
        if not Path(key).exists():
            return None, "no Drive key"
        d = T.drive(key)
        meta = d.files().get(fileId=STAFF_SHEET, fields="modifiedTime").execute()
        raw = d.files().export(fileId=STAFF_SHEET, mimeType="text/csv").execute().decode("utf-8")
        when = pd.Timestamp(meta["modifiedTime"]).tz_convert("Asia/Kolkata")
        return raw, f"the staff Sheet as edited {when:%d %b %Y}"
    except Exception as e:                       # fall back, and say so on the card
        return None, f"{type(e).__name__}"


def staff_list(path=None) -> dict:
    """{10-digit mobile: {emp, name, store}} from the staff list (Employee-Id, First Name Last Name, Mobile, Department
    like "112.MOHEY MANYAVAR JAYANAGAR")."""
    # ★ the morning job has no private folder: the list comes from the STAFF_CSV_CONTENT secret (never a repo file).
    # None = no list anywhere → the staff check is skipped and the card says so (never a silent "0 staff numbers").
    global STAFF_SOURCE
    inline = os.environ.get("STAFF_CSV_CONTENT")
    sheet, why = (None, "") if path else _sheet_csv()
    if sheet:
        src, STAFF_SOURCE = io.StringIO(sheet.lstrip("\ufeff")), why
    elif path is None and inline:
        src, STAFF_SOURCE = io.StringIO(inline.lstrip("\ufeff")), f"the saved copy of 11 Nov 2026 (Sheet unreadable: {why})"
    else:
        path = path or os.environ.get("STAFF_CSV") or PRIVATE_STAFF
        if not Path(path).exists():
            STAFF_SOURCE = ""
            return None
        src = open(path, encoding="utf-8-sig")
        STAFF_SOURCE = f"the file {Path(path).name}" + (f" (Sheet unreadable: {why})" if why else "")
    out = {}
    for r in csv.DictReader(src):
        m = mob(r.get("Mobile"))
        if real(m):
            code = re.match(r"(\d+)\.", str(r.get("Department") or ""))
            out[m] = {"emp": str(r.get("Employee-Id") or ""), "name": str(r.get("First Name Last Name") or "").strip().title(),
                      "store": int(code.group(1)) if code else None}
    return out


def inputs():
    import store_flows as FL
    return customer_bills(FL.fetch(("Customers_FY",))["Customers_FY"])


# ---------------------------------------------------------------- the figures
def frames(L, df, cust, asof):
    """(lines of the period with store code + region, bills with redemption + salesperson) — VFL stores only."""
    asof = pd.Timestamp(asof).date()
    master = L.load_store_master()
    code_of = dict(zip(master["tableau_name"], master["code"].astype(int)))
    d = df[(df["date"] >= pd.Timestamp(START)) & (df["date"] <= pd.Timestamp(asof))].copy()
    d["code"] = d[L.COL_STORE_LABEL].map(code_of)
    d = d[d["code"].notna()]
    d["code"] = d["code"].astype(int)
    d["day"] = d["date"].dt.date
    c = cust[(cust["date"] >= START) & (cust["date"] <= asof) & cust["code"].isin(set(d["code"]))].copy()
    sp = (d.groupby(["code", L.COL_BILL]).agg(sp=(L.COL_SALESPERSON, "first"), store=(L.COL_STORE_LABEL, "first"),
                                             region=(L.COL_REGION, "first")).reset_index()
          .rename(columns={L.COL_BILL: "bill"}))
    c = c.merge(sp, on=["code", "bill"], how="left")
    reg = d.groupby("code")[L.COL_REGION].first()
    name = d.groupby("code")[L.COL_STORE_LABEL].first()
    c["region"] = c["code"].map(reg)
    c["store"] = c["code"].map(name)
    c["sp"] = c["sp"].fillna("").astype(str).str.strip().str.title()
    return d, c


def summary_rows(L, d, c):
    """Per store: sales, bills, redemption bills, redemption ₹."""
    s = d.groupby(["code"]).agg(store=(L.COL_STORE_LABEL, "first"), region=(L.COL_REGION, "first"),
                                sales=(L.COL_AMOUNT, "sum"), bills=(L.COL_BILL_UID, "nunique")).reset_index()
    r = c[c["lp"] > 0].groupby("code").agg(rb=("bill", "size"), rv=("lp", "sum")).reset_index()
    s = s.merge(r, on="code", how="left").fillna({"rb": 0, "rv": 0.0})
    return s


def category_rows(L, d, c):
    """Per category: sales, redemption ₹ (each bill's redemption spread over its lines by amount), redemption bills."""
    import category_pdf as CP
    x = CP.categorise(d)
    red = c[c["lp"] > 0][["code", "bill", "lp"]].rename(columns={"bill": L.COL_BILL})
    x = x.merge(red, on=["code", L.COL_BILL], how="left")
    pos = x[L.COL_AMOUNT].clip(lower=0)                     # spread over SOLD lines only — a returned line took a
    keys = [x["code"], x[L.COL_BILL]]                       # negative share (Inside kurta −₹31, 11 Dec)
    billtot = pos.groupby(keys).transform("sum")
    nlines = pos.groupby(keys).transform("size")
    # a bill paid entirely with points has ₹0 lines (two ₹399 bills, 11 Dec): its discount is split evenly over its lines
    share = (pos / billtot.where(billtot != 0)).fillna(1 / nlines)
    x["alloc"] = x["lp"].fillna(0) * share
    g = x.groupby("_cat").agg(sales=(L.COL_AMOUNT, "sum"), rv=("alloc", "sum")).reset_index()
    rb = x[x["lp"].fillna(0) > 0].groupby("_cat").apply(lambda t: t[["code", L.COL_BILL]].drop_duplicates().shape[0])
    g["rb"] = g["_cat"].map(rb).fillna(0).astype(int)
    return g.sort_values("sales", ascending=False)


def checks(c, staff, region):
    """The four checks for one region → dict of lists."""
    bb = c[c["region"] == region]
    rr = bb[bb["lp"] > 0]
    # 1 staff numbers on bills
    srows = []
    staff = staff or {}
    hit = bb[bb["cust"].isin(staff) | bb["red"].isin(staff)]
    for m, L_ in hit.assign(m=[cu if cu in staff else re_ for cu, re_ in zip(hit["cust"], hit["red"])]).groupby("m"):
        s = staff[m]
        first = s["name"].split()[0].lower() if s["name"] else "?"
        named = sum(1 for n in L_["cname"] if n and first in n.lower())
        blank = sum(1 for n in L_["cname"] if not n)
        n = len(L_)
        srows.append({"name": s["name"], "emp": s["emp"], "home": s["store"], "where": ", ".join(sorted(set(L_["store"].dropna()))),
                      "bills": n, "days": L_["date"].nunique(), "net": float(L_["net"].sum()), "lp": float(L_["lp"].sum()),
                      "sp": L_["sp"].nunique(), "onbill": "own name" if named == n else ("no name" if blank == n else "mixed"),
                      "flag": n >= 5 and blank >= 0.8 * n and L_["sp"].nunique() >= 3})
    srows.sort(key=lambda r: (-r["flag"], -r["net"]))
    # 2 salespeople with an unusual share of redemptions
    prow = []
    for st, sb in bb.groupby("store"):
        sr = rr[rr["store"] == st]
        if sr.empty:
            continue
        cb, cr = C.Counter(sb["sp"]), C.Counter(sr["sp"])
        for sp, n in cr.items():
            if n < 5 or not sp:
                continue
            rs, bs = n / len(sr), cb[sp] / len(sb)
            prow.append({"sp": sp, "store": st, "n": n, "rs": rs, "bs": bs, "x": rs / bs if bs else 0,
                         "lp": float(sr[sr["sp"] == sp]["lp"].sum()), "flag": rs >= 2 * bs and rs >= 0.25})
    prow.sort(key=lambda r: (-r["flag"], -r["x"]))
    # 3 numbers redeeming again and again
    rep = []
    for m, L_ in rr.assign(m=[re_ or cu for re_, cu in zip(rr["red"], rr["cust"])]).groupby("m"):
        if L_["date"].nunique() >= 3 or L_["store"].nunique() >= 2:
            rep.append({"m": m, "n": len(L_), "days": L_["date"].nunique(), "stores": ", ".join(sorted(set(L_["store"].dropna()))),
                        "sp": ", ".join(f"{k} ({v})" for k, v in C.Counter(L_["sp"]).most_common(3) if k),
                        "lp": float(L_["lp"].sum())})
    rep.sort(key=lambda r: -r["n"])
    # 4 another person's number / not a real number
    other = rr[(rr["red"] != "") & (rr["cust"] != "") & (rr["red"] != rr["cust"])]
    bad = rr[[not real(re_ or cu) for re_, cu in zip(rr["red"], rr["cust"])]]
    odd = []
    for _, r in pd.concat([other.assign(why="points from another number"), bad.assign(why="not a real mobile number")]).iterrows():
        odd.append({"store": r["store"], "date": r["date"], "bill": r["bill"], "buyer": mask(r["cust"]), "from": mask(r["red"]),
                    "sp": r["sp"], "lp": float(r["lp"]), "why": r["why"]})
    return {"staff": srows, "sp": prow, "rep": rep, "odd": odd, "rb": len(rr), "bills": len(bb)}


# ---------------------------------------------------------------- pages (house CARD style — house_card)
# ★ 11 Dec 2026: Manav chose the WhatsApp card look ("B") over the report-pack grid and the manager-pack sheet, after
# "the design and style could still be better". Each page is a card: green header, headline tiles, one clean table with
# region bands, region TOTAL, OVERALL TOTAL, red ink only on the figure that matches a rule, the explanation in the footer.
D = "–"
ORDER = ("South", "East & NE")
WIDTH = 1200


def _money(v):
    import festive_admin as FADM
    return D if not v else FADM.money(v, 2)


def _rs(v):
    import afternoon_sale as A
    return D if not v else A.inr(v)


def _when(asof):
    return (f"{START:%d %b} to", f"{pd.Timestamp(asof):%d.%m.%Y}")


def card_summary(s, asof, n_look, reversed_=0.0, look_by=None):
    import house_card as HC
    o_rate = s["rb"].sum() / s["bills"].sum() if s["bills"].sum() else 0
    vals = lambda name, sales, bills, rb, rv: [name, _money(sales), f"{int(bills):,}", f"{int(rb):,}" if rb else D,
                                               f"{rb / bills * 100:.2f}" if bills and rb else D, _rs(rv),
                                               f"{rv / sales * 100:.2f}%" if sales and rv else D]
    tot = lambda t: (t["sales"].sum(), t["bills"].sum(), t["rb"].sum(), t["rv"].sum())
    rows = []
    for region in ORDER:
        t = s[s["region"] == region].sort_values("store")
        if t.empty:
            continue
        rows.append({"kind": "band", "vals": [region.upper()]})
        for _, r in t.iterrows():
            hi = r["rb"] >= 10 and r["bills"] and r["rb"] / r["bills"] >= 1.5 * o_rate
            rows.append({"kind": "store", "vals": vals(r["store"], r["sales"], r["bills"], r["rb"], r["rv"]),
                         "red": {4} if hi else set()})
        rows.append({"kind": "sub", "vals": vals(f"{region.upper()} TOTAL", *tot(t))})
    rows.append({"kind": "grand", "vals": vals("OVERALL TOTAL", *tot(s))})
    cols = [("Store", "l"), ("Sales", "r"), ("Bills", "r"), ("Bills with points", "r"), ("Per 100 bills", "r"),
            ("Redemption", "r"), ("% of sales", "r")]
    rev = f" · {_rs(-reversed_)} given back on returned bills is not deducted" if reversed_ < -0.5 else ""
    # ★ 11 Dec 2026 (Manav: "can we have this for Overall, South, East & NE"): one row of tiles per scope
    look_by = look_by or {}

    def strip(t, n):
        return [("Sales", _money(t["sales"].sum())), ("Points redeemed", _rs(t["rv"].sum())),
                ("% of sales", f"{t['rv'].sum() / t['sales'].sum() * 100:.2f}%" if t["sales"].sum() else D),
                ("To look into", f"{n}", n > 0)]
    tr = HC.tile_rows([("Overall", strip(s, n_look))]
                      + [(r, strip(s[s["region"] == r], look_by.get(r, 0))) for r in ORDER if (s["region"] == r).any()])
    return HC.card("VFL loyalty", "Points redeemed against sales", _when(asof), [], HC.grid(cols, rows),
                   "Redemption = discount given against points on the bill (POS) · sales = NSV incl. GST · per 100 bills = "
                   "bills with points used per 100 bills · red = 10+ and 1.5× the overall rate" + rev, WIDTH, tile_html=tr)


def look_items(chs):
    """Every flagged item, one line each: what, who / number, store, detail."""
    out = {}
    for region in ORDER:
        if region not in chs:
            continue
        ch, items = chs[region], []
        for r in ch["staff"]:
            if r["flag"]:
                items.append(["Staff number", f"{r['name']} (Emp {r['emp']})", r["where"],
                              f"{r['bills']} bills on {r['days']} days, no customer name, {r['sp']} salespeople, {_money(r['net'])}"])
        for r in ch["sp"]:
            if r["flag"]:
                items.append(["Salesperson", r["sp"], r["store"],
                              f"{r['rs']:.0%} of the store's redemptions against {r['bs']:.0%} of its bills ({r['n']} bills)"])
        for r in ch["rep"]:
            items.append(["Repeat number", mask(r["m"]), r["stores"],
                          f"{r['n']} redemptions on {r['days']} days, {_rs(r['lp'])} · {r['sp']}"])
        for r in ch["odd"]:
            items.append(["Another number", r["buyer"], r["store"], f"{r['bill']} on {r['date']:%d %b}: {r['why']}, {_rs(r['lp'])}"])
        out[region] = items
    return out


def card_look(chs, asof):
    import house_card as HC
    items = look_items(chs)
    rows = []
    for region, its in items.items():
        rows.append({"kind": "band", "vals": [f"{region.upper()} · {len(its)}"]})
        rows += [{"kind": "store", "vals": v, "red": {0}} for v in its] or [{"kind": "store", "vals": ["Nothing to look into", "", "", ""]}]
    count = lambda key: sum((sum(x["flag"] for x in chs[r][key]) if key in ("staff", "sp") else len(chs[r][key])) for r in chs)
    tiles = [("Staff numbers", f"{count('staff')}", count("staff") > 0), ("Salespeople", f"{count('sp')}", count("sp") > 0),
             ("Repeat redeemers", f"{count('rep')}", count("rep") > 0), ("Another number", f"{count('odd')}", count("odd") > 0)]
    return HC.card("VFL loyalty", "What to look into", _when(asof), tiles,
                   HC.grid([("What", "L"), ("Who", "l"), ("Store", "l"), ("Why", "l")], rows),
                   "Staff number: on 5+ bills, mostly with no customer name, by 3+ salespeople · salesperson: 5+ redemption "
                   "bills, a quarter of the store's redemptions and twice their share of its bills · repeat: a number using "
                   "points on 3+ days or at 2+ stores · customer numbers by their last 4 digits · reasons to ask, not proof",
                   WIDTH)


def card_category(L, d, c, asof):
    import house_card as HC
    gs = {r: category_rows(L, d[d[L.COL_REGION] == r], c[c["region"] == r]) for r in ORDER}
    ov = category_rows(L, d, c)
    ovi = ov.set_index("_cat")
    cats = [k for k in ov.sort_values("sales", ascending=False)["_cat"] if ovi.loc[k, "sales"] > 0]

    def two(g, k):
        t = g.set_index("_cat")
        if k not in t.index or not t.loc[k, "rv"]:
            return [D, D]
        return [_rs(t.loc[k, "rv"]), f"{t.loc[k, 'rv'] / t.loc[k, 'sales'] * 100:.2f}%"]
    rows = [{"kind": "store", "vals": [k] + two(gs["South"], k) + two(gs["East & NE"], k) + two(ov, k)} for k in cats]
    tot = lambda g: [_rs(g["rv"].sum()), f"{g['rv'].sum() / g['sales'].sum() * 100:.2f}%" if g["sales"].sum() else D]
    rows.append({"kind": "grand", "vals": ["OVERALL TOTAL"] + tot(gs["South"]) + tot(gs["East & NE"]) + tot(ov)})
    top = ov.sort_values("rv", ascending=False).iloc[0]
    hi = ov[ov["sales"] >= 0.01 * ov["sales"].sum()].assign(p=lambda t: t["rv"] / t["sales"]).sort_values("p").iloc[-1]
    tiles = [("Most redeemed on", top["_cat"]), ("Its redemption", _rs(top["rv"])),
             ("Highest % of sales", f"{hi['_cat']} {hi['rv'] / hi['sales'] * 100:.2f}%")]
    cols = [("Category", "l"), ("South", "r"), ("South %", "r"), ("East & NE", "r"), ("East & NE %", "r"),
            ("Overall", "r"), ("Overall %", "r")]
    return HC.card("VFL loyalty", "Redemption by category", _when(asof), tiles, HC.grid(cols, rows, dense=True),
                   "Each bill's discount is shared across the pieces sold on it, by amount · % = redemption ÷ the "
                   "category's sales in that region · every category with sales · highest % among categories with 1%+ of sales",
                   WIDTH)


def _banded(chs, key, line, ncols, empty="None"):
    rows = []
    for region in ORDER:
        if region not in chs:
            continue
        rows.append({"kind": "band", "vals": [region.upper()]})
        got = [line(r) for r in chs[region][key]]
        rows += got or [{"kind": "store", "vals": [empty] + [""] * (ncols - 1)}]
    return rows


def card_staff(chs, asof, staff_date=None, no_list=False):
    import house_card as HC
    cols = [("Staff member", "l"), ("Emp", "l"), ("Bills at", "l"), ("Bills", "r"), ("Days", "r"), ("Sales", "r"),
            ("Redeemed", "r"), ("Salespeople", "r"), ("Name on bill", "l")]
    line = lambda r: {"kind": "store", "red": {3, 8} if r["flag"] else set(),
                      "vals": [r["name"], r["emp"], r["where"], f"{r['bills']:,}", f"{r['days']:,}", _money(r["net"]),
                               _rs(r["lp"]), f"{r['sp']:,}", r["onbill"]]}
    allr = [r for g in chs.values() for r in g["staff"]]
    fl = [r for r in allr if r["flag"]]
    tiles = [("Staff numbers found", f"{len(allr)}"), ("On customers' bills", f"{len(fl)}", bool(fl)),
             ("Sales on those bills", _money(sum(r["net"] for r in fl)) if fl else D, bool(fl))]
    staff_date = staff_date or STAFF_SOURCE or "the staff list"
    if no_list:
        tiles = [("Staff list", "not available", True)]
        staff_date = "no staff list — NOT AVAILABLE TO THIS RUN, staff numbers were not checked"
    return HC.card("VFL loyalty", "Staff numbers on bills", _when(asof), tiles,
                   HC.grid(cols, _banded(chs, "staff", line, len(cols)), dense=True),
                   f"Staff mobile numbers (from {staff_date}) on bills as the buyer or as the number the points "
                   "came from · red = on 5+ bills, mostly with no customer name, by 3+ salespeople: the number is "
                   "standing in for customers, and any points on those bills go to the staff member", WIDTH)


def card_salesperson(chs, asof):
    import house_card as HC
    cols = [("Salesperson", "l"), ("Store", "L"), ("Redemption bills", "r"), ("Share of store's redemptions", "r"),
            ("Share of store's bills", "r"), ("Discount", "r")]
    line = lambda r: {"kind": "store", "red": {3, 4} if r["flag"] else set(),
                      "vals": [r["sp"], r["store"], f"{r['n']:,}", f"{r['rs']:.0%}", f"{r['bs']:.0%}", _rs(r["lp"])]}
    allr = [r for g in chs.values() for r in g["sp"]]
    fl = [r for r in allr if r["flag"]]
    tiles = [("With 5+ redemption bills", f"{len(allr)}"), ("Unusual share", f"{len(fl)}", bool(fl)),
             ("Their discount", _rs(sum(r["lp"] for r in fl)) if fl else D)]
    return HC.card("VFL loyalty", "Redemptions by salesperson", _when(asof), tiles,
                   HC.grid(cols, _banded(chs, "sp", line, len(cols), "No salesperson with 5 or more"), dense=True),
                   "Salespeople with 5 or more bills where points were used · red = a quarter or more of the store's "
                   "redemptions and at least twice their share of its bills", WIDTH)


def card_repeat(chs, asof):
    import house_card as HC
    cols = [("Number", "l"), ("Redemptions", "r"), ("Days", "r"), ("Stores", "l"), ("Salespeople (bills)", "l"), ("Discount", "r")]
    line = lambda r: {"kind": "store", "vals": [mask(r["m"]), f"{r['n']:,}", f"{r['days']:,}", r["stores"], r["sp"], _rs(r["lp"])]}
    allr = [r for g in chs.values() for r in g["rep"]]
    odd = [r for g in chs.values() for r in g["odd"]]
    tiles = [("Repeat numbers", f"{len(allr)}", bool(allr)), ("Their redemptions", f"{sum(r['n'] for r in allr)}"),
             ("Points from another number", f"{len(odd)}", bool(odd))]
    rows = _banded(chs, "rep", line, len(cols))
    if odd:
        rows.append({"kind": "band", "vals": ["POINTS FROM ANOTHER NUMBER, OR A DUMMY NUMBER"]})
        rows += [{"kind": "store", "red": {0}, "vals": [r["buyer"] + " ← " + r["from"], "1", r["date"].strftime("%d %b"),
                                                       r["store"], r["sp"], _rs(r["lp"])]} for r in odd]
    return HC.card("VFL loyalty", "Numbers redeeming again and again", _when(asof), tiles, HC.grid(cols, rows),
                   "A number that used points on 3 or more days, or at 2 or more stores · several small redemptions on one "
                   "number is how points are drained · customer numbers by their last 4 digits", WIDTH)


def card_empty(asof):
    """No sales in the window (an as-of before 17 Oct, or an empty feed): one card that says so, never a crash."""
    import house_card as HC
    return HC.card("VFL loyalty", "Points redeemed against sales", _when(asof), [("Bills in the period", "0", True)],
                   HC.grid([("Store", "l"), ("Note", "l")],
                           [{"kind": "store", "vals": ["–", f"No VFL sales between {START:%d %b %Y} (loyalty began) "
                                                            f"and {pd.Timestamp(asof):%d %b %Y}"]}]),
                   "Nothing to report for this date", WIDTH)


def build_cards(L, df, cust, staff, asof):
    d, c = frames(L, df, cust, asof)
    if d.empty:
        return [card_empty(asof)]
    chs = {r: checks(c, staff, r) for r in ORDER if (d[L.COL_REGION] == r).any()}
    looks = look_items(chs)
    n_look = sum(len(v) for v in looks.values())
    return [card_summary(summary_rows(L, d, c), asof, n_look, float(c.loc[c["lp"] < 0, "lp"].sum()),
                         {r: len(v) for r, v in looks.items()}),
            card_look(chs, asof), card_category(L, d, c, asof), card_staff(chs, asof, no_list=not staff),
            card_salesperson(chs, asof),
            card_repeat(chs, asof)]


def build_pdf(df, asof, cust=None, staff=None, basis_label: str = "") -> tuple[str, bytes]:
    import house_card as HC
    import loader as L
    cust = inputs() if cust is None else cust
    staff = staff_list() if staff is None else staff
    asof = pd.Timestamp(asof)
    return (f"VFL LOYALTY {asof:%d %b %Y}.pdf".upper(), HC.pdf(build_cards(L, df, cust, staff, asof), WIDTH))


if __name__ == "__main__":
    import loader as L
    os.chdir(HERE)
    r = L.load_data(pf=None)
    df = r[0] if isinstance(r, tuple) else r
    name, pdf = build_pdf(df, L.as_of(df))
    out = sys.argv[1] if len(sys.argv) > 1 else name
    open(out, "wb").write(pdf)
    print("wrote", out)
