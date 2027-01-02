"""Experiment 1 (Merch, 27 Dec 2026, plan v4): two short lists per store in the manager pack, printed like SANSAR so staff
key in only what is printed.

  1 "Raise these POS orders today (URGENT)" — a daily share 1-15 Jan (fastest sizes first), then A's top-ups 16 Jan-5 Feb
                                              (a test size that sold); B from 6 Feb (Manav 27 Dec 'Change').
  2 "Requests from VFL: REJECT / SEND"      — daily; only requests from the last 7 days (Ops 27 Dec 17:42), each with its
                                              date and the reason; older open requests are never shown as pending.

Merch's nightly file (exp1_<day>.json) picks; this module only draws. No rupees: it is a manager's page (11 Dec).
★ Nothing calls this yet: it joins the packs only after Manav's push it.

File shape (one record, like order_picks):
{"as_of": "2026-12-31", "stores": {"112": {"store": "Jayanagar",
   "order": {"raise_on": "2027-01-01", "group": "A", "day_n": 3, "days": 15,
              "lines": [{"design", "size", "qty", "sold_90d", "coming": bool, "topup": bool}]},
   "requests": [{"request_no", "request_on", "design", "size", "bar", "qty", "do": "REJECT"|"SEND", "why"}]}}}
"""
from __future__ import annotations

import pandas as pd

ORDER_BAND, REQ_BAND = (255, 205, 160), (205, 226, 245)
ORDER = (("i", "#", 90, "r"), ("piece", "DESIGN", 560, "l"), ("size", "SIZE", 330, "l"), ("n", "PCS", 120, "r"),
         ("why", "WHY", 0, "l"))
REQ = (("i", "#", 90, "r"), ("req", "REQUEST", 470, "l"), ("piece", "DESIGN", 470, "l"), ("size", "SIZE AND BARCODE", 470, "l"),
       ("do", "DO THIS", 250, "l"), ("why", "WHY", 0, "l"))
WINDOW_DAYS = 7


def _day(v):
    t = pd.Timestamp(v)
    return f"{t:%a} {t.day} {t:%b}"


def order_rows(lines):
    out = []
    for i, t in enumerate(sorted(lines, key=lambda t: (str(t["design"]), str(t.get("size")))), 1):
        why = ([("Sold out: order it again today", True)] if t.get("topup") else
               [(f"Sold {int(t['sold_90d'])} here in 90 days, none of this size left", True)])
        if t.get("coming"):
            why.append(("Already on its way to you: raise it anyway", False))
        out.append({"i": [(str(i), True)], "piece": [(t["design"], True)] + ([(str(t["colour"]).title(), False)] if t.get("colour") else []),
                    "size": [(str(t.get("size") or "–").replace(" ", "\u00a0"), True)],
                    "n": [(f"{int(t.get('qty') or 1)}", True)], "why": why})
    return out


def recent(reqs, as_of):
    """Only requests dated within the last 7 days of the close (Ops 27 Dec): an older open one is never shown as pending."""
    day = pd.Timestamp(as_of).normalize()
    return [r for r in reqs or [] if day - pd.Timedelta(days=WINDOW_DAYS - 1) <= pd.Timestamp(r["request_on"]).normalize() <= day]


def req_rows(reqs):
    out = []
    for i, r in enumerate(sorted(reqs, key=lambda r: (r["do"] != "REJECT", str(r["request_on"]), str(r["design"]))), 1):
        out.append({"i": [(str(i), True)], "req": [(str(r["request_no"]), True), (f"asked {_day(r['request_on'])}", False)],
                    "piece": [(r["design"], True)],
                    "size": [(str(r.get("size") or "One size").replace(" ", "\u00a0"), True)] + ([(str(r["bar"]), False)] if r.get("bar") else []),
                    "do": [(r["do"], True)], "why": [(r["why"], True)]})
    return out


def _split(rows, spec, W, room, px):
    """Tables of whole rows, each at most `room` tall."""
    import order_picks_page as OP
    parts, cur = [], []
    for r in rows:
        if cur and OP._table(cur + [r], spec, W, px).height > room:
            parts.append(cur)
            cur = []
        cur.append(r)
    return [(OP._table(p, spec, W, px), len(p)) for p in parts + ([cur] if cur else [])]


