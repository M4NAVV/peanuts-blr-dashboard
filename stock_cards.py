"""VFL 15 · Dead stock + transfers — the back-office cards in the directors' morning pack (T12/T34). House look
(house_card), REPORT LAWS. Data comes in ready-made from the data platform (peanuts-data stock_reports.py: dead_stock,
transfers, coverage), so this module draws only.
Manav's rules: dead = no sale of the item (design · colour · size) at that store since it arrived there, 120+ days since
arrival ONLY (17 Dec 2026: "everywhere" — the 60/90 bands are gone), valued at MRP; transfers = same city, to a store that
sold the same design (any size) in the last 30 days and holds none in that size. VFL stores only (17 Dec 12:05).
Managers' piece lists live in their own pack (stock_actions_pages), so this report carries the store totals only."""
from __future__ import annotations

import collections

import pandas as pd

import store_flows_report as SR

D, WIDTH, LIST_ROWS = SR.D, SR.WIDTH, 30
DEAD_DAYS = 120


def _f(v):
    return float(v or 0)


def _pct(a, b):
    return f"{100 * a / b:.1f}%" if b else D


def card_dead(dead, coverage, asof):
    import house_card as HC
    by = collections.defaultdict(lambda: collections.defaultdict(float))
    for r in dead:
        f = by[r["store_code"]]
        f["pcs"] += _f(r["qty"])
        f["val"] += _f(r["value"])
    cov = {c["store_code"]: c for c in coverage}
    stores = [(c["store_code"], c["store"], c["region"]) for c in coverage]
    have = {k for k, c in cov.items() if c["with_dates"]}

    # a store that sends no arrival dates shows "–" in EVERY column, its stock too, so each column adds up to its total
    # and every figure covers the same stores (law 9; his 17 Dec review of #13: the stock column did not add up)
    def fig(code):
        c = cov[code]
        if code not in have:
            return {"has": 0}
        return {**by.get(code, {}), "has": 1, "stock": _f(c["pcs"]), "sval": _f(c["value"])}

    def vals(f, name):
        if not f.get("has"):
            return [name, D, D, D, D, D, D], set()
        return ([name, SR._z(f.get("stock")), SR._m(f.get("sval")), SR._z(f.get("pcs")), SR._m(f.get("val")),
                 _pct(f.get("pcs", 0), f.get("stock", 0)), _pct(f.get("val", 0), f.get("sval", 0))], set())

    rows, o = SR._banded(stores, fig, vals)
    n = len(have)
    cols = [("Store", "l"), ("Stock (pcs)", "r"), ("Stock value (MRP)", "r"), ("Dead (pcs)", "r"), ("Dead value (MRP)", "r"),
            ("Dead share of pieces", "r"), ("Dead share of value", "r")]
    tiles = [("Dead pieces", SR._z(o.get("pcs"))), ("Dead value (MRP)", SR._m(o.get("val"))),
             ("Share of stock value", _pct(o.get("val", 0), o.get("sval", 0))), ("Stores covered", f"{n} of {len(stores)}")]
    return HC.card("VFL 15 · Dead stock", f"Dead stock — {DEAD_DAYS}+ days, no sale since it arrived", SR._when(asof), tiles,
                   HC.grid(cols, rows, dense=True),
                   f"Dead = an item (design · colour · size) with no sale of it at that store in the {DEAD_DAYS}+ days since "
                   f"it arrived there (the till's own last-received and last-sold dates) · value at MRP · VFL stores only · "
                   f"carry bags left out · '–' = the store does not send arrival dates yet, so none of its "
                   f"figures are shown ({n} of {len(stores)} do; every figure covers those stores only) · stock that came with the 19 Apr 2026 takeover shows that date as its "
                   f"arrival, so its real age is older · a customer return also counts as activity on the till", SR.WIDTH)


def _best(tr):
    """First (best) home per item line, and how many other homes it has."""
    best, more = {}, collections.Counter()
    for r in tr:
        k = (r["a"], r["item_id"])
        if k in best:
            more[k] += 1
        else:
            best[k] = r
    return best, more


