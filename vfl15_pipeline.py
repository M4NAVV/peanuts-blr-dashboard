"""VFL 15 v2 · moves between OUR stores as a pipeline (Manav #51–#54, 19 Dec 2026): the daily email (Manav → ho@) →
GRT raised (VFL's transfer advice seen next morning) → received (goods-in at the new store, by barcode) → did it sell.
Directors' pack; drawn at WhatsApp size (1080 wide, each part ≤ 1600 tall). Data: peanuts-data rm_transfers
(ops.transfer_pipeline). Returns to VFL and VFL's own transfers are unchanged (stock_cards.card_dead)."""
from __future__ import annotations

import pandas as pd

import store_flows_report as SR

W, ROUTES_PER = 1080, 22
D = SR.D


def _L(v):
    """All money in lakhs (Manav #57)."""
    v = float(v or 0)
    return D if not v else f"{v / 1e5:,.2f} L"


def _n(v):
    return SR._z(float(v or 0))


def card_pipeline(d):
    import house_card as HC
    stores = [(int(s), n, r) for s, n, r in d["stores"]]
    fig = {int(k): v for k, v in d["fig"].items()}

    def f(code):
        x = fig.get(code) or {}
        return {k: float(x.get(k) or 0) for k in ("queued", "email", "grt", "recv", "stuck")}

    def vals(x, name):
        days = (fig.get(next((s for s, n, _ in stores if n == name), -1)) or {}).get("days")
        return [name, _n(x.get("queued")), _n(x.get("email")), _n(x.get("grt")), _n(x.get("recv")),
                D if days is None else f"{days:g}", _n(x.get("stuck"))], ({6} if x.get("stuck") else set())
    rows, o = SR._banded(stores, f, vals)
    cols = [("Sending store", "l"), ("Queued", "r"), ("In today's email", "r"), ("GRT raised", "r"), ("Received, 30 days", "r"),
            ("Typical days to GRT", "r"), ("Stuck 3+ days", "r")]
    dr = d["drain"]
    tiles = [("Queued (pcs)", _n(o.get("queued"))), ("In today's email", _n(o.get("email"))), ("GRT raised", _n(o.get("grt"))),
             ("Stuck 3+ days", _n(o.get("stuck")), bool(o.get("stuck")))]
    return HC.card("VFL 15 · Transfers between our stores", "Where every move stands", SR._when(d["day"]), tiles,
                   HC.grid(cols, rows, dense=True),
                   f"Pieces, by the store sending them · queued = waiting for a later email (each store is sent at most 50 pieces a "
                   f"day, fast sellers first, then the oldest dead stock) · backlog clears in about {dr.get('South', 0)} days in the "
                   f"South and {dr.get('East & NE', 0)} in East &amp; NE at 50 a day · the email goes every morning from Manav to "
                   "ho@, who asks VFL for the GRTs · GRT raised = VFL's transfer request seen in the next morning's data · "
                   "received = the piece in the new store's goods-in · pick-up is not visible in our data · red = waiting "
                   "more than 3 days for a GRT", W)


def cards_routes(d):
    """Today's email grouped by SENDING store (Manav #57): pieces, value, and where they go — the full piece list is the
    Excel attached to the email."""
    import collections
    import house_card as HC
    stores = [(int(s), n, r) for s, n, r in d["stores"]]
    by = collections.defaultdict(lambda: {"pcs": 0.0, "val": 0.0, "to": collections.Counter()})
    names = {n: c for c, n, _ in stores}
    for _, a, b, p, v in d["routes"]:
        x = by[names.get(a)]
        x["pcs"] += p; x["val"] += v; x["to"][b] += p
    tops = {}

    def fig(code):
        if code not in by:
            return None
        tops[code] = ", ".join(f"{k} {int(v)}" for k, v in by[code]["to"].most_common(3))
        return {"pcs": by[code]["pcs"], "val": by[code]["val"], "code": code}

    def vals(f, name):
        return [name, _n(f.get("pcs")), _L(f.get("val")), tops.get(f.get("code"), "") if "code" in f else ""], set()

    def add(f):
        return f
    rows, o = SR._banded(stores, fig, vals)
    cols = [("Sending store", "l"), ("Pieces", "r"), ("Value (MRP)", "r"), ("Most to (pieces)", "l")]
    tiles = [("Pieces in the email", _n(o.get("pcs"))), ("Value (MRP)", _L(o.get("val"))), ("Sending stores", f"{len(by)}")]
    two_way = {(a, b) for _, a, b, _, _ in d["routes"]} & {(b, a) for _, a, b, _, _ in d["routes"]}
    note2 = (" · two-way moves between neighbouring stores are different designs: each goes where it has been selling"
             if two_way else "")
    by_store = HC.card("VFL 15 · Today's transfers email", "Who sends what, where (1/2)", SR._when(d["day"]), tiles,
                       HC.grid(cols, rows, dense=True),
                       "This morning's email (Manav → ho@), by the store sending · value at MRP · most to = the 3 stores "
                       "taking the most pieces · the full piece list is the Excel attached to the email" + note2, W)
    top = sorted(d["routes"], key=lambda r: -r[4])[:15]
    rrows = [{"kind": "store", "red": set(), "vals": [f"{a} → {b}", _n(p), _L(v)]} for _, a, b, p, v in top]
    tp, tv = sum(r[3] for r in top), sum(r[4] for r in top)
    rrows.append({"kind": "sub", "vals": ["TOP 15 ROUTES TOTAL", _n(tp), _L(tv)]})
    rrows.append({"kind": "grand", "vals": ["OVERALL TOTAL (all routes)", _n(o.get("pcs")), _L(o.get("val"))]})
    routes = HC.card("VFL 15 · Today's transfers email", "The 15 biggest routes (2/2)", SR._when(d["day"]),
                     [("Routes in the email", f"{len(d['routes'])}"), ("Top 15: share of value", f"{tv / (o.get('val') or 1):.0%}")],
                     HC.grid([("Route (from → to)", "L"), ("Pieces", "r"), ("Value (MRP)", "r")], rrows, dense=True),
                     "The 15 routes carrying the most value in this morning's email · the rest are in the Excel" + note2, W)
    return [by_store, routes]