def pages(rec, code, show_order=True):
    """[A4 pages] for the store; [] when the file does not name it."""
    from PIL import Image
    import snapshots_a4 as A4
    import stock_actions_pages as SA
    st = (rec.get("stores") or {}).get(str(code))
    if not st:
        return []
    W, M, px = A4.PAGE_W - 2 * A4.PRINT_MARGIN, A4.PRINT_MARGIN, 34
    as_of = st.get("as_of") or rec["as_of"]

    def words(text):
        return A4._text_block(W, [(text, A4._ft(32)[0], A4.INK)], gap=6)

    blocks = []
    o = st.get("order") or {}
    if show_order and o.get("lines"):
        late = [t for t in o["lines"] if t.get("missed")]      # 1 Jan's list never reached the packs (Merch 2 Jan): own band, one day
        o = dict(o, lines=[t for t in o["lines"] if not t.get("missed")])
        n = int(sum(int(t.get("qty") or 1) for t in o["lines"]))
        dn, dd = o.get("day_n"), o.get("days")      # Merch 27 Dec: a store can run past the last day → "day 18", no "of 15"
        part = (f" · day {dn} of {dd}" if dd and dn <= dd else f" · day {dn}") if dn else ""
        if o["lines"]:                                         # a store can have only missed lines: no empty "0 pcs" list
            blocks += [SA.band(W, ORDER_BAND, f"Raise these POS orders today (URGENT) — {n:,} pc{'' if n == 1 else 's'}{part}"),
                       words(f"Today, {_day(o['raise_on'])}: raise an URGENT POS order for every line below, the pieces shown. "
                             "These are sizes you sell and have run out of. Raise only what is printed; more come on the next days' lists. "
                             "Do not send these pieces back or move them till 6 Feb.")]
            blocks += [("rows", order_rows(o["lines"]), ORDER)]
        if late:
            k = int(sum(int(t.get("qty") or 1) for t in late))
            blocks += [SA.band(W, ORDER_BAND, f"Also raise today: missed from the 1 Jan list — {k:,} pc{'' if k == 1 else 's'}"),
                       words(f"The 1 Jan list did not reach your pack. {_day(o['raise_on'])}: raise an URGENT POS order for every line below. "
                             "If you have already raised a line, skip it. Do not send these pieces back or move them till 6 Feb."),
                       ("rows", order_rows(late), ORDER)]
    rq = recent(st.get("requests"), as_of)
    rej = sum(r["do"] == "REJECT" for r in rq)
    blocks += [SA.band(W, REQ_BAND, f"Requests from VFL: REJECT {rej:,} · SEND {len(rq) - rej:,}"),
               words(f"VFL asked for these in the last 7 days (to the {_day(as_of)} close). REJECT keeps a piece that sells "
                     "here; SEND lets it go. Older requests are not listed.")]
    blocks += [("rows", req_rows(rq), REQ)] if rq else [words("No requests from VFL in the last 7 days.")]

    head = A4._heading(W, f"{st['store']}: POS orders and VFL requests", f"stock as of the {_day(as_of)} close")
    room = A4.PAGE_H - 2 * M
    out, cur, y = [], [head], head.height + 40

    def flush():
        nonlocal cur, y
        pg, yy = Image.new("RGB", (A4.PAGE_W, A4.PAGE_H), "white"), M
        for b in cur:
            pg.paste(b, (M, yy))
            yy += b.height + 40
        out.append(pg)
        cur, y = [], 0

    for b in blocks:
        if isinstance(b, tuple):
            rows = b[1]
            while rows:
                left = room - y
                tabs = _split(rows, b[2], W, max(left, 300), px)
                t, k = tabs[0]
                if t.height > left and cur:
                    flush()
                    continue
                cur.append(t)
                y += t.height + 40
                rows = rows[k:]
                if rows:
                    flush()
            continue
        nxt = blocks[blocks.index(b) + 1:blocks.index(b) + 3]
        keep = sum(x.height + 40 for x in nxt if not isinstance(x, tuple)) + (420 if any(isinstance(x, tuple) for x in nxt) else 0)
        if y + b.height + keep > room and cur:   # a heading never sits alone at the foot of a page: it keeps its first rows
            flush()
        cur.append(b)
        y += b.height + 40
    if cur:
        flush()
    return out

