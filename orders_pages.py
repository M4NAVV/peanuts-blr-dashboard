"""The manager's "Customer orders" page in the morning pack (T81, Manav #92, 20 Dec 2026).

The orders come from the store's POS (customer orders, PSO/…), read by the store agent; each order's state and flags are
worked out ONCE, by the agent / data platform (Ops), and the counter's Orders tab shows the same states. The nightly job
writes orders_<day>.json to Drive "Data platform checks" — NO customer mobiles in it; this module only reads that file
and draws the store's page. Name + order no only (Manav: no mobiles anywhere in reports or WhatsApp).

States (Chief 20 Dec, one rule for the counter and the pack):
  arrived  RED    the piece is in the store, nobody has reached the customer yet → call today
  coming   AMBER  reached, coming on a date, nothing paid (flag missed_date)
  holding  GREEN  arrived, reached, advance or full paid → alerts at 7 and 30 days held
  waiting  GREY   not arrived yet (flag past_due) — only the past-due ones are listed here
Sections in this order, each only when it has rows (the "call today" block always shows): call today · coming in ·
paid & held · waiting past due · missing salesperson / due date · yesterday · this month by salesperson.
Every order listed, headings on every page, nothing shrunk or cut (report law 6).
"""
from __future__ import annotations

import collections

import pandas as pd

import stock_actions_pages as SAP

BAND = {"arrived": (246, 196, 190), "coming": (255, 226, 130), "holding": (200, 234, 196), "waiting": (222, 218, 210),
        "flags": (250, 214, 190), "yday": (198, 222, 244), "mtd": (226, 214, 240)}
FLAG = {"no_salesperson": "no salesperson", "no_due_date": "no due date", "past_due": "past due date",
        "missed_date": "missed the date", "held_7": "held 7+ days", "held_30": "held 30+ days",
        "no_receipt_after_order": "check it is the customer's piece"}


def load():
    """The newest orders_<day>.json, or an Exception saying why (the page says so)."""
    return SAP.load("orders_")


def inr(v):
    import afternoon_sale as AS
    return AS.inr(v)


def _d(s):
    return f"{pd.Timestamp(s):%a %d %b}" if s else "—"


def _who(o):
    return (o.get("salesperson") or "").strip() or "—"


def _tbl(rows, spec, W, font_px):
    import festive_admin as FADM
    return FADM.table_image(rows, spec, W, font_px=font_px, spread_numbers=True)


def _checking(st):
    """★ 20 Dec 2026 (Grand's counter list came up blank): N when the POS read N orders but none came out open — never
    shown as 'no open orders' (Ops checks the status); None otherwise."""
    po = int(st.get("pos_orders") or 0)
    return po if po and not (st.get("orders") or []) else None


