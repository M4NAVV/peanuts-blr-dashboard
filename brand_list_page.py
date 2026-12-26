"""One page a day for a Sabhyata, Binge or Success store: today's oldest unsold pieces to bring to the front
(26 Dec 2026, T130 step 3; Merch's brand settings, Manav #208 "start 1–3").

The pieces come ready-made from the data platform (peanuts-data brand_settings.py → brand_lists_<day>.json in Drive
"Data platform checks"), written only while a brand's lists are switched on. This module only reads and draws.

★ item_name is printed AS IT IS: these brands fill colour and size differently from VFL, so nothing is split out.
★ No file = every brand is off = no page, quietly. A file for ANOTHER day is the same: a brand switched off must not
  keep getting its last list. A Drive that cannot be READ is not "off": the page says so.
★ Nothing calls this yet: who receives it is Manav's to say.
"""
from __future__ import annotations

import json
import os

import pandas as pd

PREFIX = "brand_lists_"
FORMAT = 1
ASK = "Find these pieces and put them at the front. Tell us any you cannot find."
BAND = (226, 214, 240)                                 # the packs' "Push on the floor" colour: the same job


def load(day):
    """The record for `day`, None when no brand is switched on that day, or an Exception saying why it can't be read."""
    local = os.environ.get("BRAND_LISTS_FILE", "").strip()                     # a local record (samples / dry runs)
    if local:
        try:
            with open(local) as fh:
                rec = json.load(fh)
        except Exception as e:
            return e
    else:
        import stock_actions_pages as SA
        rec = SA.load(PREFIX)
        if isinstance(rec, RuntimeError) and "no stock actions file yet" in str(rec):
            return None
        if isinstance(rec, Exception):
            return rec
    if int(rec.get("format") or 0) != FORMAT:
        return ValueError(f"brand list format {rec.get('format')} is not one this page knows")
    if pd.Timestamp(rec["day"]) != pd.Timestamp(day):
        print(f"brand lists: newest file is {rec['day']}, not {pd.Timestamp(day):%Y-%m-%d}; no page")
        return None
    return rec


def _pcs(n):
    return f"{int(n):,} pc" + ("" if int(n) == 1 else "s")


COLS = (("i", "#", 84, "r"), ("bar", "BARCODE", 372, "l"), ("item", "ITEM", 0, "l"), ("n", "PCS", 120, "r"),
        ("mrp", "MRP", 210, "r"), ("arr", "ARRIVED", 300, "r"), ("days", "DAYS IN\nSTORE", 186, "r"))   # 0 = the rest
ROW_PX, HEAD_PX, PAD = 42, 34, 14


def _wrap(d, text, font, width):
    """Lines that all fit `width`; a word longer than a line is broken, so nothing is ever cut or printed over."""
    out, line = [], ""
    for w in text.split():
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


def _table(rows, W, px=ROW_PX):
    """The list, item names in full on as many lines as they need (the packs' own table keeps one line per row)."""
    from PIL import Image, ImageDraw
    import snapshots_a4 as A4
    reg, _ = A4._ft(px)
    _, hb = A4._ft(HEAD_PX)
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    cols = [(k, h, w or W - sum(c[2] for c in COLS), al) for k, h, w, al in COLS]
    lh, hh = sum(reg.getmetrics()), sum(hb.getmetrics())
    cells = [[_wrap(d, r[k], reg, w - 2 * PAD) for k, _, w, _ in cols] for r in rows]
    heights = [max(len(c) for c in r) * lh + 2 * PAD for r in cells]
    top = 2 * hh + 2 * PAD
    img = Image.new("RGB", (W, top + sum(heights)), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, top], fill=(219, 238, 244))

    def put(lines, x, y, w, al, font, step):
        for t in lines:
            d.text((x + w - PAD if al == "r" else x + PAD, y), t, font=font, fill=A4.INK, anchor="ra" if al == "r" else "la")
            y += step

    x = 0
    for _, h, w, al in cols:
        ls = h.split("\n")
        put(ls, x, PAD + (2 - len(ls)) * hh, w, al, hb, hh)
        x += w
    y = top
    for i, (r, ht) in enumerate(zip(cells, heights)):
        if i % 2:
            d.rectangle([0, y, W, y + ht], fill=(247, 249, 250))
        x = 0
        for c, (_, _, w, al) in zip(r, cols):
            put(c, x, y + PAD, w, al, reg, lh)
            x += w
        y += ht
        d.line([(0, y - 1), (W, y - 1)], fill=(205, 210, 214), width=2)
    d.rectangle([0, 0, W - 1, img.height - 1], outline=(170, 176, 181), width=2)
    return img


def pages(rec, code):
    """[PIL A4 pages] for one store: one page as the engine sends 20 pieces; [] when the store has no list."""
    from PIL import Image
    import snapshots_a4 as A4
    import stock_actions_pages as SA
    W, M = A4.PAGE_W - 2 * A4.PRINT_MARGIN, A4.PRINT_MARGIN

    def page(blocks, title, sub=""):
        pg = Image.new("RGB", (A4.PAGE_W, A4.PAGE_H), "white")
        y = M
        for b in [A4._heading(W, title, sub)] + blocks:
            if y + b.height > A4.PAGE_H - M:
                raise ValueError(f"store {code}: the list does not fit its page")
            pg.paste(b, (M, y))
            y += b.height + 30
        return pg

    def words(text, px):
        return A4._text_block(W, [(text, A4._ft(px)[0], A4.INK)], gap=6)

    if rec is None:
        return []
    if isinstance(rec, Exception):
        return [page([A4._caption(W, "Stock list", f"could not be read today ({type(rec).__name__})")], "Your stock list")]
    st = (rec.get("stores") or {}).get(str(code))
    if not st or not st.get("today"):
        return []
    rows = [{"i": str(i), "bar": str(t.get("barcode") or "–"), "item": " ".join(str(t.get("item_name") or "–").split()),
             "n": f"{int(float(t['qty'])):,}", "mrp": "–" if not t.get("rsp") else f"₹{inr(t['rsp'])}",
             "arr": "–" if not t.get("arrived") else f"{pd.Timestamp(t['arrived']):%d %b %Y}", "days": f"{int(t['days']):,}"}
            for i, t in enumerate(st["today"], 1)]
    n = sum(float(t["qty"]) for t in st["today"])
    brand = str(st.get("group") or "").title()
    more = max(float(st.get("waiting_pcs") or 0) - n, 0)       # waiting_pcs counts today's pieces too (the whole list)
    room = A4.PAGE_H - 2 * M - 560                            # what the heading, band, ask and last line leave
    table = next((t for t in (_table(rows, W, px) for px in (ROW_PX, 38, 34, 30)) if t.height <= room), None)
    if table is None:
        raise ValueError(f"store {code}: {len(rows)} lines do not fit one page")
    return [page([SA.band(W, BAND, f"Oldest unsold pieces — {_pcs(n)}"), words(ASK, 40), table,
                  words(f"{_pcs(more)} more are waiting after these. A piece leaves the list once it is sold or has left the store.", 36)],
                 f"{brand} {st['store']}: {_pcs(n)} to bring to the front today",
                 f"stock as of the {pd.Timestamp(st['as_of']):%a %d %b} close")]


def inr(v):
    s = str(int(round(float(v))))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while head:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(parts + [tail])
