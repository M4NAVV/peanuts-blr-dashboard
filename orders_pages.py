"""The manager's "Customer orders" page in the morning pack (T81, Manav #92, 20 Dec 2026).

The orders come from the store's POS (customer orders, PSO/…), read by the store agent; each order's state and flags are
worked out ONCE, by the agent / data platform (Ops), and the counter's Orders tab shows the same states. The nightly job
writes orders_<day>.json to Drive "Data platform checks" — NO customer mobiles in it; this module only reads that file
and draws the store's page.
★ 21 Dec 2026 (Manav 08:52, decision #106: "its better if u can display the phone number also here, so they can call
easily"): THIS manager-pack page shows the customer's FULL mobile (`mobile`) on every list staff call from. The one
exception to the no-mobiles rule — the directors' VFL 15 card (director_card / director_lines) never shows one.
★ 21 Dec 2026 (Manav on the delivered Jayanagar page): long ITEM text ran over SOLD BY / DAYS HERE. Items are now one
line per design ("IWD0817312/301 Light Grey-White: M, XL, XXL") and every text cell wraps inside its own column; the
row grows, nothing overlaps (_wrap_table). A table too long for the page carries on onto the next with its heading.
★ 21 Dec 2026 (Merch/Ops): flag `part_arrived` (`lines_in` of `lines_open`) — some pieces in, not all: the order stays
`waiting`, is NOT a call, and is listed as "Part arrived — don't call yet (2 of 3 in)".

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
        "flags": (250, 214, 190), "part": (236, 226, 200), "yday": (198, 222, 244), "mtd": (226, 214, 240)}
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


def _nm(v):
    """POS names for display: drop the trailing ' .' / ' . .' the POS pads them with (Chief 21 Dec) — display only."""
    import re
    return re.sub(r"(\s*\.)+\s*$", "", str(v or "")).strip()


def _who(o):
    return _nm(o.get("salesperson")) or "—"


def _mob(o):
    """The customer's full mobile for staff to call (#106, this page only), grouped 5-5 so it is read without slips."""
    import re
    d = re.sub(r"\D", "", str(o.get("mobile") or ""))
    if len(d) == 12 and d.startswith("91"):
        d = d[2:]
    if len(d) == 10:
        return f"{d[:5]} {d[5:]}"
    return f"+{d}" if d else ""            # Ops drops POS placeholders (1111111111…) → a blank cell


def _items(o):
    """POS item text → one line per design, its sizes together: 'CODE-Colour  M; CODE-Colour XL x2' →
    'CODE Colour: M, XL ×2'. Unparsed text is kept as it came."""
    import re
    raw = str(o.get("item") or "").strip()
    if not raw:
        return "—"
    groups, order = {}, []
    for part in [p.strip() for p in raw.split(";") if p.strip()]:
        q = re.search(r"\s+x(\d+)$", part)
        if q:
            part = part[:q.start()]
        m = re.match(r"^(.*\S)\s+(\S+)$", part)
        m = (m.group(1), m.group(2), q.group(1) if q else None) if m else None
        if not m or not re.match(r"^(?:[0-9]{1,3}|X{0,3}S|X{0,4}L|M|F|FS|FREE)$", m[1]):
            key, size = part + (f" ×{q.group(1)}" if q else ""), ""
        else:
            key, size = m[0], m[1] + (f" ×{m[2]}" if m[2] else "")
        key = re.sub(r"\s+", " ", key)
        key = re.sub(r"^([A-Z0-9/]+)-", r"\1 ", key)
        if key not in groups:
            groups[key] = []
            order.append(key)
        if size:
            groups[key].append(size)
    return "\n".join(f"{k}: {', '.join(groups[k])}" if groups[k] else k for k in order)


def _part(o):
    """'2 of 3 in' for a part-arrived order, '' otherwise."""
    if "part_arrived" not in (o.get("flags") or []):
        return ""
    i, n = o.get("lines_in"), o.get("lines_open")
    return f"{int(i)} of {int(n)} in" if i is not None and n else "some pieces in"


WRAP = {"ITEM": 3.0, "CUSTOMER": 1.3, "SOLD BY": 1.2, "WHAT": 2.0, "WHO": 2.0, "MISSING": 1.5, "PAID": 1.0}


