"""Back-office report: online orders, store transfers and stock out for EVERY VFL store, with rupees (Manav, 11 Dec
2026: "we need another report for the backoffice also with the same data fields, which is a comphrehensive report for
all VFL stores, and has ruppee figures … u can decide the format given our usual styles").

★ 11 Dec 2026 later (Manav: "we also need it in a format that makes it easy to follow up with stores, and dont
highlight it red, just the font red is enough … how many are still open with less than 2 days, and all that"): a
FOLLOW-UP page comes first (open items by age, per store) and a CHASE LIST closes the report (every order / request to
chase now, store by store); late rows are red INK, no fill.

The same data and the same rules as the managers' last page (store_flows.py), in the house report style (report_td:
region blocks, region subtotal on blue, OVERALL on yellow, landscape A4):
  0. Follow-up                  per store: Browntape open 0–2 days / not packed 3–7 / 8–30 / over 30 days; transfers
                                due in 2 days / open, due later / past due 1–7 / 8–30 / over 30; to chase now; oldest
  1. Online orders (Browntape)  MTD + YTD: orders, packed, packed %, open (2 days or less), likely rejected, and the
                                likely-rejected value at MRP
  2. Store transfers (STF)      MTD + YTD: requests, packed, packed %, open (before due date), past due, past-due value
                                at MRP
  3. Stock out (GRTs)           MTD by destination (VFL / our stores / other franchisees): pieces and ₹ incl. GST; YTD
                                total pieces and ₹
A store row with something late this month is set in red ink. Values: orders and requests at MRP (the advice's RSP × qty —
no invoice exists yet); GRTs at the invoice value incl. GST (the GRT tab's number).

    python store_flows_report.py [out.pdf]
"""
from __future__ import annotations

import datetime as dt
import os
import sys
from pathlib import Path

import pandas as pd

import store_flows as FL

HERE = Path(__file__).resolve().parent
REGIONS = ("East & NE", "South")


def _stores(inp=None):
    """[(code, name, region)] VFL stores in the store master, by region then name — only stores whose agent sends the
    files (a closed store in the master, e.g. Vega Circle, is left out rather than counted as "none")."""
    import grt as GRT
    live = None
    if inp is not None:
        live = set(inp["grt"]["code"]) | set(inp["orders"]["code"])
    # ★ the pack's own store names ("Grand Kamraj Road", "Siliguri 2" — the store master's tableau_name, as BASKET / VFL 10)
    short = {}
    try:
        m = pd.read_csv(HERE / "store_master.csv")
        short = dict(zip(m["code"].astype(int), m["tableau_name"].astype(str)))
    except Exception:
        pass
    out = [(c, short.get(c, n), r) for c, (n, r) in GRT.stores().items() if r in REGIONS and (live is None or c in live)]
    return sorted(out, key=lambda x: (REGIONS.index(x[2]), x[1]))


def _money(v):
    import festive_admin as FADM
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else ("0" if not v else FADM.money(v, 2))


def _pct(a, b):
    return f"{a / b * 100:.1f}%" if b else ""


def _int(v):
    return "" if v is None else f"{int(v):,}"


# ---------------------------------------------------------------- figures
def order_figs(inp, code, asof, kind):
    """{"M": {...}, "Y": {...}} — counts and late value for the month and the year, or None when the store has none."""
    o = FL.order_rows(inp, code, asof, kind, with_value=True)
    if isinstance(o, list) or o.empty:
        return None
    asof = pd.Timestamp(asof).date()
    wins = {k: (a, b) for k, a, b, _ in FL._windows(asof) if k in ("MTD", "YTD")}
    out = {}
    for k, (a, b) in wins.items():
        w = o[(o["date"] >= a) & (o["date"] <= b)]
        n, p, late = len(w), int(w["packed"].sum()), int(w["late"].sum())
        out[k[0]] = {"n": n, "pk": p, "op": n - p - late, "late": late,
                     "lv": float(w.loc[w["late"], "open_value"].sum())}     # MRP of the items still not packed
    return out


def grt_figs(inp, code, asof):
    rows, tot = FL.grt_rows(inp, code, asof)
    by = {r["d"]: r for r in rows}
    g = lambda d, k: by.get(d, {}).get(k)
    return {"vq": g("To VFL", "MTDq"), "vv": g("To VFL", "MTDv"),
            "sq": g("To our stores", "MTDq"), "sv": g("To our stores", "MTDv"),
            "fq": g("To other franchisees", "MTDq"), "fv": g("To other franchisees", "MTDv"),
            "nq": g("Destination not known", "MTDq"), "nv": g("Destination not known", "MTDv"),
            "tq": tot["MTDq"], "tv": tot["MTDv"], "yq": tot["YTDq"], "yv": tot["YTDv"]}


def _add(acc, f):
    for k, v in f.items():
        if isinstance(v, dict):
            _add(acc.setdefault(k, {}), v)
        elif v is not None:
            acc[k] = acc.get(k, 0) + v
    return acc