def card_transfers(tr, dead, coverage, asof):
    import house_card as HC
    best, _ = _best(tr)
    cov = {c["store_code"]: c for c in coverage}
    stores = [(c["store_code"], c["store"], c["region"]) for c in coverage]
    aged = collections.defaultdict(float)
    for r in dead:
        aged[r["store_code"]] += _f(r["qty"])
    # ★ 18 Dec 2026 (Manav #43): fast-seller moves (kind 5) beside the dead-stock moves (kind 3); old records = kind 3
    by = collections.defaultdict(lambda: {"pcs": 0.0, "fast": 0.0, "val": 0.0, "to": collections.Counter()})
    for (a, _i), r in best.items():
        by[a]["fast" if int(r.get("kind") or 3) == 5 else "pcs"] += _f(r["qty"])
        by[a]["val"] += _f(r["value"])
        by[a]["to"][r["to_store"]] += _f(r["qty"])

    tops = {}

    def fig(code):
        if not cov[code]["with_dates"]:
            return {"has": 0}
        f = by.get(code, {"pcs": 0.0, "fast": 0.0, "val": 0.0, "to": collections.Counter()})
        tops[cov[code]["store"]] = ", ".join(f"{k} {int(v)}" for k, v in f["to"].most_common(3))   # text: kept out of the sums
        return {"has": 1, "aged": aged.get(code, 0.0), "pcs": f["pcs"], "fast": f["fast"], "val": f["val"]}

    def vals(f, name):
        if not f.get("has"):
            return [name, D, D, D, D, D, D], set()
        return [name, SR._z(f.get("aged")), SR._z(f.get("pcs")), SR._z(f.get("fast")), SR._m(f.get("val")),
                _pct(f.get("pcs", 0), f.get("aged", 0)), tops.get(name) or D], set()
    rows, o = SR._banded(stores, fig, vals)
    rows = [dict(r, vals=r["vals"][:6] + [D]) if r["kind"] in ("sub", "grand") else r for r in rows]
    cols = [("Store", "l"), ("Dead (pcs)", "r"), ("Dead stock with a better home (pcs)", "r"), ("Fast sellers to move (pcs)", "r"),
            ("Value of both (MRP)", "r"), ("Share of dead", "r"), ("Most to (both kinds)", "L")]
    tiles = [("Dead-stock pieces to move", SR._z(o.get("pcs"))), ("Fast sellers to move", SR._z(o.get("fast"))),
             ("Value of both (MRP)", SR._m(o.get("val"))), ("Share of dead stock", _pct(o.get("pcs", 0), o.get("aged", 0)))]
    return HC.card("VFL 15 · Transfers", "Moves to a better home in the same city", SR._when(asof), tiles,
                   HC.grid(cols, rows, dense=True),
                   f"Dead = {DEAD_DAYS}+ days with no sale since it arrived · a better home = another of our VFL stores in the same city "
                   "that sold 2+ of the same design (any size) in the last 30 days and holds none of it in that size · pieces VFL "
                   "has asked back are left out (they go to VFL first) · the same rule as the managers' daily list · each piece "
                   "counted once, at its best home (the store that sold most of the design) · fast sellers = a piece a store "
                   "in the city sold 2+ of in 30 days and has none of, from a store with one to spare (all that qualify; the "
                   "daily lists take up to 20 a day per receiving store) · '–' = the store does not send "
                   "arrival dates yet · the piece lists are in each manager's own pack (stock actions)", SR.WIDTH)