def sections(st, asof):
    """[(band key, title, line, spec, rows)] for one store's record."""
    orders = st.get("orders") or []
    by = {k: [o for o in orders if o.get("state") == k] for k in ("arrived", "coming", "holding", "waiting")}
    late = lambda o: -int(o.get("days_held") or o.get("days_waiting") or 0)
    out = []
    a = sorted(by["arrived"], key=late)
    out.append(("arrived", f"Call today — arrived, customer not told · {len(a)}",
                "The piece is in the store. Call the customer and log the call on the counter's Orders tab." if a else
                "Nothing waiting for a call.",
                [("ORDER", "text", "ORDER"), ("CUSTOMER", "text", "CUSTOMER"), ("ITEM", "text", "ITEM"),
                 ("SOLD BY", "text", "SOLD BY"), ("DAYS", "int", "DAYS HERE")],
                [{"ORDER": o["order_no"], "CUSTOMER": o.get("customer_name") or "—", "ITEM": (o.get("item") or "") +
                  (" · check it is theirs" if "no_receipt_after_order" in (o.get("flags") or []) else ""),
                  "SOLD BY": _who(o), "DAYS": int(o.get("days_held") or 0)} for o in a]))
    c = sorted(by["coming"], key=lambda o: ("missed_date" not in (o.get("flags") or []), o.get("coming_on") or ""))
    if c:
        miss = sum("missed_date" in (o.get("flags") or []) for o in c)
        out.append(("coming", f"Coming in — told, nothing paid · {len(c)}",
                    (f"{miss} missed the day they gave: call again." if miss else "Keep the piece ready for the day they gave."),
                    [("ORDER", "text", "ORDER"), ("CUSTOMER", "text", "CUSTOMER"), ("ITEM", "text", "ITEM"),
                     ("SOLD BY", "text", "SOLD BY"), ("COMING", "text", "COMING ON")],
                    [{"ORDER": o["order_no"], "CUSTOMER": o.get("customer_name") or "—", "ITEM": o.get("item") or "",
                      "SOLD BY": _who(o), "COMING": _d(o.get("coming_on")) +
                      (" · MISSED" if "missed_date" in (o.get("flags") or []) else "")} for o in c]))
    h = sorted(by["holding"], key=late)
    if h:
        n7 = sum("held_7" in (o.get("flags") or []) or "held_30" in (o.get("flags") or []) for o in h)
        out.append(("holding", f"Paid & held, not collected · {len(h)}",
                    (f"{n7} held 7 days or more: call the customer to collect." if n7 else "Paid and waiting for the customer."),
                    [("ORDER", "text", "ORDER"), ("CUSTOMER", "text", "CUSTOMER"), ("ITEM", "text", "ITEM"),
                     ("SOLD BY", "text", "SOLD BY"), ("PAID", "text", "PAID"), ("HELD", "text", "HELD"),
                     ("COMING", "text", "COMING ON")],
                    [{"ORDER": o["order_no"], "CUSTOMER": o.get("customer_name") or "—", "ITEM": o.get("item") or "",
                      "SOLD BY": _who(o), "PAID": "in full" if o.get("paid") == "full" else f"advance {inr(o.get('deposit'))}",
                      "HELD": f"{int(o.get('days_held') or 0)} days" + (" · 30+" if "held_30" in (o.get("flags") or [])
                                                                        else " · 7+" if "held_7" in (o.get("flags") or []) else ""),
                      "COMING": (_d(o.get("coming_on")) + (" · MISSED" if "missed_date" in (o.get("flags") or []) else ""))
                      if o.get("coming_on") else "—"}
                     for o in h]))
    w = sorted([o for o in by["waiting"] if "past_due" in (o.get("flags") or [])], key=lambda o: o.get("due_date") or "")
    if w:
        out.append(("waiting", f"Waiting for stock, past the due date · {len(w)}",
                    "Not in the store yet and the promised day has gone: chase the piece, tell the customer.",
                    [("ORDER", "text", "ORDER"), ("CUSTOMER", "text", "CUSTOMER"), ("ITEM", "text", "ITEM"),
                     ("SOLD BY", "text", "SOLD BY"), ("DUE", "text", "DUE")],
                    [{"ORDER": o["order_no"], "CUSTOMER": o.get("customer_name") or "—", "ITEM": o.get("item") or "",
                      "SOLD BY": _who(o), "DUE": _d(o.get("due_date"))} for o in w]))
    f = [o for o in orders if {"no_salesperson", "no_due_date"} & set(o.get("flags") or [])]
    if f:
        out.append(("flags", f"Fix in the POS — missing salesperson or due date · {len(f)}",
                    "Every order needs both, so it is chased and credited.",
                    [("ORDER", "text", "ORDER"), ("CUSTOMER", "text", "CUSTOMER"), ("MISSING", "text", "MISSING")],
                    [{"ORDER": o["order_no"], "CUSTOMER": o.get("customer_name") or "—",
                      "MISSING": " · ".join(FLAG[x] for x in ("no_salesperson", "no_due_date") if x in (o.get("flags") or []))}
                     for o in f]))
    y = st.get("yesterday") or {}
    yr = [{"WHAT": lab, "N": int((y.get(k) or [0, 0])[0]), "RS": inr((y.get(k) or [0, 0])[1])}
          for k, lab in (("new", "New orders taken"), ("collected", "Collected by the customer"),
                         ("not_interested", "Not interested (piece back on the floor)"))]
    out.append(("yday", f"Yesterday, {pd.Timestamp(asof):%a %d %b}", "",
                [("WHAT", "text", ""), ("N", "int", "ORDERS"), ("RS", "text", "VALUE")], yr))
    m = st.get("mtd") or []
    if m:
        rows = []
        for r in sorted(m, key=lambda r: (-int(r.get("taken") or 0), str(r.get("salesperson")))):
            t, cv = int(r.get("taken") or 0), int(r.get("converted") or 0)
            rows.append({"WHO": (r.get("salesperson") or "").strip() or "— (no salesperson)", "T": t, "C": cv,
                         "R": f"{100 * cv / t:.0f}%" if t else "—"})
        tt, tc = sum(r["T"] for r in rows), sum(r["C"] for r in rows)
        rows.append({"WHO": "OVERALL", "T": tt, "C": tc, "R": f"{100 * tc / tt:.0f}%" if tt else "—"})
        out.append(("mtd", f"This month by salesperson, to {pd.Timestamp(asof):%d %b}",
                    "Taken = orders booked this month · collected = the customer took the piece.",
                    [("WHO", "text", "SOLD BY"), ("T", "int", "TAKEN"), ("C", "int", "COLLECTED"), ("R", "text", "COLLECTED %")],
                    rows))
    return out