# ---------------------------------------------------------------- cards (house CARD style — house_card)
# ★ 11 Dec 2026: Manav chose the WhatsApp card look for these reports ("the design and style could still be better" →
# three drawings → "B"). Each page a card: green header, headline tiles, one table with region bands, region TOTAL,
# OVERALL TOTAL in green, red ink only on the late figure, the explanation in the footer.
CHASE_DAYS = 30
D = "–"
WIDTH = 1300
LIST_ROWS = 30


def _z(v):
    return _int(v) if v else D


def _m(v):
    return _money(v) if v else D


def _flat(f):
    return {f"{k}_{x}": v for k, d in f.items() for x, v in d.items()}


def _banded(stores, fig, vals):
    """→ (rows, overall figures): region band, its stores, '<REGION> TOTAL', and finally 'OVERALL TOTAL'."""
    rows, overall = [], {}
    for region in REGIONS:
        lines, sub = [], {}
        for code, name, reg in stores:
            if reg != region:
                continue
            f = fig(code)
            if f is None:
                continue
            v, red = vals(f, name)
            lines.append({"kind": "store", "vals": v, "red": red})
            _add(sub, f)
        if not lines:
            continue
        rows += [{"kind": "band", "vals": [region.upper()]}] + lines + [{"kind": "sub", "vals": vals(sub, f"{region.upper()} TOTAL")[0]}]
        _add(overall, sub)
    rows.append({"kind": "grand", "vals": vals(overall, "OVERALL TOTAL")[0]})
    return rows, overall


def _when(asof, label="As of"):
    return (label, f"{pd.Timestamp(asof):%d.%m.%Y}")


def card_follow(inp, asof, stores):
    import house_card as HC

    def fig(code):
        f = follow_figs(inp, code, asof)
        return {"a": f["bt0"], "b": f["bt7"] + f["bt30"], "c": f["st2"], "d": f["st7"] + f["st30"], "n": f["n"],
                "v": f["v"], "o": f["btold"] + f["stold"]}

    def vals(f, name):
        return ([name, _z(f["a"]), _z(f["b"]), _z(f["c"]), _z(f["d"]), _z(f["n"]), _m(f["v"]), _z(f["o"])],
                {i for i, k in ((2, "b"), (4, "d")) if f[k]})
    rows, o = _banded(stores, fig, vals)
    cols = [("Store", "l"), ("Online open 0–2 days", "r"), ("Online not packed 3–30 days", "r"), ("Transfers due in 2 days", "r"),
            ("Transfers late 1–30 days", "r"), ("To chase", "r"), ("Value (MRP)", "r"), ("Older than 30 days", "r")]
    tiles = [("To chase", _z(o.get("n")), bool(o.get("n"))), ("Their value (MRP)", _m(o.get("v"))),
             ("Online not packed", _z(o.get("b")), bool(o.get("b"))), ("Transfers late", _z(o.get("d")), bool(o.get("d")))]
    return HC.card("Online orders & transfers", "Follow-up — what is open", _when(asof), tiles, HC.grid(cols, rows, dense=True),
                   "To chase = online orders not packed 3–30 days after assignment + transfers due within 2 days or 1–30 "
                   "days late · value = MRP of the pieces not packed · older than 30 days = counted, not chased · red = late",
                   WIDTH)


def card_orders(inp, asof, stores, kind):
    import house_card as HC

    def fig(code):
        f = order_figs(inp, code, asof, kind)
        return None if f is None else _flat(f)

    def vals(f, name):
        return ([name, _z(f.get("M_n")), _pct(f.get("M_pk", 0), f.get("M_n", 0)) or D, _z(f.get("M_late")), _z(f.get("Y_n")),
                 _pct(f.get("Y_pk", 0), f.get("Y_n", 0)) or D, _z(f.get("Y_late")), _m(f.get("Y_lv"))],
                {3} if f.get("M_late") else set())
    rows, o = _banded(stores, fig, vals)
    fy0 = FL._windows(pd.Timestamp(asof).date())[2][1]
    if kind == "bt":
        missing = [n for c, n, r in stores if order_figs(inp, c, asof, "bt") is None]
        cols = [("Store", "l"), ("MTD orders", "r"), ("MTD packed", "r"), ("MTD likely rejected", "r"), ("YTD orders", "r"),
                ("YTD packed", "r"), ("YTD likely rejected", "r"), ("YTD rejected value (MRP)", "r")]
        tiles = [("Orders this month", _z(o.get("M_n"))), ("Packed", _pct(o.get("M_pk", 0), o.get("M_n", 0)) or D),
                 ("Likely rejected", _z(o.get("M_late")), bool(o.get("M_late"))), ("This year, rejected (MRP)", _m(o.get("Y_lv")))]
        return HC.card("Online orders · Browntape", "Online orders — overall", (f"MTD · YTD from {fy0:%d %b}", f"{pd.Timestamp(asof):%d.%m.%Y}"),
                       tiles, HC.grid(cols, rows),
                       "Likely rejected = not packed 2 days after assignment (the POS does not record a rejection) · packed = "
                       "every piece packed · value = MRP of the pieces not packed · red = this month"
                       + (f" · no Browntape orders this year at {len(missing)} stores" if missing else ""), WIDTH)
    cols = [("Store", "l"), ("MTD requests", "r"), ("MTD packed", "r"), ("MTD late", "r"), ("YTD requests", "r"),
            ("YTD packed", "r"), ("YTD late", "r"), ("YTD late value (MRP)", "r")]
    tiles = [("Requests this month", _z(o.get("M_n"))), ("Packed", _pct(o.get("M_pk", 0), o.get("M_n", 0)) or D),
             ("Late this year", _z(o.get("Y_late")), bool(o.get("Y_late"))), ("Late value (MRP)", _m(o.get("Y_lv")))]
    return HC.card("Store transfers · STF", "Store transfers — overall", (f"MTD · YTD from {fy0:%d %b}", f"{pd.Timestamp(asof):%d.%m.%Y}"),
                   tiles, HC.grid(cols, rows, dense=True),
                   "VFL's requests to send stock to another store · late = not packed by the request's own due date · packed "
                   "= every piece packed · value = MRP of the pieces not packed · red = late this month", WIDTH)


