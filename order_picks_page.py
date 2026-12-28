"""One page in the manager pack: what to order this week, two short lists of at most 5 (T131, Manav 26 Dec 2026: "cant be
a big list, needs to be a small list, like maybe 5 pieces for both lists, and it can refresh in some frequency").

  1 Bestsellers you don't have — sells well in our stores of the region, none here. One line per design and colour.
  2 Sold out, order again      — sold steadily here, none left. One line per exact piece, a line already on the Monday order is
                                 marked so (Merch's on_monday_order flag); the store never compares two pages (Chief 28 Dec).

Merch's engine picks (order_picks_<day>.json); this module only draws. No rupees: it is a manager's page (11 Dec).
★ Nothing calls this yet: it joins the packs only after Manav's push it.
"""
from __future__ import annotations

import re

import pandas as pd

TOP = 5
# ★ 28 Dec 2026 (Merch, Chief asked for the rule on the page): how PCS is worked out; the writer may send its own
PIECES_RULE = "Order = pieces sold here in 30 days (at most 4; sold 2 orders 1), less pieces already sent to you from our other stores."
BEST_BAND, AGAIN_BAND = (205, 226, 245), (255, 226, 130)
GREY = (96, 104, 110)
PX, SMALL, HEAD, PAD = 38, 31, 30, 16
BEST = (("i", "#", 70, "r"), ("piece", "DESIGN", 520, "l"), ("size", "ORDER ONE OF EACH", 520, "l"), ("n", "PCS", 110, "r"),
        ("why", "WHY", 0, "l"), ("vfl", "VFL LAST SENT IT\nTO OUR STORES", 360, "l"))                    # 0 = the rest
AGAIN = (("i", "#", 70, "r"), ("piece", "DESIGN", 520, "l"), ("size", "SIZE AND BARCODE", 520, "l"), ("n", "PCS", 110, "r"),
         ("why", "WHY", 0, "l"), ("vfl", "VFL LAST SENT IT\nTO OUR STORES", 360, "l"))


def _day(v):
    return f"{pd.Timestamp(v):%d %b}".lstrip("0")


def _wrap(d, text, font, width):
    """Lines that all fit `width`; a word longer than a line is broken, never cut or printed over the next column."""
    out, line = [], ""
    for w in str(text).split(" "):                     # a no-break space keeps "10 NO." together
        while d.textlength(w, font=font) > width:
            if line:
                out.append(line)
                line = ""
            k = len(w)
            while k > 1 and d.textlength(w[:k], font=font) > width:
                k -= 1
            out.append(w[:k])
            w = w[k:]
        t = f"{line} {w}".strip()
        if line and d.textlength(t, font=font) > width:
            out.append(line)
            line = w
        else:
            line = t
    return out + [line] if line or not out else out


def _table(rows, spec, W, px=PX):
    """Each cell is a list of (text, big?) — a big line and, under it, a small grey one."""
    from PIL import Image, ImageDraw
    import snapshots_a4 as A4
    big, bold = A4._ft(px)
    small, _ = A4._ft(min(SMALL, px))
    _, hb = A4._ft(HEAD)
    m = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    cols = [(k, h, w or W - sum(c[2] for c in spec), al) for k, h, w, al in spec]
    step = {True: sum(big.getmetrics()), False: sum(small.getmetrics())}
    hh = sum(hb.getmetrics())
    cells = [[[(ln, b) for text, b in r[k] for ln in _wrap(m, text, big if b else small, w - 2 * PAD)] for k, _, w, _ in cols]
             for r in rows]
    heights = [max(sum(step[b] for _, b in c) for c in r) + 2 * PAD for r in cells]
    top = 2 * hh + 2 * PAD
    img = Image.new("RGB", (W, top + sum(heights)), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, top], fill=(219, 238, 244))
    x = 0
    for _, h, w, al in cols:
        ls = h.split("\n")
        for j, t in enumerate(ls):
            d.text((x + w - PAD if al == "r" else x + PAD, PAD + (2 - len(ls) + j) * hh), t, font=hb, fill=A4.INK,
                   anchor="ra" if al == "r" else "la")
        x += w
    y = top
    for i, (r, ht) in enumerate(zip(cells, heights)):
        if i % 2:
            d.rectangle([0, y, W, y + ht], fill=(247, 249, 250))
        x = 0
        for c, (k, _, w, al) in zip(r, cols):
            yy = y + PAD
            for t, b in c:
                d.text((x + w - PAD if al == "r" else x + PAD, yy), t, font=(bold if k in ("piece", "n") else big) if b else small,
                       fill=A4.INK if b else GREY, anchor="ra" if al == "r" else "la")
                yy += step[b]
            x += w
        y += ht
        d.line([(0, y - 1), (W, y - 1)], fill=(205, 210, 214), width=2)
    d.rectangle([0, 0, W - 1, img.height - 1], outline=(170, 176, 181), width=2)
    return img