def cards_transfer_list(tr, asof, rows_per=LIST_ROWS):
    import house_card as HC
    best, more = _best(tr)
    by = collections.defaultdict(list)
    for k, r in best.items():
        by[r["from_store"]].append((k, r))
    out = []
    cols = [("Piece (design · colour · size)", "L"), ("Days since arrival", "r"), ("Pcs", "r"), ("Value (MRP)", "r"),
            ("Send to", "L"), ("Sold there, 30 days (design pcs)", "r"), ("Other homes", "r")]
    for store in sorted(by):
        lines = sorted(by[store], key=lambda kr: (-int(kr[1]["days"]), kr[1]["to_store"], kr[1]["design"]))
        pages = [lines[i:i + rows_per] for i in range(0, len(lines), rows_per)]
        for n, pg in enumerate(pages, 1):
            rows = []
            for k, r in pg:
                piece = " · ".join(x for x in (r["design"], str(r["colour"] or "").split("-", 1)[-1].strip().title(), r["size"]) if x)
                rows.append({"kind": "store", "red": set(), "vals": [piece, f"{int(r['days'])}", SR._z(_f(r["qty"])), SR._m(_f(r["value"])),
                                                                      r["to_store"], SR._z(_f(r["b_sold_design"])), SR._z(more[k])]})
            tot = sum(_f(r["qty"]) for _, r in lines)
            out.append(HC.card("Transfers", f"{store} — pieces to send ({n}/{len(pages)})", SR._when(asof),
                               [("Pieces to send", SR._z(tot)), ("Value (MRP)", SR._m(sum(_f(r['value']) for _, r in lines)))],
                               HC.grid(cols, rows, dense=True),
                               "Oldest first · send to = the best home (sold most of the design in the last 30 days, holds none "
                               "in that size) · other homes = further stores in the city that also qualify", SR.WIDTH))
    return out


def _a4(im):
    """Pad a card to A4 proportions (white below), so every page of the pack prints as A4 (Manav 17 Dec: 'stick to A4')."""
    from PIL import Image
    h = round(im.width * 842 / 595)
    if im.height >= h:
        return im
    page = Image.new("RGB", (im.width, h), im.getpixel((5, im.height - 5)))
    page.paste(im, (0, 0))
    return page


# ★ 17 Dec 2026 (Manav 15:50, approved as sampled 16:50 "scorecard looks good"): the WEEKLY scorecard for the fast-seller
# moves and the Monday orders — directors only, never the store pack. Rows come ready-made from the engine
# (stock_actions.export_vfl15 → "scorecard": every kind-5 move and kind-6 order line of the last 6 weeks with its dates).
STOP_RATE, BACKTEST_RATE, BACKTEST_STAYED = 0.35, 0.58, 0.24


def measure(moves, orders, end):
    """Per store: moves listed / left / sitting 3+ days (sender), arrived / days in transit / sold within 14 days / left
    but not arrived 7+ days (receiver); Monday order lines listed / arrived / sold within 14 days of arriving. 'Sold within
    14 days' counts only pieces that arrived 14+ days ago (no early-sale bias)."""
    import datetime as dt

    def d(x):
        return dt.date.fromisoformat(str(x)[:10]) if x else None
    f = collections.defaultdict(collections.Counter)
    for m in moves:
        s, t = f[m["frm"]], f[m["to"]]
        a, sent, arr, sold = d(m["assigned_on"]), d(m.get("sent_on")), d(m.get("arrived_on")), d(m.get("sold_on"))
        s["listed"] += m["pcs"]
        if sent and sent <= end:
            s["left"] += m["pcs"]
        elif (end - a).days >= 3:
            s["sitting"] += m["pcs"]
        if arr and arr <= end and sent:
            t["arrived"] += m["pcs"]
            t["transit_days"] += max((arr - sent).days, 0) * m["pcs"]
            if (end - arr).days >= 14:
                t["due14"] += m["pcs"]
                if sold and (sold - arr).days <= 14:
                    t["sold14"] += m["pcs"]
        elif sent and sent <= end and (end - sent).days > 7:
            t["lost"] += m["pcs"]
    for o in orders:
        t = f[o["store"]]
        t["o_listed"] += 1
        arr, sold = d(o.get("arrived_on")), d(o.get("sold_on"))
        if arr and arr <= end:
            t["o_arrived"] += 1
            if (end - arr).days >= 14:
                t["o_due"] += 1
                if sold and (sold - arr).days <= 14:
                    t["o_sold"] += 1
    return f