def card_grt(inp, asof, stores):
    import house_card as HC

    def fig(code):
        f = grt_figs(inp, code, asof)
        return None if not f["yq"] else {k: (v or 0) for k, v in f.items()}

    def vals(f, name):
        return [name, _z(f["tq"]), _m(f["vv"]), _m(f["sv"]), _m(f["fv"]), _m(f["tv"]), _z(f["yq"]), _m(f["yv"])], set()
    rows, o = _banded(stores, fig, vals)
    cols = [("Store", "l"), ("MTD pcs", "r"), ("MTD to VFL", "r"), ("MTD to our stores", "r"), ("MTD to other franchisees", "r"),
            ("MTD total", "r"), ("YTD pcs", "r"), ("YTD total", "r")]
    tiles = [("Stock out this month", _m(o.get("tv"))), ("To VFL", _m(o.get("vv"))), ("To our stores", _m(o.get("sv"))),
             ("To other franchisees", _m(o.get("fv")))]
    fy0 = FL._windows(pd.Timestamp(asof).date())[2][1]
    return HC.card("Stock out · GRT", "Where the stock went", (f"MTD · YTD from {fy0:%d %b}", f"{pd.Timestamp(asof):%d.%m.%Y}"),
                   tiles, HC.grid(cols, rows, dense=True),
                   "GRT invoices by where the goods were shipped (e-invoice ship-to; none = to VFL) · ₹ = invoice value incl. GST",
                   WIDTH)


def open_items(inp, code, asof):
    """Every open (not packed) Browntape order and transfer request of a store, with its age and status words."""
    asof = pd.Timestamp(asof).date()
    o = inp["orders"]
    o = o[(o["code"] == code) & (o["date"] <= asof) & (~o["packed"])].copy()
    if o.empty:
        return o.assign(band=[], chase=[], status=[], sort=[])
    band, chase, status, srt = [], [], [], []
    for _, r in o.iterrows():
        if r["kind"] == "bt":
            age = (asof - r["date"]).days
            b = "bt0" if age <= 2 else ("bt7" if age <= 7 else ("bt30" if age <= 30 else "btold"))
            band.append(b); chase.append(b in ("bt7", "bt30"))
            status.append(f"assigned {age} day{'s' if age != 1 else ''} ago" if age else "assigned today")
            srt.append(-age)
        else:
            due = r["due"] if isinstance(r["due"], dt.date) and pd.notna(r["due"]) else r["date"] + dt.timedelta(days=7)
            left = (due - asof).days
            if left >= 0:
                b = "st2" if left <= 2 else "stlater"
                status.append("due today" if left == 0 else f"due in {left} day{'s' if left != 1 else ''}")
            else:
                late = -left
                b = "st7" if late <= 7 else ("st30" if late <= 30 else "stold")
                status.append(f"{late} day{'s' if late != 1 else ''} late")
            band.append(b); chase.append(b in ("st2", "st7", "st30")); srt.append(left)
    return o.assign(band=band, chase=chase, status=status, sort=srt)


def follow_figs(inp, code, asof):
    it = open_items(inp, code, asof)
    f = {b: 0 for b in ("bt0", "bt7", "bt30", "btold", "st2", "stlater", "st7", "st30", "stold")}
    if it.empty:
        return {**f, "n": 0, "v": 0.0, "oldest": None}
    for b, n in it["band"].value_counts().items():
        f[b] = int(n)
    c = it[it["chase"]]
    return {**f, "n": len(c), "v": float(c["open_value"].sum()), "oldest": (min(c["date"]) if len(c) else None)}


def _numbers(refs):
    refs = sorted(refs)
    if len(refs) <= 2:
        return ", ".join(refs)
    if all(x.startswith("STF") for x in refs):               # transfer numbers run in sequence: first – last
        return f"{refs[0]} – {refs[-1].split('/')[1]}"
    return f"{refs[0]}, {refs[1]} +{len(refs) - 2} more"