_WEEKS = re.compile(r"^Sold (\d+) here in (\d+) days, in (\d+) different weeks of the last (\d+)\.\s*(.*)$")


def _two_facts(why):
    """★ 28 Dec 2026 (Chief): 'Sold 4 here in 30 days, in 7 different weeks of the last 13' read as 4 sales over 7 weeks.
    Two facts instead: 'Sold 4 in the last 30 days. Sold in 7 of the last 13 weeks.' Any other wording is left as is."""
    m = _WEEKS.match(str(why).strip())
    if not m:
        return why
    n, days, wk, of, rest = m.groups()
    return f"Sold {n} in the last {days} days. Sold in {wk} of the last {of} weeks." + (f" {rest}" if rest else "")


def _why_fewer(t):
    """★ 28 Dec 2026 (Chief/Merch): when PCS < pieces sold, the row says why, same words every time, from the writer's
    parts: qty = base - coming; base = sold in 30 days capped at 4 (sold 2 -> 1). No parts in the file -> nothing (never a guess)."""
    sold, qty = t.get("sold_recent", t.get("sold30")), t.get("qty")
    if sold is None or qty is None or int(qty) >= int(sold) or t.get("base") is None:
        return ""
    bits = []
    if t.get("cap") is not None and int(sold) > int(t["cap"]):
        bits.append(f"capped at {int(t['cap'])}")
    if t.get("sold2_rule"):
        bits.append("sold 2 orders 1")
    if int(t.get("coming") or 0):
        bits.append(f"{int(t['coming'])} coming from {t.get('coming_from') or 'our other stores'}")
    out = ", ".join(bits)
    return out[:1].upper() + out[1:] if out else ""

def _assorted(t):
    """★ 28 Dec 2026 (Chief): VFL's assorted SKUs carry colour '*****'; asterisks read as a fault on a store page.
    Print the design alone, with 'Assorted colours' in grey under it."""
    nm, col = str(t.get("name") or t["design"]), str(t.get("colour") or "")
    if "*" in col or "*" in nm:
        return re.sub(r"\s*\*+.*$", "", nm).strip() or str(t["design"]), True
    return nm, False


def _rows(ts, best):
    out = []
    for i, t in enumerate(ts[:TOP], 1):
        if best:
            bars, sizes = t.get("bars") or {}, t.get("sizes") or []
            if sizes:                                  # one line a size: the size, then the barcode a manager orders by
                size = [(str(z).replace(" ", "\u00a0") + (f" · {bars[z]}" if bars.get(z) else ""), True) for z in sizes]
            else:
                size = [("One piece", True)] + ([(str(t["bar"]), False)] if t.get("bar") else [])
            why = [(t["why"], True)]
        else:
            size = [(t.get("size") or "–", True)] + ([(str(t["bar"]), False)] if t.get("bar") else [])
            w = _two_facts(t["why"])
            if int(t.get("held_here") or 0):           # the store still has some: never print "None left"
                w = w.replace(" None left.", f" {int(t['held_here'])} left.")
            why = [(w, True)] + ([(f"Last sold {_day(t['last_sold_on'])}", False)] if t.get("last_sold_on") else [])
            short = _why_fewer(t)
            if short:
                why.append((short, False))
        nm, assorted = _assorted(t)
        out.append({"i": [(str(i), True)], "piece": [(nm, True)] + ([("Assorted colours", False)] if assorted else [])
                    + ([(t["type"], False)] if t.get("type") else []),
                    "size": size, "n": [(f"{int(t['qty']):,}", True)], "why": why,
                    "vfl": [(_day(t["vfl_sent"]), True)] if t.get("vfl_sent") else [("no recent delivery seen", False)]})
    return out