def card_payoff(d):
    import house_card as HC
    p = d["payoff"]
    first = pd.Timestamp(d["first_email"])
    if not p.get("recv"):
        body = HC.grid([("", "l"), ("", "l")], [
            {"kind": "store", "red": set(), "vals": ["Pieces received (last 30 days)", "none yet"]},
            {"kind": "store", "red": set(), "vals": ["Sold at the new store within 30 days", "first read once pieces arrive"]},
            {"kind": "store", "red": set(), "vals": ["First email", f"{first:%a %d %b}"]},
            {"kind": "store", "red": set(), "vals": ["First pieces expected in", f"about {first + pd.Timedelta(days=4):%d %b} (≈3 days to GRT + travel)"]},
            {"kind": "store", "red": set(), "vals": ["First full 30-day read", f"{first + pd.Timedelta(days=34):%d %b}"]}])
        tiles = [("Received, 30 days", D), ("Sold within 30 days", D), ("Sold value (MRP)", D)]
    else:
        body = ""
        tiles = [("Received, 30 days", _n(p["recv"])), ("Sold within 30 days", _n(p["sold"])), ("Sold value (MRP)", _L(p["sold_val"]))]
    return HC.card("VFL 15 · Did the moves pay off", "Pieces that arrived, and sold", SR._when(d["day"]), tiles, body,
                   "Received = pieces that reached the new store in the last 30 days (goods-in, by barcode) · sold = of those, "
                   "the ones billed at the new store within 30 days of arriving · value at MRP", W)


def card_stuck(d):
    import house_card as HC
    rows = [{"kind": "store", "red": {4} if r[4] > 3 else set(), "vals": [r[0], r[1], r[2], f"{pd.Timestamp(r[3]):%d %b}", f"{r[4]}"]}
            for r in d["stuck"]] or [{"kind": "store", "red": set(), "vals": ["none yet", "", "", "", ""]}]
    return HC.card("VFL 15 · Waiting longest", "Moves with no GRT yet — whom to chase", SR._when(d["day"]),
                   [("Stuck 3+ days (pcs)", _n(sum(1 for r in d["stuck"])), bool(d["stuck"]))],
                   HC.grid([("From", "L"), ("To", "L"), ("Barcode", "L"), ("Emailed", "r"), ("Days", "r")], rows, dense=True),
                   "The 15 moves waiting longest since their email with no GRT seen · chase ho@ / back office · red = more than 3 days", W)


def card_payoff_stuck(d):
    """Did it pay off + waiting longest, one part (Manav #57: 3–4 parts in all)."""
    import re
    a, b = card_payoff(d), card_stuck(d)
    body_b = re.search(r"<div class=body>(.*?)</div>\s*<div class=ft>", b, re.S).group(1)
    head = "<div style='margin:28px 0 10px;font-weight:700;font-size:26px'>Waiting longest — moves with no GRT yet (whom to chase)</div>"
    return a.replace("<div class=ft>", f"<div class=body>{head}{body_b}</div><div class=ft>", 1).replace(
        "value at MRP</div>", "value at MRP · waiting longest = the 15 moves longest since their email with no GRT seen; red = more than 3 days</div>", 1)


def cards(d):
    return [card_pipeline(d)] + cards_routes(d) + [card_payoff_stuck(d)]