def pages(rec, code, store, font_px: int = 30):
    """[PIL A4 pages] the store's customer orders, or [] for a store with no orders record (not on the pilot)."""
    from PIL import Image
    import snapshots_a4 as A4
    W, M = A4.PAGE_W - 2 * A4.PRINT_MARGIN, A4.PRINT_MARGIN

    def page(n, of, blocks, sub):
        pg = Image.new("RGB", (A4.PAGE_W, A4.PAGE_H), "white")
        head = A4._heading(W, f"{store} — customer orders" + (f" ({n}/{of})" if of > 1 else ""), sub)
        pg.paste(head, (M, M))
        y = M + head.height + 26
        for b in blocks:
            pg.paste(b, (M, y))
            y += b.height + 30
        return pg

    if isinstance(rec, Exception):
        return [page(1, 1, [A4._caption(W, "Customer orders", f"could not be read today ({type(rec).__name__})")], "")]
    st = ((rec or {}).get("stores") or {}).get(str(code))
    if st is None:
        return []
    asof = pd.Timestamp(st.get("as_of") or rec.get("day"))
    od = st.get("orders") or []
    cnt = {k: sum(o.get("state") == k for o in od) for k in ("arrived", "coming", "holding", "waiting")}
    sub = (f"from the POS, {asof:%d %b} close · open {len(od)}: call today {cnt['arrived']} · coming {cnt['coming']} · "
           f"paid & held {cnt['holding']} · waiting for stock {cnt['waiting']}")
    chk = _checking(st)
    if chk:
        sub = (f"from the POS, {asof:%d %b} close · POS read {chk} orders ({int(st.get('pos_lines') or 0)} lines) — "
               "status being checked")
        return [page(1, 1, [A4._caption(W, "Customer orders", f"POS read {chk} orders — status being checked by head "
                                        "office. Until then, check open orders on the POS before telling a customer.")], sub)]
    blocks = []
    for key, title, line, spec, rows in sections(st, asof):
        head = SAP.band(W, BAND[key], title, line)
        blocks.append(A4._stack([head, _tbl(rows, spec, W, font_px)], gap=10) if rows else head)
    # flow onto as many pages as it takes; a block never splits from its heading; a long table splits by rows
    room = A4.PAGE_H - 2 * M - 200
    pages_, cur, used = [], [], 0
    for b in blocks:
        if used and used + b.height > room:
            pages_.append(cur)
            cur, used = [], 0
        cur.append(b)
        used += b.height + 30
    if cur:
        pages_.append(cur)
    return [page(k + 1, len(pages_), bl, sub) for k, bl in enumerate(pages_)]