def pages(rec, code):
    """[one PIL A4 page] for the store; [] when the file does not name it."""
    from PIL import Image
    import snapshots_a4 as A4
    import stock_actions_pages as SA
    st = (rec.get("stores") or {}).get(str(code))
    if not st:
        return []
    W, M = A4.PAGE_W - 2 * A4.PRINT_MARGIN, A4.PRINT_MARGIN

    def words(text, px):
        return A4._text_block(W, [(text, A4._ft(px)[0], A4.INK)], gap=6)

    def part(title, colour, ts, best, ask, px):
        ts = (ts or [])[:TOP]
        n = int(sum(float(t["qty"]) for t in ts))
        head = SA.band(W, colour, f"{title} — {n:,} pc{'' if n == 1 else 's'}")
        if not ts:
            return [A4._stack([head, words("Nothing this week.", 34)], gap=14)]
        return [A4._stack([head, words(ask, 34), _table(_rows(ts, best), BEST if best else AGAIN, W, px)], gap=14)]

    for px in (PX, 34, 30):                            # unusually long lines: smaller letters, never a cut line
        blocks = [A4._heading(W, f"{st['store']}: what to order this week",
                              f"stock as of the {pd.Timestamp(st.get('as_of') or rec['as_of']):%a %d %b} close"
                              + (f" · new lists on {pd.Timestamp(rec['next_refresh']):%a %d %b}" if rec.get("next_refresh") else ""))]
        nb = len((st.get("best") or [])[:TOP])
        pool, held = st.get("best_pool"), st.get("best_held")
        best_ask = (f"You already stock {int(held):,} of the {int(pool):,} best-selling {st.get('region') or 'region'} designs; "
                    f"here {'is the other one' if nb == 1 else f'are the other {nb}'}. Order the sizes shown."
                    if pool and held is not None else
                    "These are selling well in your region and you have none left or never had them. Order the sizes shown.")
        blocks += part("Bestsellers you don't have", BEST_BAND, st.get("best"), True, best_ask, px)
        # ★ 28 Dec (Merch + Chief): the reorder half is the top of the store's own Monday list (3+ of 13 weeks), so it is
        # framed as 'raise these first', never as a second list to compare against
        nr = len((st.get("reorder") or [])[:TOP])
        if (rec.get("reorder_from") or st.get("reorder_from") or "monday_order") == "monday_order":
            blocks += part("Order these first from your Monday list", AGAIN_BAND, st.get("reorder"), False,
                           f"{'All ' + str(nr) + ' are' if nr != 1 else 'It is'} on your Monday order. Raise {'them' if nr != 1 else 'it'} first.", px)
        else:
            blocks += part("Sold out here, order again", AGAIN_BAND, st.get("reorder"), False,
                           "You sold these steadily and have none left. Order the size shown.", px)
        blocks.append(A4._stack([words(t, 32) for t in (rec.get("orderable_note"), rec.get("window_text"),
                                                         rec.get("pieces_rule") or PIECES_RULE) if t], gap=12))
        if sum(b.height + 56 for b in blocks) - 56 <= A4.PAGE_H - 2 * M:
            break
    pg, y = Image.new("RGB", (A4.PAGE_W, A4.PAGE_H), "white"), M
    for b in blocks:
        if y + b.height > A4.PAGE_H - M:
            raise ValueError(f"store {code}: the two lists do not fit one page")
        pg.paste(b, (M, y))
        y += b.height + 56
    return [pg]


FIRST_PACK = "2027-01-04"   # ★ 27 Dec 2026 (#215): Monday packs only, the first on Mon 4 Jan (Sunday 3 Jan close's file)


def pack_pages(rec, code, asof):
    """The manager pack's call (#215, Manav 27 Dec 2026): [the page] in the pack that lands on a Monday from 4 Jan, else [].
    ORDER_PICKS_FORCE=1 draws it on any day (a no-send check build). A file that could not be read, or that is not
    the close the pack is built on (a stale week's lists), raises — the pack names it as missing, never a silent gap."""
    import os
    import stock_actions_pages as SA
    force = os.environ.get("ORDER_PICKS_FORCE", "").strip() == "1"
    day = pd.Timestamp(asof).normalize()
    if not force and (not SA.is_monday_pack(day) or day + pd.Timedelta(days=1) < pd.Timestamp(FIRST_PACK)):
        return []
    if isinstance(rec, Exception) or not rec:
        raise RuntimeError(f"order page: file not read ({rec})")
    if pd.Timestamp(rec.get("as_of") or rec.get("day")).normalize() != day:
        raise RuntimeError(f"order page: newest file is for {rec.get('as_of') or rec.get('day')}, not the {day:%d %b} close")
    return pages(rec, code)