def chase_lines(inp, asof, stores, region):
    """One line per store and BATCH (same kind, day raised, due date) to chase now — a store is asked about a batch."""
    out = []
    for code, name, reg in stores:
        if reg != region:
            continue
        it = open_items(inp, code, asof)
        it = it[it["chase"]] if not it.empty else it
        if it.empty:
            continue
        it = it.assign(dkey=[d if isinstance(d, dt.date) and pd.notna(d) else None for d in it["due"]])
        g = (it.groupby(["kind", "date", "dkey"], dropna=False)
               .agg(n=("ref", "size"), val=("open_value", "sum"), refs=("ref", list), status=("status", "first"),
                    band=("band", "first"), sort=("sort", "min"))
               .reset_index().sort_values(["kind", "sort", "date"]))
        first = True
        for _, r in g.iterrows():
            late = r["band"] in ("bt7", "bt30", "st7", "st30")
            out.append({"kind": "store", "red": {7} if late else set(), "late": late, "n": int(r["n"]), "v": float(r["val"]),
                        "vals": [name if first else "", "Online order" if r["kind"] == "bt" else "Transfer",
                                 f"{r['date']:%d %b}", (D if r["kind"] == "bt" or r["dkey"] is None else f"{r['dkey']:%d %b}"),
                                 _int(r["n"]), _m(r["val"]), _numbers(r["refs"]), r["status"]]})
            first = False
    return out


def cards_chase(inp, asof, stores):
    import house_card as HC
    out = []
    cols = [("Store", "L"), ("What", "L"), ("Raised", "c"), ("Due", "c"), ("How many", "r"), ("Value (MRP)", "r"),
            ("Numbers", "l"), ("Status", "L")]
    for region in REGIONS:
        lines = chase_lines(inp, asof, stores, region)
        if not lines:
            continue
        tiles = [("Batches", f"{len(lines)}"), ("Orders / requests", f"{sum(r['n'] for r in lines):,}"),
                 ("Value (MRP)", _m(sum(r["v"] for r in lines))), ("Late batches", f"{sum(r['late'] for r in lines)}", True)]
        parts = [lines[i:i + LIST_ROWS] for i in range(0, len(lines), LIST_ROWS)]
        # a store carried over onto the next card is named again at its top
        for part in parts[1:]:
            if part and not part[0]["vals"][0]:
                prev = next(r["vals"][0] for r in reversed(lines[:lines.index(part[0])]) if r["vals"][0])
                part[0] = dict(part[0], vals=[f"{prev} (contd.)"] + part[0]["vals"][1:])
        for k, part in enumerate(parts, 1):
            out.append(HC.card("Chase list · " + region, f"To chase — {region}" + (f" ({k} of {len(parts)})" if len(parts) > 1 else ""),
                               _when(asof), tiles if k == 1 else [], HC.grid(cols, part, dense=True),
                               "One line per store and batch (same day raised, same due date) · online order numbers are "
                               "Browntape's (IN-…) · value = MRP of the pieces not packed · red = late", WIDTH))
    return out


# ---------------------------------------------------------------- ★ 14 Dec 2026: overdue returns (Manav: "build 1 tonight")
# Returns to VFL (NONGR non-moving / DEFGR defective) were not in this report at all; past-due transfers were counted
# but not split into "still here — send it" and "not here any more — ask VFL to close the request". The split uses the
# store's own stock list (Stock_Items); a store that does not send it yet shows "–", never a guess.
def past_due(inp, code, asof):
    """Not-packed lines of one store, past their due date, each with how many of its pieces are still in the store's
    stock (stock shared out oldest due date first, so one piece is never counted for two requests). in_pcs is None
    when the store sends no stock list."""
    asof = pd.Timestamp(asof).date()
    ln = inp.get("lines")
    if ln is None or ln.empty:
        return pd.DataFrame()
    ln = ln[(ln["code"] == code) & (ln["date"] <= asof)].sort_values(["due", "date", "order"]).copy()
    stock = (inp.get("stock") or {}).get(code)
    left = dict(stock) if stock is not None else None
    ins = []
    for b, q in zip(ln["barcode"], ln["pcs"]):
        if left is None:
            ins.append(None)
            continue
        k = min(q, max(left.get(b, 0), 0))
        left[b] = left.get(b, 0) - k
        ins.append(k)
    return ln.assign(in_pcs=ins, late=[(asof - d).days for d in ln["due"]])


def ret_figs(inp, code, asof):
    ln = past_due(inp, code, asof)
    r = ln[ln["kind"] == "ret"] if not ln.empty else ln
    if r.empty:
        return None
    v = r["pcs"] * r["rsp"]
    late = r["late"]
    return {"req": r["order"].nunique(), "pcs": float(r["pcs"].sum()), "val": float(v.sum()),
            "soon": float(r.loc[(late <= 0) & (late > -7), "pcs"].sum()),
            "l30": float(r.loc[(late > 0) & (late <= 30), "pcs"].sum()), "lold": float(r.loc[late > 30, "pcs"].sum()),
            "lv": float(v[late > 0].sum())}