def _lines(text, font, width, d):
    """Greedy word wrap of `text` (its own newlines kept) to `width` px; a word longer than the column is cut by
    characters, so nothing ever runs into the next cell."""
    out = []
    for para in str(text).split("\n"):
        cur = ""
        for w in para.split(" "):
            t = (cur + " " + w).strip() if cur else w
            if d.textlength(t, font=font) <= width:
                cur = t
                continue
            if cur:
                out.append(cur)
            cur = ""
            while d.textlength(w, font=font) > width and len(w) > 1:
                k = len(w)
                while k > 1 and d.textlength(w[:k], font=font) > width:
                    k -= 1
                out.append(w[:k])
                w = w[k:]
            cur = w
        out.append(cur)
    return out or [""]


def _wrap_table(rows, spec, W, font_px):
    """The house table (festive_admin look: pale-blue header, zebra rows, grey rules, figures right) with text cells
    that WRAP inside their column and rows that grow to fit — report law 6, nothing cut, nothing overlapping.
    Fixed columns (order no, mobile, days, dates, figures) take their natural width; the wrap columns share the rest."""
    from PIL import Image, ImageDraw
    import festive_admin as FADM
    import portfolio_pdf as PP
    reg, bold = PP._ft(font_px)
    _, hbold = PP._ft(max(int(font_px * 0.86), 12))
    px, py = PP._px(10), PP._px(7)
    lh = FADM._hh(reg)
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    txt = [[(f"{int(r.get(c)):,}" if k == "int" and r.get(c) is not None else str(r.get(c) if r.get(c) is not None else ""))
            for c, k, _ in spec] for r in rows]
    nat = [int(max([d.textlength(ln, font=reg) for t in txt for ln in t[j].split("\n")] +
                   [d.textlength(h, font=hbold) for h in spec[j][2].split("\n")])) + 2 * px for j in range(len(spec))]
    wrap = [j for j, (c, k, _) in enumerate(spec) if c in WRAP]
    widths = list(nat)
    if wrap:
        fixed = sum(nat[j] for j in range(len(spec)) if j not in wrap)
        room = max(W - fixed, 200 * len(wrap))
        if sum(nat[j] for j in wrap) <= room:            # everything fits: hand the slack to the wrap columns
            extra = room - sum(nat[j] for j in wrap)
            for j in wrap:
                widths[j] = nat[j] + extra // len(wrap)
        else:                                            # share the room by weight; a column never gets more than it needs
            left, todo = room, list(wrap)
            while todo:
                wt = sum(WRAP[spec[j][0]] for j in todo)
                give = {j: int(left * WRAP[spec[j][0]] / wt) for j in todo}
                done = [j for j in todo if nat[j] <= give[j]]
                if not done:
                    for j in todo:
                        widths[j] = give[j]
                    break
                for j in done:
                    widths[j] = nat[j]
                    left -= nat[j]
                    todo.remove(j)
        widths[wrap[-1]] += W - sum(widths) if sum(widths) < W else 0
    cells = [[_lines(t[j], reg, widths[j] - 2 * px, d) if j in wrap else t[j].split("\n") for j in range(len(spec))]
             for t in txt]
    hlines = max(len(h.split("\n")) for _, _, h in spec)
    head_h = FADM._hh(hbold) * max(hlines, 1) + 2 * py
    heights = [max(len(c) for c in row) * lh + 2 * py for row in cells]
    Wt = sum(widths)
    img = Image.new("RGB", (Wt, head_h + sum(heights)), "white")
    g = ImageDraw.Draw(img)
    g.rectangle([0, 0, Wt, head_h], fill=PP.HDR_BG)
    x = 0
    for j, (c, k, h) in enumerate(spec):
        hl = h.split("\n")
        y = head_h - py - len(hl) * FADM._hh(hbold)
        for ln in hl:
            if k == "text":
                FADM._text(g, (x + px, y), ln, hbold, PP.INK)
            else:
                FADM._text(g, (0, y), ln, hbold, PP.INK, right=x + widths[j] - px)
            y += FADM._hh(hbold)
        x += widths[j]
    y = head_h
    for i, row in enumerate(cells):
        if i % 2 == 1:
            g.rectangle([0, y, Wt, y + heights[i]], fill=(248, 250, 251))
        x = 0
        for j, (c, k, _) in enumerate(spec):
            for n, ln in enumerate(row[j]):
                yy = y + py + n * lh
                if k == "text":
                    FADM._text(g, (x + px, yy), ln, reg, PP.INK)
                else:
                    FADM._text(g, (0, yy), ln, reg, PP.INK, right=x + widths[j] - px)
            x += widths[j]
        g.line([(0, y), (Wt, y)], fill=FADM.RULE, width=1)
        y += heights[i]
    g.rectangle([0, 0, Wt - 1, head_h + sum(heights) - 1], outline=PP.GRID)
    return img