def cards_scorecard(sc, coverage, asof):
    import house_card as HC
    end = pd.Timestamp(asof).date()
    f = measure(sc.get("moves") or [], sc.get("orders") or [], end)
    stores = [(c["store_code"], c["store"], c["region"]) for c in coverage]
    n = lambda v: f"{int(v):,}" if v else D

    def pct(a, b):
        return f"{100 * a / b:.0f}%" if b else D

    def mv(x, k):
        red = {6} if x.get("due14") and x.get("sold14", 0) / x["due14"] < STOP_RATE else set()
        return [k, n(x.get("listed")), n(x.get("left")), n(x.get("sitting")), n(x.get("arrived")),
                (f"{x['transit_days'] / x['arrived']:.1f}" if x.get("arrived") else D), pct(x.get("sold14", 0), x.get("due14", 0)),
                n(x.get("lost"))], red

    def od(x, k):
        return [k, n(x.get("o_listed")), n(x.get("o_arrived")), pct(x.get("o_arrived", 0), x.get("o_listed", 0)),
                pct(x.get("o_sold", 0), x.get("o_due", 0))], set()
    r1, o = SR._banded(stores, lambda c: dict(f.get(c, {})), mv)
    r2, oo = SR._banded(stores, lambda c: dict(f.get(c, {})), od)
    g1 = HC.grid([("Store", "l"), ("Moves listed (sending, pcs)", "r"), ("Left the store", "r"), ("Sitting 3+ days", "r"),
                  ("Arrived here (pcs)", "r"), ("Days in transit (avg)", "r"), ("Sold within 14 days", "r"),
                  ("Left, not arrived 7+ days", "r")], r1, dense=True)
    g2 = HC.grid([("Store", "l"), ("Order lines listed", "r"), ("Arrived (goods in)", "r"), ("Share arrived", "r"),
                  ("Sold within 14 days of arriving", "r")], r2, dense=True)
    rate = o.get("sold14", 0) / o["due14"] if o.get("due14") else None
    stop = (f"<div style='font-size:20px;margin:2px 0 8px'><b>Stop rule:</b> after 4 weeks, if moved pieces sell under 35% within "
            f"14 days, we pause the moves and rethink. The backtest said {BACKTEST_RATE:.0%} (and {BACKTEST_STAYED:.0%} if the piece "
            f"had stayed put). This week: <b>{pct(o.get('sold14', 0), o.get('due14', 0))}</b>.</div>")
    note = ("Left the store = the sender's stock list shows it gone · arrived = the receiver's own stock list or goods-in shows "
            "it · sold within 14 days counts only pieces that arrived 14+ days ago · sitting = on the sender's list 3+ days and "
            "not sent · a Monday order line arrived = goods-in shows the piece at that store · VFL stores · red ink = under the "
            "35% stop line · – = nothing yet (the first sold-within-14-days figures come about 2 weeks after release)")
    when = ("Week to", f"{end:%d.%m.%Y}")
    return [HC.card("VFL 15 · Scorecard", "Fast-seller moves — did they work?", when,
                    [("Moved pieces sold within 14 days", pct(o.get("sold14", 0), o.get("due14", 0)), bool(rate is not None and rate < STOP_RATE)),
                     ("Pieces listed", n(o.get("listed"))), ("Arrived", n(o.get("arrived"))),
                     ("Monday order sold within 14 days", pct(oo.get("o_sold", 0), oo.get("o_due", 0)))], stop + g1, note, WIDTH),
            HC.card("VFL 15 · Scorecard", "Monday orders from VFL — did they sell?", when,
                    [("Order lines listed", n(oo.get("o_listed"))), ("Arrived (goods in)", n(oo.get("o_arrived"))),
                     ("Share arrived", pct(oo.get("o_arrived", 0), oo.get("o_listed", 0))),
                     ("Sold within 14 days of arriving", pct(oo.get("o_sold", 0), oo.get("o_due", 0)))], g2, note, WIDTH)]