def card_returns(inp, asof, stores):
    import house_card as HC

    def vals(f, name):
        return ([name, _z(f.get("req")), _z(f.get("pcs")), _m(f.get("val")), _z(f.get("soon")), _z(f.get("l30")),
                 _z(f.get("lold")), _m(f.get("lv"))], {5, 6, 7} if f.get("lv") else set())
    rows, o = _banded(stores, lambda c: ret_figs(inp, c, asof), vals)
    rows = [dict(r, red={i for i in r.get("red", set()) if r["vals"][i] != D}) for r in rows]
    cols = [("Store", "l"), ("Requests open", "r"), ("Pieces open", "r"), ("Value (MRP)", "r"), ("Due in 7 days", "r"),
            ("Past due 1–30 days", "r"), ("Past due over 30 days", "r"), ("Past-due value (MRP)", "r")]
    tiles = [("Requests open", _z(o.get("req"))), ("Pieces open", _z(o.get("pcs"))), ("Value (MRP)", _m(o.get("val"))),
             ("Past-due value", _m(o.get("lv")), True)]
    return HC.card("Returns to VFL", "Returns to VFL — what is open", _when(asof), tiles, HC.grid(cols, rows, dense=True),
                   "VFL's requests to send stock back (non-moving NONGR and defective DEFGR), pieces not yet packed · due = "
                   "the request's own due date (~30 days) · value = MRP of the pieces not packed · red = past due", WIDTH)


def due_figs(inp, code, asof):
    ln = past_due(inp, code, asof)
    ln = ln[ln["late"] > 0] if not ln.empty else ln
    if ln.empty:
        return None
    v = ln["pcs"] * ln["rsp"]
    has = ln["in_pcs"].notna().all()
    f = {"tp": float(ln.loc[ln["kind"] == "stf", "pcs"].sum()), "rp": float(ln.loc[ln["kind"] == "ret", "pcs"].sum()),
         "v": float(v.sum()), "has": 1 if has else 0}
    if has:
        i = ln["in_pcs"].astype(float)
        f.update(ip=float(i.sum()), iv=float((i * ln["rsp"]).sum()), op=float((ln["pcs"] - i).sum()),
                 ov=float(((ln["pcs"] - i) * ln["rsp"]).sum()))
    return f


def card_due(inp, asof, stores):
    import house_card as HC

    def vals(f, name):
        h = f.get("has")
        return ([name, _z(f.get("tp")), _z(f.get("rp")), _m(f.get("v")),
                 _z(f.get("ip")) if h else D, _m(f.get("iv")) if h else D,
                 _z(f.get("op")) if h else D, _m(f.get("ov")) if h else D], {4, 5} if h and f.get("ip") else set())
    rows, o = _banded(stores, lambda c: due_figs(inp, c, asof), vals)
    n = sum(1 for c, _, _ in stores if (inp.get("stock") or {}).get(c) is not None)
    cols = [("Store", "l"), ("Transfers past due (pcs)", "r"), ("Returns past due (pcs)", "r"), ("Past-due value (MRP)", "r"),
            ("Still in store — send now (pcs)", "r"), ("Send now value", "r"),
            ("Not in store — ask VFL to close (pcs)", "r"), ("Close value", "r")]
    tiles = [("Past-due pieces", _z((o.get("tp") or 0) + (o.get("rp") or 0))), ("Past-due value", _m(o.get("v"))),
             ("Send now value", _m(o.get("iv")), True), ("Ask VFL to close", _m(o.get("ov")))]
    return HC.card("Past due · send or close", "Past due — is the stock still here?", _when(asof), tiles,
                   HC.grid(cols, rows, dense=True),
                   f"Transfers (STF) and returns to VFL past their due date, pieces not packed · still in store = the piece is in "
                   f"the store's own stock list today, so it can be sent · not in store = sold or moved, the request can never be "
                   f"met — ask VFL to close it · '–' = the store does not send its stock list yet ({n} of {len(stores)} do); "
                   f"so the send/close columns total only those stores · red = stock waiting to be sent", WIDTH)