def _tbl(rows, spec, W, font_px):
    return _wrap_table(rows, spec, W, font_px)


PILOT = {"107", "112"}   # stores whose PC sends customer orders (0.6.13+); a missing file is "being checked" for them


def _status(st):
    """★ 21 Dec 2026 (Chief, folding #102 into the one orders change) — what to say when a store has no open order:
    ("none", N)   the POS read N orders and none is open      → "POS read N orders, none open"
    ("checking",) nothing read (0 orders, no count)           → "status being checked", never "0 open"
    None          open orders: the normal page."""
    if st.get("orders"):
        return None
    po = int(st.get("pos_orders") or 0)
    return ("none", po) if po else ("checking",)


def _say(st, name):
    s = _status(st)
    return None if s is None else (f"{name}: POS read {s[1]} orders, none open" if s[0] == "none"
                                   else f"{name}: status being checked")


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
                [("ORDER", "text", "ORDER"), ("CUSTOMER", "text", "CUSTOMER"), ("MOBILE", "text", "MOBILE"), ("ITEM", "text", "ITEM"),
                 ("SOLD BY", "text", "SOLD BY"), ("DAYS", "int", "DAYS\nHERE")],
                [{"ORDER": o["order_no"], "CUSTOMER": _nm(o.get("customer_name")) or "—", "MOBILE": _mob(o), "ITEM": _items(o) +
                  ("\n· check it is theirs" if "no_receipt_after_order" in (o.get("flags") or []) else ""),
                  "SOLD BY": _who(o), "DAYS": int(o.get("days_held") or 0)} for o in a]))
    c = sorted(by["coming"], key=lambda o: ("missed_date" not in (o.get("flags") or []), o.get("coming_on") or ""))
    if c:
        miss = sum("missed_date" in (o.get("flags") or []) for o in c)
        out.append(("coming", f"Coming in — told, nothing paid · {len(c)}",
                    (f"{miss} missed the day they gave: call again." if miss else "Keep the piece ready for the day they gave."),
                    [("ORDER", "text", "ORDER"), ("CUSTOMER", "text", "CUSTOMER"), ("MOBILE", "text", "MOBILE"), ("ITEM", "text", "ITEM"),
                     ("SOLD BY", "text", "SOLD BY"), ("COMING", "text", "COMING ON")],
                    [{"ORDER": o["order_no"], "CUSTOMER": _nm(o.get("customer_name")) or "—", "MOBILE": _mob(o), "ITEM": _items(o),
                      "SOLD BY": _who(o), "COMING": _d(o.get("coming_on")) +
                      (" · MISSED" if "missed_date" in (o.get("flags") or []) else "")} for o in c]))
    h = sorted(by["holding"], key=late)
    if h:
        n7 = sum("held_7" in (o.get("flags") or []) or "held_30" in (o.get("flags") or []) for o in h)
        out.append(("holding", f"Paid & held, not collected · {len(h)}",
                    (f"{n7} held 7 days or more: call the customer to collect." if n7 else "Paid and waiting for the customer."),
                    [("ORDER", "text", "ORDER"), ("CUSTOMER", "text", "CUSTOMER"), ("MOBILE", "text", "MOBILE"), ("ITEM", "text", "ITEM"),
                     ("SOLD BY", "text", "SOLD BY"), ("PAID", "text", "PAID"), ("HELD", "text", "HELD"),
                     ("COMING", "text", "COMING ON")],
                    [{"ORDER": o["order_no"], "CUSTOMER": _nm(o.get("customer_name")) or "—", "MOBILE": _mob(o), "ITEM": _items(o),
                      "SOLD BY": _who(o), "PAID": "in full" if o.get("paid") == "full" else f"advance {inr(o.get('deposit'))}",
                      "HELD": f"{int(o.get('days_held') or 0)} days" + (" · 30+" if "held_30" in (o.get("flags") or [])
                                                                        else " · 7+" if "held_7" in (o.get("flags") or []) else ""),
                      "COMING": (_d(o.get("coming_on")) + (" · MISSED" if "missed_date" in (o.get("flags") or []) else ""))
                      if o.get("coming_on") else "—"}
                     for o in h]))
    pa = sorted([o for o in by["waiting"] if "part_arrived" in (o.get("flags") or [])], key=lambda o: o.get("due_date") or "")
    if pa:
        out.append(("part", f"Part arrived — don't call yet · {len(pa)}",
                    "Some pieces are in, not all. Keep them aside; call only when the whole order is in.",
                    [("ORDER", "text", "ORDER"), ("CUSTOMER", "text", "CUSTOMER"), ("ITEM", "text", "ITEM"),
                     ("IN", "text", "PIECES IN"), ("SOLD BY", "text", "SOLD BY"), ("DUE", "text", "DUE")],
                    [{"ORDER": o["order_no"], "CUSTOMER": _nm(o.get("customer_name")) or "—", "ITEM": _items(o), "IN": _part(o),
                      "SOLD BY": _who(o), "DUE": _d(o.get("due_date"))} for o in pa]))
    w = sorted([o for o in by["waiting"] if "past_due" in (o.get("flags") or []) and "part_arrived" not in (o.get("flags") or [])],
               key=lambda o: o.get("due_date") or "")
    if w:
        out.append(("waiting", f"Waiting for stock, past the due date · {len(w)}",
                    "Not in the store yet and the promised day has gone: chase the piece, tell the customer.",
                    [("ORDER", "text", "ORDER"), ("CUSTOMER", "text", "CUSTOMER"), ("MOBILE", "text", "MOBILE"), ("ITEM", "text", "ITEM"),
                     ("SOLD BY", "text", "SOLD BY"), ("DUE", "text", "DUE")],
                    [{"ORDER": o["order_no"], "CUSTOMER": _nm(o.get("customer_name")) or "—", "MOBILE": _mob(o), "ITEM": _items(o),
                      "SOLD BY": _who(o), "DUE": _d(o.get("due_date"))} for o in w]))
    f = [o for o in orders if {"no_salesperson", "no_due_date"} & set(o.get("flags") or [])]
    if f:
        out.append(("flags", f"Fix in the POS — missing salesperson or due date · {len(f)}",
                    "Every order needs both, so it is chased and credited.",
                    [("ORDER", "text", "ORDER"), ("CUSTOMER", "text", "CUSTOMER"), ("MISSING", "text", "MISSING")],
                    [{"ORDER": o["order_no"], "CUSTOMER": _nm(o.get("customer_name")) or "—",
                      "MISSING": " · ".join(FLAG[x] for x in ("no_salesperson", "no_due_date") if x in (o.get("flags") or []))}
                     for o in f]))
    y = st.get("yesterday") or {}
    yr = [{"WHAT": lab, "N": int((y.get(k) or [0, 0])[0]), "RS": inr((y.get(k) or [0, 0])[1])}
          for k, lab in (("new", "New orders taken"), ("collected", "Collected by the customer"),
                         ("not_interested", "Not interested (piece back on the floor)"))]
    out.append(("yday", f"Yesterday, {pd.Timestamp(asof):%a %d %b}", "",
                [("WHAT", "text", ""), ("N", "int", "ORDERS"), ("RS", "rtext", "VALUE")], yr))
    m = st.get("mtd") or []
    if m:
        rows = []
        for r in sorted(m, key=lambda r: (-int(r.get("taken") or 0), str(r.get("salesperson")))):
            t, cv = int(r.get("taken") or 0), int(r.get("converted") or 0)
            rows.append({"WHO": _nm(r.get("salesperson")) or "— (no salesperson)", "T": t, "C": cv,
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

    if isinstance(rec, Exception) or (rec and str(code) in PILOT and str(code) not in (rec.get("stores") or {})):
        if str(code) not in PILOT or "file yet" in str(rec):
            return []
        return []                          # ★ v4: one line on the pack instead (note / stamp), not a page
    st = ((rec or {}).get("stores") or {}).get(str(code))
    if st is None:
        return []
    asof = pd.Timestamp(st.get("as_of") or rec.get("day"))
    od = st.get("orders") or []
    cnt = {k: sum(o.get("state") == k for o in od) for k in ("arrived", "coming", "holding", "waiting")}
    sub = (f"from the POS, {asof:%d %b} close · open {len(od)}: call today {cnt['arrived']} · coming {cnt['coming']} · "
           f"paid & held {cnt['holding']} · waiting for stock {cnt['waiting']}"
           + (f" (part arrived {sum('part_arrived' in (o.get('flags') or []) for o in od)})"
              if any('part_arrived' in (o.get('flags') or []) for o in od) else ""))
    if _status(st):
        return []                          # ★ v4 (Chief 21 Dec): none open / nothing read = one line (note / stamp)
    blocks = []
    room = A4.PAGE_H - 2 * M - 200

    def fit(key, title, line, spec, rows, cont=False):
        """band + table; a table taller than a page splits by rows, its heading repeated '(continued)'."""
        head = SAP.band(W, BAND[key], title + (" (continued)" if cont else ""), "" if cont else line)
        if not rows:
            return [head]
        b = A4._stack([head, _tbl(rows, spec, W, font_px)], gap=10)
        if b.height <= room or len(rows) == 1:
            return [b]
        k = len(rows) // 2
        return fit(key, title, line, spec, rows[:k], cont) + fit(key, title, line, spec, rows[k:], True)

    for key, title, line, spec, rows in sections(st, asof):
        blocks += fit(key, title, line, spec, rows)
    # flow onto as many pages as it takes; a block never splits from its heading; a long table splits by rows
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


def note(rec, code, store):
    """★ v4 (Chief 21 Dec: no near-empty pages) — the ONE line a pilot store gets instead of an orders page when it has
    no open order or no list today; None when it has a real orders page (or is not on the pilot)."""
    code = str(code)
    if isinstance(rec, Exception) or (rec and code in PILOT and code not in (rec.get("stores") or {})):
        if code not in PILOT or "file yet" in str(rec):
            return None
        return (f"Customer orders: status being checked — today's list did not arrive. "
                "Check open orders on the POS before telling a customer.")
    st = ((rec or {}).get("stores") or {}).get(code)
    s = _status(st) if st is not None else None
    if not s:
        return None
    if s[0] == "none":
        return f"Customer orders: POS read {s[1]:,} orders, none open — nothing to call or chase today."
    return "Customer orders: status being checked — the POS sent no orders list. Check open orders on the POS first."


def stamp(pages_, rec, code, store, font_px: int = 30):
    """Write note() at body size under the last thing on the pack's last page. If that page has no room, the line goes
    on a short page of its own (never lost). Pages with a real orders page are returned unchanged."""
    from PIL import ImageDraw
    import portfolio_pdf as PP
    import snapshots_a4 as A4
    line = note(rec, code, store)
    if not line or not pages_:
        return pages_
    out = list(pages_)
    last = out[-1].copy()
    g = last.convert("L").point(lambda v: 255 if v > 245 else 0)
    box = g.point(lambda v: 255 - v).getbbox()
    bottom = box[3] if box else A4.PRINT_MARGIN
    reg, _ = PP._ft(font_px)
    h = sum(reg.getmetrics())
    y = bottom + 40
    if y + h + A4.PRINT_MARGIN > last.height:
        pg = last.copy()
        pg.paste("white", (0, 0, pg.width, pg.height))
        ImageDraw.Draw(pg).text((A4.PRINT_MARGIN, A4.PRINT_MARGIN), f"{store} — {line}", font=reg, fill=PP.INK)
        return out + [pg]
    ImageDraw.Draw(last).text((A4.PRINT_MARGIN, y), line, font=reg, fill=PP.INK)
    out[-1] = last
    return out


def director_lines(rec, names=None):
    """Directors' short set: one line per store with orders — open, collected ₹ and lost ₹ (yesterday), no names."""
    names = names or {}
    if isinstance(rec, Exception) or not rec:
        return ["Customer orders: status being checked."]
    out = []
    for code, st in sorted((rec.get("stores") or {}).items()):
        y = st.get("yesterday") or {}
        od = st.get("orders") or []
        if _say(st, names.get(code, code)):
            out.append(_say(st, names.get(code, code)))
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
                       "", "Status being checked — today's orders list did not arrive.")
    rows, tot, checking = [], collections.Counter(), []
    for code, st in sorted((rec.get("stores") or {}).items(), key=lambda kv: str(names.get(kv[0], kv[0]))):
        od, y = st.get("orders") or [], st.get("yesterday") or {}
        f = collections.Counter(o.get("state") for o in od)
        c = {"open": len(od), "arrived": f["arrived"], "coming": f["coming"], "holding": f["holding"], "waiting": f["waiting"],
             "col": float((y.get("collected") or [0, 0])[1]), "lost": float((y.get("not_interested") or [0, 0])[1])}
        tot.update(c)
        stt = _status(st)
        chk = stt is not None and stt[0] == "checking"
        if chk:
            checking.append(_say(st, names.get(code, code)))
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