def scorecard_week(asof):
    """Weekly: the scorecard rides in the Monday pack (the Sunday close); STOCK_MONDAY=1/0 forces it for samples."""
    import os
    v = os.environ.get("STOCK_MONDAY", "").strip()
    if v in ("1", "0"):
        return v == "1"
    return (pd.Timestamp(asof) + pd.Timedelta(days=1)).weekday() == 0


def build_cards(data, asof):
    cards = [card_dead(data["dead"], data["coverage"], asof),
             card_transfers(data["transfers"], data["dead"], data["coverage"], asof)]
    sc = data.get("scorecard")
    if isinstance(sc, dict) and "error" not in sc and (sc.get("moves") or sc.get("orders")) and scorecard_week(asof):
        cards += cards_scorecard(sc, data["coverage"], asof)
    return cards


def build_pdf(data, asof, basis_label: str = "") -> tuple[str, bytes]:
    """data = {"dead", "transfers", "coverage"} (stock_reports.py rows, VFL stores, 120+ days) → (file name, A4 PDF)."""
    import house_card as HC
    cards = build_cards(data, asof)
    p = data.get("pipeline")
    if isinstance(p, dict) and "error" not in p and p.get("stores"):
        # ★ 19 Dec 2026 (Manav #58 "push 58"): moves between our stores go Manav → ho@ → GRT; the 'moves to make' card
        # gives way to the 4-part transfers pipeline, drawn at phone size (1080 wide, each ≤ 1600 tall)
        import vfl15_pipeline as VP
        old = card_transfers(data["transfers"], data["dead"], data["coverage"], asof)
        rest = [c for c in cards if c != old]
        ims = ([_a4(i) for i in HC.images(rest[:1], WIDTH)] + [_a4(i) for i in HC.images(VP.cards(p), VP.W)]
               + _orders_ims(data, asof) + [_a4(i) for i in HC.images(rest[1:], WIDTH)])
        return (f"VFL DEAD STOCK AND TRANSFERS {asof:%d %b %Y}.pdf".upper(), HC.images_pdf(ims))
    ims = [_a4(i) for i in HC.images(cards, WIDTH)]
    k = next((n for n, c in enumerate(cards) if "VFL 15 · Transfers" in c), len(cards) - 1) + 1
    ims = ims[:k] + _orders_ims(data, asof) + ims[k:]
    return (f"VFL DEAD STOCK AND TRANSFERS {asof:%d %b %Y}.pdf".upper(), HC.images_pdf(ims))


def _orders_ims(data, asof):
    """★ 20 Dec 2026 (T81, Chief: under the transfers cards): the customer orders card — nothing before the pilot's file
    exists; a failure to draw it never costs the rest of VFL 15."""
    import house_card as HC
    try:
        import orders_pages as OP
        names = {str(c.get("store_code")): c.get("store") for c in data.get("coverage") or []}
        html = OP.director_card(data.get("orders"), asof, names)
        return [_a4(i) for i in HC.images([html], WIDTH)] if html else []
    except Exception as e:
        print(f"VFL 15: customer orders card not drawn — {type(e).__name__}: {e}")
        return []


def build_from_drive(basis_label: str = "") -> tuple[str, bytes]:
    """The morning pack's VFL 15: the newest vfl15_stock_<day>.json (peanuts-data stock_actions.export_vfl15, written
    after each night's stock lists) → (file name, PDF). Raises when the file cannot be read — the pack says so."""
    import datetime as dt
    import stock_actions_pages as SAP
    data = SAP.load("vfl15_stock_")
    if isinstance(data, Exception):
        raise RuntimeError(f"VFL 15: stock file not read: {data}")
    data["orders"] = SAP.load("orders_")   # ★ 20 Dec 2026 (T81): the customer orders card under the transfers
    return build_pdf(data, dt.date.fromisoformat(data["day"]), basis_label)