def cards_ret_chase(inp, asof, stores):
    import house_card as HC
    asof = pd.Timestamp(asof).date()
    out = []
    cols = [("Store", "L"), ("Why", "L"), ("Raised", "c"), ("Due", "c"), ("Pieces open", "r"), ("Value (MRP)", "r"),
            ("Still in store (pcs)", "r"), ("Request", "L"), ("Status", "L")]
    for region in REGIONS:
        lines = []
        for code, name, reg in stores:
            if reg != region:
                continue
            ln = past_due(inp, code, asof)
            ln = ln[(ln["kind"] == "ret") & (ln["late"] > -7)] if not ln.empty else ln
            if ln.empty:
                continue
            g = (ln.assign(v=ln["pcs"] * ln["rsp"]).groupby(["order", "why", "date", "due"], as_index=False)
                   .agg(pcs=("pcs", "sum"), v=("v", "sum"), late=("late", "max"),
                        ins=("in_pcs", lambda x: None if x.isna().any() else float(x.sum())))
                   .sort_values(["late", "date"], ascending=[False, True]))
            first = True
            for _, r in g.iterrows():
                late = r["late"] > 0
                lines.append({"kind": "store", "red": {8} if late else set(), "late": late, "n": r["pcs"], "v": r["v"],
                              "vals": [name if first else "", r["why"], f"{r['date']:%d %b}", f"{r['due']:%d %b}",
                                       _z(r["pcs"]), _m(r["v"]), D if r["ins"] is None else _z(r["ins"]), r["order"],
                                       (f"{int(r['late'])} day{'s' if r['late'] != 1 else ''} late" if late else
                                        ("due today" if r["late"] == 0 else f"due in {int(-r['late'])} day{'s' if r['late'] != -1 else ''}"))]})
                first = False
        if not lines:
            continue
        tiles = [("Requests", f"{len(lines)}"), ("Pieces open", _z(sum(r["n"] for r in lines))),
                 ("Value (MRP)", _m(sum(r["v"] for r in lines))), ("Late requests", f"{sum(r['late'] for r in lines)}", True)]
        # spread evenly over the pages a region needs (31 rows = 16 + 15, never 30 + a lone row)
        size = -(-len(lines) // -(-len(lines) // LIST_ROWS))
        parts = [lines[i:i + size] for i in range(0, len(lines), size)]
        for part in parts[1:]:
            if part and not part[0]["vals"][0]:
                prev = next(r["vals"][0] for r in reversed(lines[:lines.index(part[0])]) if r["vals"][0])
                part[0] = dict(part[0], vals=[f"{prev} (contd.)"] + part[0]["vals"][1:])
        for k, part in enumerate(parts, 1):
            out.append(HC.card("Returns to VFL · " + region, f"Returns to chase — {region}" + (f" ({k} of {len(parts)})" if len(parts) > 1 else ""),
                               _when(asof), tiles if k == 1 else [], HC.grid(cols, part, dense=True),
                               "Every return-to-VFL request past due or due within 7 days, oldest first · value = MRP of the "
                               "pieces not packed · still in store = pieces in the store's stock list today ('–' = no list "
                               "yet) · red = late", WIDTH))
    return out


# ---------------------------------------------------------------- ★ 23 Dec 2026: TRANSFER CHECK (back office via Manav:
# "dont make a new pdf for this, rather can we add this to the VFL report we already send in the morning") — how much of
# what VFL asked was sent, for Browntape orders (BT), VFL store transfers (STRF) and returns to VFL (VFL GRT), by the
# day raised; then every line raised in the last 7 days still pending and still in date (expired = dropped, #150/#152).
TC_KINDS = (("bt", "BT"), ("stf", "STRF"), ("ret", "VFL GRT"))


def tc_figs(inp, code, asof, days):
    a = inp.get("asked")
    if a is None or a.empty:
        return None
    w = a[(a["code"] == code) & (a["date"] > asof - dt.timedelta(days=days)) & (a["date"] <= asof)]
    if w.empty:
        return None
    f = {}
    for k, _ in TC_KINDS:
        x = w[w["kind"] == k]
        f[k + "a"], f[k + "d"] = float(x["asked"].sum()), float(x["done"].sum())
    return f


def _tc_pct(f, k, total=False):
    a, d = f.get(k + "a") or 0, f.get(k + "d") or 0
    if not a:
        return "none raised" if total else D
    return _pct(d, a)


def card_transfer_check(inp, asof, stores, days):
    import house_card as HC
    asof = pd.Timestamp(asof).date()

    def vals(f, name):
        tot = name.endswith("TOTAL")
        v = [name]
        for k, _ in TC_KINDS:
            v += [_z(f.get(k + "a")), _z(f.get(k + "d")), _tc_pct(f, k, tot)]
        return v, set()
    rows, o = _banded(stores, lambda c: tc_figs(inp, c, asof, days), vals)
    cols = [("Store", "l")]
    for _, lab in TC_KINDS:
        cols += [(f"{lab} asked (pcs)", "r"), (f"{lab} sent (pcs)", "r"), (f"{lab} sent %", "r")]
    tiles = [(f"{lab} sent", _tc_pct(o, k, True), False) for k, lab in TC_KINDS]
    a0 = asof - dt.timedelta(days=days - 1)
    return HC.card("Transfer check", f"Transfer check — last {days} days", _when(asof), tiles,
                   HC.grid(cols, rows, dense=True),
                   f"What VFL asked each store to send, raised {a0:%d %b}–{asof:%d %b}, in pieces · BT = Browntape online "
                   f"orders · STRF = VFL store transfers (STFGR) · VFL GRT = returns to VFL (NONGR non-moving, DEFGR "
                   f"defective) · sent = the greater of packed and transferred · % = pieces sent ÷ pieces asked on each "
                   f"row (totals from the summed pieces, never an average of store %) · '–' = nothing raised at the store "
                   f"· 'none raised' = VFL raised none in the window", WIDTH)


def cards_pendency(inp, asof, stores, days=7):
    import house_card as HC
    asof = pd.Timestamp(asof).date()
    a = inp.get("asked")
    lab = dict(TC_KINDS)
    cols = [("Store", "L"), ("Kind", "L"), ("Request", "L"), ("Piece", "L"), ("Pieces pending", "r"), ("Raised", "c"),
            ("Due", "c"), ("Days left", "r")]
    lines = []
    for region in REGIONS:
        for code, name, reg in stores:
            if reg != region or a is None or a.empty:
                continue
            w = a[(a["code"] == code) & (a["date"] > asof - dt.timedelta(days=days)) & (a["date"] <= asof) & (a["left"] > 0)]
            w = w[w["due"].isna() | (w["due"] >= asof)]          # past its due date = expired, dropped (#150/#152)
            first = True
            for _, r in w.sort_values(["due", "date", "order"], na_position="last").iterrows():
                left = None if pd.isna(r["due"]) else (r["due"] - asof).days
                lines.append({"kind": "store", "red": {7} if left == 0 else set(), "n": r["left"],
                              "vals": [name if first else "", lab[r["kind"]], r["ref"], r["item"] or D, _z(r["left"]),
                                       f"{r['date']:%d %b}", D if left is None else f"{r['due']:%d %b}",
                                       D if left is None else ("due today" if left == 0 else f"{left}")]})
                first = False
    tiles = [("Lines pending", f"{len(lines)}"), ("Pieces pending", _z(sum(r["n"] for r in lines)))]
    note = (f"Every line raised in the last {days} days ({asof - dt.timedelta(days=days - 1):%d %b}–{asof:%d %b}) not yet "
            "sent and still in date, to follow up with the store · a line past its due date has expired and is not "
            "listed · red = due today")
    if not lines:
        return [HC.card("Transfer check", f"Last {days} days pendency", _when(asof), tiles,
                        HC.grid(cols, [{"kind": "grand", "vals": ["NOTHING PENDING"] + [""] * 7}], dense=True), note, WIDTH)]
    size = -(-len(lines) // -(-len(lines) // LIST_ROWS))
    parts = [lines[i:i + size] for i in range(0, len(lines), size)]
    out = []
    for k, part in enumerate(parts, 1):
        if k > 1 and not part[0]["vals"][0]:
            prev = next(r["vals"][0] for r in reversed(lines[:lines.index(part[0])]) if r["vals"][0])
            part[0] = dict(part[0], vals=[f"{prev} (contd.)"] + part[0]["vals"][1:])
        out.append(HC.card("Transfer check", f"Last {days} days pendency" + (f" ({k} of {len(parts)})" if len(parts) > 1 else ""),
                           _when(asof), tiles if k == 1 else [], HC.grid(cols, part, dense=True), note, WIDTH))
    return out


# ---------------------------------------------------------------- ★ 1 Jan 2027: SANSAR BACK-OFFICE LIST (Manav via Merch:
# "these go to Arun, not back to the store") — a piece a store listed in SANSAR 21+ days ago that VFL has not accepted
# and is still in the store. Merch's stock_tasks_<day>.json: stores[code]["sansar_backoffice"] = [{piece, bar, days, n,
# why, listed_on, waited}]. Arun only (VFL 14 is directors/Arun); stores never see it. One summary card by store, then
# every piece in an Excel sheet (report law: every row; ~1,000 new lines a day would be ~190 cards), oldest listed first.
def _sb_rows(stock, code):
    st = ((stock or {}).get("stores") or {}).get(str(code)) or {}
    return st.get("sansar_backoffice") or []


def cards_sansar_backoffice(stock, asof, stores):
    import house_card as HC
    asof = pd.Timestamp(asof).date()
    if not stock:
        return []

    def fig(code):
        r = _sb_rows(stock, code)
        if not r:
            return None
        w = [x.get("waited") for x in r if isinstance(x.get("waited"), (int, float))]
        lo = sorted(str(x.get("listed_on")) for x in r if x.get("listed_on"))
        return {"lines": len(r), "pcs": float(sum(float(x.get("n") or 0) for x in r)),
                "oldest": lo[0] if lo else None, "wait": max(w) if w else None}

    def vals(f, name):
        old = f.get("oldest")
        return [name, _z(f.get("lines")), _z(f.get("pcs")), pd.Timestamp(old).strftime("%d %b") if old else D,
                D if f.get("wait") is None else f"{int(f['wait'])} days"], set()

    def add(o, f):
        o["lines"] = (o.get("lines") or 0) + f["lines"]
        o["pcs"] = (o.get("pcs") or 0) + f["pcs"]
        if f.get("oldest") and (not o.get("oldest") or f["oldest"] < o["oldest"]):
            o["oldest"] = f["oldest"]
        if f.get("wait") is not None:
            o["wait"] = max(o.get("wait") or 0, f["wait"])

    rows, overall = [], {}
    for region in REGIONS:
        lines, sub = [], {}
        for code, name, reg in stores:
            if reg != region:
                continue
            f = fig(code)
            if f is None:
                continue
            lines.append({"kind": "store", "vals": vals(f, name)[0], "red": set()})
            add(sub, f)
        if lines:
            rows += [{"kind": "band", "vals": [region.upper()]}] + lines + [{"kind": "sub", "vals": vals(sub, f"{region.upper()} TOTAL")[0]}]
            add(overall, sub)
    note = ("Pieces a store listed in SANSAR for VFL 21 or more days ago that VFL has not accepted, still in the store. "
            "They no longer come back on the store's list: please take them up with VFL · every piece is in the "
            "Excel sheet sent to Arun with this report, oldest listed first · back office only; stores do not see this")
    cols = [("Store", "l"), ("Lines", "r"), ("Pieces", "r"), ("Oldest listed", "c"), ("Longest wait", "r")]
    if not rows:
        return [HC.card("SANSAR back office", "SANSAR: not accepted by VFL after 21 days", _when(asof),
                        [("Pieces", "0")], HC.grid(cols, [{"kind": "grand", "vals": ["NOTHING WAITING", "", "", "", ""]}],
                                                    dense=True), note, WIDTH)]
    rows.append({"kind": "grand", "vals": vals(overall, "OVERALL TOTAL")[0]})
    tiles = [("Pieces", _z(overall.get("pcs"))), ("Stores", f"{sum(1 for r in rows if r['kind'] == 'store')}"),
             ("Longest wait", D if overall.get("wait") is None else f"{int(overall['wait'])} days")]
    out = [HC.card("SANSAR back office", "SANSAR: not accepted by VFL after 21 days", _when(asof), tiles,
                   HC.grid(cols, rows, dense=True), note, WIDTH)]
    return out


def sansar_backoffice_xlsx(stock, asof, stores):
    """(file name, xlsx bytes) or None when nothing is waiting: every piece, oldest listed first, then store."""
    import io
    asof = pd.Timestamp(asof).date()
    rows = []
    for code, name, reg in stores:
        for x in _sb_rows(stock, code):
            rows.append({"Listed on": pd.Timestamp(x["listed_on"]).date() if x.get("listed_on") else None,
                         "Waited (days)": x.get("waited"), "Region": reg, "Store": name, "Store code": code,
                         "Piece (design · colour · size)": x.get("piece") or "", "Barcode": str(x.get("bar") or ""),
                         "Days in store": str(x.get("days") or ""), "Pcs": float(x.get("n") or 0), "Why listed": x.get("why") or ""})
    if not rows:
        return None
    df = pd.DataFrame(rows)
    df = df.sort_values(["Listed on", "Region", "Store", "Piece (design · colour · size)"], na_position="last",
                        key=lambda c: c.map(lambda v: REGIONS.index(v) if v in REGIONS else 9) if c.name == "Region" else c)
    df.insert(0, "#", range(1, len(df) + 1))
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, index=False, sheet_name="Waiting for VFL", startrow=1)
        ws = w.sheets["Waiting for VFL"]
        ws["A1"] = (f"SANSAR: not accepted by VFL after 21 days · as of {asof:%d %b %Y} · {len(df):,} lines, "
                    f"{int(df['Pcs'].sum()):,} pcs · oldest listed first · for Arun only")
        ws.freeze_panes = "A3"
        for col, width in zip("ABCDEFGHIJK", (7, 12, 8, 10, 22, 7, 36, 16, 10, 6, 22)):
            ws.column_dimensions[col].width = width
        ws.auto_filter.ref = f"A2:K{len(df) + 2}"
    return f"SANSAR BACK OFFICE {asof:%d %b %Y}".upper() + ".xlsx", buf.getvalue()


def build_cards(inp, asof, stock=None):
    asof = pd.Timestamp(asof).date()
    stores = _stores(inp)
    return ([card_follow(inp, asof, stores), card_due(inp, asof, stores), card_returns(inp, asof, stores),
             card_orders(inp, asof, stores, "bt"), card_orders(inp, asof, stores, "stf"),
             card_grt(inp, asof, stores)] + cards_chase(inp, asof, stores) + cards_ret_chase(inp, asof, stores)
            # ★ 23 Dec 2026 (back office's transfer check, inside VFL 14 — no new PDF)
            + [card_transfer_check(inp, asof, stores, 7), card_transfer_check(inp, asof, stores, 30)]
            + cards_pendency(inp, asof, stores, 7)
            # ★ 2 Jan 2027 (Merch #308): Arun's SANSAR back-office card, only on a day something is waiting
            + (cards_sansar_backoffice(stock, asof, stores) if any(_sb_rows(stock, c) for c, _n, _r in stores) else []))


def build_pdf(inp, asof, basis_label: str = "", stock=None) -> tuple[str, bytes]:
    import house_card as HC
    asof = pd.Timestamp(asof).date()
    return (f"VFL ONLINE ORDERS TRANSFERS STOCK OUT {asof:%d %b %Y}.pdf".upper(), HC.pdf(build_cards(inp, asof, stock), WIDTH))


if __name__ == "__main__":
    import loader as L
    os.chdir(HERE)
    df = L.load_data(pf=None)
    asof = L.as_of(df)
    name, pdf = build_pdf(FL.inputs(), asof)
    out = sys.argv[1] if len(sys.argv) > 1 else name
    open(out, "wb").write(pdf)
    print("wrote", out)