def director_lines(rec, names=None):
    """Directors' short set: one line per store with orders — open, collected ₹ and lost ₹ (yesterday), no names."""
    names = names or {}
    if isinstance(rec, Exception) or not rec:
        return ["Customer orders: could not be read today."]
    out = []
    for code, st in sorted((rec.get("stores") or {}).items()):
        y = st.get("yesterday") or {}
        od = st.get("orders") or []
        if _checking(st):
            out.append(f"{names.get(code, code)}: POS read {_checking(st)} orders — status being checked")
            continue
        out.append(f"{names.get(code, code)}: {len(od)} open ({sum(o.get('state') == 'arrived' for o in od)} to call) · "
                   f"collected {inr((y.get('collected') or [0, 0])[1])} · lost {inr((y.get('not_interested') or [0, 0])[1])}")
    return out


def director_card(rec, asof, names=None):
    """★ 20 Dec 2026 (Chief: under the VFL 15 transfers cards) — the directors' short set as one house card: per store
    open orders, to call, coming, paid & held, waiting, collected and lost yesterday (₹). No customer details at all.
    None when there is no orders file yet (before the pilot); a card saying so when it could not be read."""
    import house_card as HC
    import store_flows_report as SR
    names = names or {}
    if rec is None or (isinstance(rec, Exception) and "file yet" in str(rec)):
        return None
    if isinstance(rec, Exception):
        return HC.card("VFL 15 · Customer orders", "Customer orders at the counter", SR._when(asof), [],
                       "", f"Could not be read today ({type(rec).__name__}).")
    rows, tot, checking = [], collections.Counter(), []
    for code, st in sorted((rec.get("stores") or {}).items(), key=lambda kv: str(names.get(kv[0], kv[0]))):
        od, y = st.get("orders") or [], st.get("yesterday") or {}
        f = collections.Counter(o.get("state") for o in od)
        c = {"open": len(od), "arrived": f["arrived"], "coming": f["coming"], "holding": f["holding"], "waiting": f["waiting"],
             "col": float((y.get("collected") or [0, 0])[1]), "lost": float((y.get("not_interested") or [0, 0])[1])}
        tot.update(c)
        chk = _checking(st)
        if chk:
            checking.append(f"{names.get(code, code)}: POS read {chk} orders — status being checked")
        rows.append({"kind": "store", "vals": [names.get(code, code), "checking" if chk else str(c["open"]), str(c["arrived"]), str(c["coming"]),
                                                str(c["holding"]), str(c["waiting"]), inr(c["col"]), inr(c["lost"])],
                     "red": {2} if c["arrived"] else set()})
    if len(rows) > 1:
        rows.append({"kind": "grand", "vals": ["OVERALL TOTAL", str(tot["open"]) + ("*" if checking else ""), str(tot["arrived"]), str(tot["coming"]),
                                               str(tot["holding"]), str(tot["waiting"]), inr(tot["col"]), inr(tot["lost"])]})
    cols = [("Store", "L"), ("Open", "r"), ("To call", "r"), ("Coming", "r"), ("Paid & held", "r"), ("Waiting for stock", "r"),
            ("Collected yesterday", "r"), ("Lost yesterday", "r")]
    tiles = [("Open orders", str(tot["open"]) + ("*" if checking and tot["open"] else "") if tot["open"] or not checking
              else "checking"), ("Arrived, to call", str(tot["arrived"]), bool(tot["arrived"])),
             ("Collected yesterday", inr(tot["col"])), ("Lost yesterday", inr(tot["lost"]))]
    return HC.card("VFL 15 · Customer orders", "Customer orders at the counter", SR._when(asof), tiles, HC.grid(cols, rows),
                   "From the store's POS orders · to call = the piece has arrived and nobody has told the customer · lost = "
                   "the customer said not interested and the piece went back on the floor · stores on the orders pilot only."
                   + ("".join(f" · {t}" for t in checking) + (" (* total leaves these out)" if len(rows) > 1 else "")
                      if checking else ""))
