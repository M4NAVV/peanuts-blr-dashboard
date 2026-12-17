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
    by = collections.defaultdict(lambda: {"pcs": 0.0, "val": 0.0, "to": collections.Counter()})
    for (a, _i), r in best.items():
        by[a]["pcs"] += _f(r["qty"])
        by[a]["val"] += _f(r["value"])
        by[a]["to"][r["to_store"]] += _f(r["qty"])

    tops = {}

    def fig(code):
        if not cov[code]["with_dates"]:
            return {"has": 0}
        f = by.get(code, {"pcs": 0.0, "val": 0.0, "to": collections.Counter()})
        tops[cov[code]["store"]] = ", ".join(f"{k} {int(v)}" for k, v in f["to"].most_common(3))   # text: kept out of the sums
        return {"has": 1, "aged": aged.get(code, 0.0), "pcs": f["pcs"], "val": f["val"]}

    def vals(f, name):
        if not f.get("has"):
            return [name, D, D, D, D, D], set()
        return [name, SR._z(f.get("aged")), SR._z(f.get("pcs")), SR._m(f.get("val")), _pct(f.get("pcs", 0), f.get("aged", 0)),
                tops.get(name) or D], set()
    rows, o = SR._banded(stores, fig, vals)
    rows = [dict(r, vals=r["vals"][:5] + [D]) if r["kind"] in ("sub", "grand") else r for r in rows]
    cols = [("Store", "l"), ("Dead (pcs)", "r"), ("With a better home (pcs)", "r"), ("Value (MRP)", "r"), ("Share of dead", "r"),
            ("Most to", "L")]
    tiles = [("Pieces to move", SR._z(o.get("pcs"))), ("Value (MRP)", SR._m(o.get("val"))),
             ("Share of dead stock", _pct(o.get("pcs", 0), o.get("aged", 0)))]
    return HC.card("VFL 15 · Transfers", "Dead stock with a better home in the same city", SR._when(asof), tiles,
                   HC.grid(cols, rows, dense=True),
                   f"Dead = {DEAD_DAYS}+ days with no sale since it arrived · a better home = another of our VFL stores in the same city "
                   "that sold 2+ of the same design (any size) in the last 30 days and holds none of it in that size · pieces VFL "
                   "has asked back are left out (they go to VFL first) · the same rule as the managers' daily list · each piece "
                   "counted once, at its best home (the store that sold most of the design) · '–' = the store does not send "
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


def build_cards(data, asof):
    return [card_dead(data["dead"], data["coverage"], asof),
            card_transfers(data["transfers"], data["dead"], data["coverage"], asof)]


def build_pdf(data, asof, basis_label: str = "") -> tuple[str, bytes]:
    """data = {"dead", "transfers", "coverage"} (stock_reports.py rows, VFL stores, 120+ days) → (file name, A4 PDF)."""
    import house_card as HC
    ims = [_a4(i) for i in HC.images(build_cards(data, asof), WIDTH)]
    return (f"VFL DEAD STOCK AND TRANSFERS {asof:%d %b %Y}.pdf".upper(), HC.images_pdf(ims))


def build_from_drive(basis_label: str = "") -> tuple[str, bytes]:
    """The morning pack's VFL 15: the newest vfl15_stock_<day>.json (peanuts-data stock_actions.export_vfl15, written
    after each night's stock lists) → (file name, PDF). Raises when the file cannot be read — the pack says so."""
    import datetime as dt
    import stock_actions_pages as SAP
    data = SAP.load("vfl15_stock_")
    if isinstance(data, Exception):
        raise RuntimeError(f"VFL 15: stock file not read: {data}")
    return build_pdf(data, dt.date.fromisoformat(data["day"]), basis_label)
