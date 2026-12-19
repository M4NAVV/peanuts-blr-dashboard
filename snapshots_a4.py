"""The morning snapshot, reflowed onto A4 for the manager to PRINT and brief from.

Manav, 23 Aug: *"we use these manager snapshots and reformat them into
something … formatted properly so that its printable for an A4 sheet, which the
manager can print every morning while briefing the team … the 2-3 pointers u are
writing at the bottom of the sheet, we need to give them an elaborate version of
it. all of this to be done in the same a4 printable sheet."*

★★ THIS MODULE ADDS. IT DOES NOT EDIT. `snapshots.py`, `app.py` and
`portfolio_pdf.py` are untouched — he said the morning set may be reverted to,
so the A4 sheet is a second entry point that READS the same functions rather
than a rewrite of them. Every figure here comes from `snapshots.py`, so the
printed sheet and the WhatsApp image can never disagree.

WHAT IS DIFFERENT FROM THE PNG
  · A real page. A4 portrait at 300 dpi, saved as PDF at the exact paper size,
    so "Print" gives a sheet rather than a scaled-down screenshot. The PNG is
    one tall image built for pinch-zooming on a phone; on paper it prints as a
    postage stamp.
  · The four columns that never change — DATE, Region, STORE CODE, LOCATION —
    are stated ONCE under the title instead of thirty-two times down the page.
    Nothing is removed; the same facts are on the sheet. What it buys is width,
    and width is what pays for type a manager can read standing up. Set
    `LIFT_CONSTANT_COLS = False` to print them in the table as before.
  · The two or three pointers at the foot become a full briefing — see
    `briefing()`. Same discipline as the PNG's notes: every line names
    something the STORE did and something it can do. Nothing outside the store
    is ever offered as a reason.
"""
from __future__ import annotations

import io

import pandas as pd
from PIL import Image, ImageDraw

import portfolio_pdf as PP
import snapshots as SN

# --- the sheet ------------------------------------------------------------- #
# A4 portrait, 300 dpi. The page is SAVED at this pixel size against a declared
# A4 point size, so the PDF is true 210x297mm and never resampled — the same
# rule `portfolio_pdf.save_pages` follows, and the reason the pack prints sharp.
DPI = 300
PAGE_PT_W, PAGE_PT_H = 595.276, 841.890
PAGE_W = int(round(PAGE_PT_W / 72 * DPI))          # 2480
PAGE_H = int(round(PAGE_PT_H / 72 * DPI))          # 3508
MARGIN = int(round(12 / 25.4 * DPI))               # 12 mm — inside every printer
CONTENT_W = PAGE_W - 2 * MARGIN

INK = (0, 0, 0)
SUB = (90, 90, 90)
RULE = (185, 185, 185)

# Columns that identify the store rather than describe a row. Constant on a
# per-store sheet, so they are stated once. See the module docstring.
LIFT_CONSTANT_COLS = True
IDENTITY_COLS = ("DATE", "Region", "STORE CODE", "LOCATION", "Master Location")

# Table type is fitted between these, by width AND by height (see `_fit`).
FONT_MIN, FONT_MAX = 15, 34

# ★ THE ONE REAL TRADE ON THIS SHEET, AND IT IS HIS TO MAKE.
# Nothing is removed either way — the same rows, cards and measures print. What
# changes is the type size, and therefore the page count. Measured on Agartala
# (30 table rows, both periods):
#   COMPACT = False   3 pages, table type 8.2pt   ← default, reads standing up
#   COMPACT = True    2 pages, table type 5.3pt   ← fits two sheets, needs a desk
# The house print target is ~7pt (see the print-quality rule), so the default
# clears it and COMPACT does not. Flip it if paper matters more than the read.
COMPACT = False

NOTE_HEAD_PX = 40
NOTE_BODY_PX = 33
NOTE_COLS = 2


def _ft(px):
    return PP._ft(px)


def _h(font):
    a, d = font.getmetrics()
    return a + d


# --------------------------------------------------------------------------- #
#  Table fitting                                                               #
# --------------------------------------------------------------------------- #

def _lift_constants(drv):
    """(table without its constant identity columns, [(name, value), …])."""
    if not LIFT_CONSTANT_COLS:
        return drv, []
    keep, lifted = [], []
    for c in drv.columns:
        v = drv[c].astype(str).str.strip()
        v = v[v.ne("") & v.ne("nan") & v.ne("None")]
        if c in IDENTITY_COLS and v.nunique() <= 1:
            lifted.append((c, v.iloc[0] if len(v) else ""))
        else:
            keep.append(c)
    return drv[keep], lifted


# ★ THIS MODULE SETS ITS OWN COLUMN CEILING, ON PURPOSE.
# `portfolio_pdf.COL_CAP` is 520px, sized for the report pack's type. The
# Division cell here now carries the folded Twamev sections — "WOMEN · CROP TOP
# LEHENGA" — and at the larger sizes the fitter tries, Fairfield's Division
# column measures 529px and would spill 9px into the column beside it.
# Re-widening AFTER the measure keeps this file standalone: it needs nothing
# from `portfolio_pdf` that is not already committed, so it can ship on its own.
CEILING = 1100


def _measure(drv, money, pct, sign, px, num=(), whole=()):
    m = PP._measure_table(drv, money=money, pct=pct, sign=sign, num=num,
                          whole=whole,
                          font_px=px, header_px=max(int(px * 0.88), 12))
    scratch = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for j in range(len(m["cols"])):
        data_w = max((scratch.textlength(m["txt"][i][j], font=m["bold"])
                      for i in range(len(m["txt"]))), default=0)
        want = min(int(data_w) + 2 * PP.PAD_X, CEILING)
        if want > m["col_w"][j]:
            m["col_w"][j] = want
    m["W"] = sum(m["col_w"])
    return m


def _fit(tables, money_of, pct, max_w, max_h=None, side_by_side=False,
         stacked_pairs=False):
    """Largest type at which every table fits `max_w`, and the pair fits `max_h`.

    ★ SIDE BY SIDE MEASURES THE TALLER, NOT THE SUM. The month and the year sit
    in two columns on one sheet, so what has to clear the page is whichever of
    them is longer — adding them would size the type for a page twice as tall
    as the one being printed.

    ★ FITTED TOGETHER, NOT SEPARATELY. The month and the year sit on one sheet;
    sizing them independently would print the same six columns at two different
    sizes on one page, which reads as a mistake even when both are legible.
    """
    def total(px):
        ms = [_measure(d, money_of(k), pct,
                       ["Shortfall", "Gain"] + list(pct), px)
              for k, d in tables]
        w = max(m["W"] for m in ms)
        each = [m["head_h"] + m["row_h"] * len(d)
                for (k, d), m in zip(tables, ms)]
        if stacked_pairs:            # [d,u,d,u] -> two columns of two
            cols = [each[0] + each[1], each[2] + each[3]] if len(each) == 4 else each
            h = max(cols)
        else:
            h = max(each) if side_by_side else sum(each)
        return ms, w, h

    lo, hi, best = FONT_MIN, FONT_MAX, None
    while lo <= hi:
        mid = (lo + hi) // 2
        ms, w, h = total(mid)
        if w <= max_w and (max_h is None or h <= max_h):
            best = (ms, mid)
            lo = mid + 1
        else:
            hi = mid - 1
    if best is None:
        best = (total(FONT_MIN)[0], FONT_MIN)
    return best


# --------------------------------------------------------------------------- #
#  Blocks                                                                      #
# --------------------------------------------------------------------------- #

def _text_block(width, runs, gap=10):
    """[(text, font, ink)] stacked, wrapped to `width`."""
    scratch = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    lines = []
    for text, font, ink in runs:
        for ln in (PP._wrap(scratch, text, font, width) if text else [""]):
            lines.append((ln, font, ink))
    H = sum(_h(f) for _, f, _ in lines) + gap * max(len(lines) - 1, 0)
    img = Image.new("RGB", (width, max(H, 1)), (255, 255, 255))
    d = ImageDraw.Draw(img)
    y = 0
    for ln, f, ink in lines:
        d.text((0, y), ln, font=f, fill=ink)
        y += _h(f) + gap
    return img


def _heading(width, text, sub=""):
    _, b = _ft(46)
    s, _u = _ft(28)
    runs = [(text, b, INK)] + ([(sub, s, SUB)] if sub else [])
    body = _text_block(width, runs, gap=8)
    img = Image.new("RGB", (width, body.height + 16), (255, 255, 255))
    img.paste(body, (0, 0))
    ImageDraw.Draw(img).line([(0, body.height + 10), (width, body.height + 10)],
                             fill=RULE, width=2)
    return img


def _note_section(width, head, paras):
    _, hb = _ft(NOTE_HEAD_PX)
    body, _u = _ft(NOTE_BODY_PX)
    runs = [(head, hb, INK)]
    for p in paras:
        runs.append((p, body, INK))
    blk = _text_block(width, runs, gap=9)
    out = Image.new("RGB", (width, blk.height + 30), (255, 255, 255))
    out.paste(blk, (0, 0))
    return out


# --------------------------------------------------------------------------- #
#  Page assembly                                                               #
# --------------------------------------------------------------------------- #

class _Sheet:
    """Pages of a fixed A4 — or, for the morning image, one page as tall as it
    needs to be.

    ★ THE A4 CONSTRAINT IS THE PDF'S, NOT THE IMAGE'S. Manav, 28 Aug: *"for the
    png images, not necessary to stick to the a4 constraint, thats only
    important for the pdfs."* That resolves a real conflict: with four tables
    and the Twamev sections spliced in, fitting a fixed page dropped the type to
    3.6pt or silently dropped the Twamev breakdown to keep it legible. An image
    has no page to overflow, so it keeps every line at a readable size and
    simply grows. The PDF still paginates exactly as before.
    """

    TALL = PAGE_H * 4          # working canvas for the unbounded case

    def __init__(self, store, asof, context, bounded=True, footer=True):
        self.store, self.asof, self.context = store, asof, context
        self.bounded = bounded
        # `footer` is True for every live caller. The store and the date it is
        # as of are already in the title, so on a sheet that is fighting for
        # room the footer is the one band that repeats rather than informs.
        self.footer = footer
        self.pages, self._img, self._y = [], None, 0

    def _page_h(self):
        return PAGE_H if self.bounded else self.TALL

    def _new(self):
        self._img = Image.new("RGB", (PAGE_W, self._page_h()), (255, 255, 255))
        self._y = MARGIN
        self.pages.append(self._img)
        if len(self.pages) > 1:
            self.put(_heading(CONTENT_W,
                              f"{self.store} — morning briefing (continued)",
                              self.context))

    def room(self):
        return (self._page_h() - MARGIN - self._foot_h() - self._y)

    def _foot_h(self):
        """Height reserved below the content for the footer band."""
        return int(round(9 / 25.4 * DPI)) if self.footer else 0

    def put(self, img, gap=26):
        if self._img is None or img.height > self.room():
            self._new()
        self._img.paste(img, (MARGIN + (CONTENT_W - img.width) // 2, self._y))
        self._y += img.height + gap

    def _footers(self):
        f, _ = _ft(24)
        n = len(self.pages)
        if not self.footer:
            if not self.bounded:
                end = self._y + MARGIN
                self.pages = [p.crop((0, 0, PAGE_W, min(end, p.height)))
                              for p in self.pages]
            return
        if not self.bounded:
            # crop the working canvas to what was actually drawn, then foot it
            end = self._y + MARGIN + _h(f) + 14
            self.pages = [p.crop((0, 0, PAGE_W, min(end, p.height)))
                          for p in self.pages]
        for i, p in enumerate(self.pages, 1):
            d = ImageDraw.Draw(p)
            y = p.height - MARGIN - _h(f)
            d.line([(MARGIN, y - 14), (PAGE_W - MARGIN, y - 14)], fill=RULE, width=2)
            d.text((MARGIN, y), f"{self.store} · as of {self.asof:%d %b %Y}",
                   font=f, fill=SUB)
            # A one-sheet document does not need telling it is page one of one.
            if n > 1:
                t = f"Page {i} of {n}"
                d.text((PAGE_W - MARGIN - d.textlength(t, font=f), y), t,
                       font=f, fill=SUB)

    def png(self, page=0):
        """One composed page as PNG bytes.

        ★ THE MORNING SET SENDS IMAGES, NOT PDFs. Manav, 28 Aug: the report
        images should carry this layout rather than the old stacked one, while
        still downloading as PNGs. The page is already composed as a PIL image
        for the PDF path, so this is the same pixels saved differently — the two
        outputs cannot drift, because there is only one layout.
        """
        self._footers()
        buf = io.BytesIO()
        self.pages[page].save(buf, format="PNG", optimize=True)
        return buf.getvalue()

    def images(self):
        """The finished pages — footed and cropped exactly as `pdf()` writes
        them — so two reports can be bound into one PDF (`pages_pdf`)."""
        self._footers()
        return list(self.pages)

    def pdf(self):
        return pages_pdf(self.images())


def pages_pdf(pages):
    """PIL pages → one PDF at the A4 resolution every sheet here is drawn at."""
    buf = io.BytesIO()
    pages[0].save(buf, "PDF", save_all=True, append_images=pages[1:],
                  resolution=PAGE_W * 72.0 / PAGE_PT_W)
    return buf.getvalue()


# --------------------------------------------------------------------------- #
#  The briefing — the elaborate version of the PNG's two or three pointers      #
# --------------------------------------------------------------------------- #
# ★ SAME DISCIPLINE AS `snapshots.coaching_lines`, AT LENGTH. Every paragraph
# names something the store DID and something it can DO, and the arithmetic is
# always shown so a manager can repeat it to the floor without taking it on
# faith. Nothing outside the store — no market, no weather, no footfall — is
# ever offered as a reason: a manager handed an external cause has been handed a
# reason to do nothing.

def _rs(v, unit=None):
    if v is None:
        return "—"
    return SN._money(v, unit or SN._unit_for([v]))


def _n(v, dp=0):
    return f"{v:,.{dp}f}"


def _settled_day(L, df, store):
    """The last day with real bills — the night fill carries takings but no
    bill numbers, so the newest date would print a nil basket."""
    d = df[df[L.COL_STORE_LABEL] == store]
    s = d[d[L.COL_BILL_UID].notna()]["date"]
    return s.max() if len(s) else None


def _accessory_price(L, df, asof, store):
    """The store's own average accessory price, for valuing an attach."""
    cur, _ = L.report_frames(df, "MTD", asof=asof)
    d = cur[cur[L.COL_STORE_LABEL] == store]
    if d.empty:
        return None
    acc = d[d[L.COL_DIVISION].astype(str).str.upper().str.contains("ACCESSOR",
                                                                   na=False)]
    u = L.sold_units(acc)          # pieces net of returns, as everywhere
    return float(acc[L.COL_AMOUNT].sum()) / u if u else None


def _movers(drv, types, worst=True, n=3):
    """The detail lines that lost (or gained) the most money this period."""
    col = "Shortfall"
    if col not in drv.columns:
        return []
    d = drv.assign(_t=list(types))
    d = d[d["_t"] == "store"].copy()
    d[col] = pd.to_numeric(d[col], errors="coerce")
    d = d[d[col].notna()]
    d = d[d[col] < 0] if worst else d[d[col] > 0]
    d = d.sort_values(col, ascending=worst).head(n)
    out = []
    for _, r in d.iterrows():
        out.append((str(r.get("Brand", "")).strip(),
                    str(r.get("Division", "")).strip(),
                    float(r[col]),
                    pd.to_numeric(r.get("Degrowth %"), errors="coerce")))
    return out


# ★ SEVEN POINTS, EACH ONE AN INSTRUCTION. Manav, 23 Aug: *"no more than 7
# points. and the points to be very easy to understand and act on."*
#
# So every point LEADS WITH THE ACTION, in the headline, with a number in it.
# The evidence follows underneath in one or two short sentences. A manager
# should be able to read only the seven bold lines aloud and have given a
# complete briefing; the body is there for the questions that come back.
#
# Points that have no data drop out rather than print an empty heading — a
# store with no target, or none of the core garments, simply gets fewer.
MAX_POINTS = 7

# ★ THE POINTS PAGE IS OFF. Manav, 26 Aug: *"scrap the pointers page, we only
# want the first page with all the data points. the pointers we will work on
# afterwards."* The sheet is ONE page of numbers. `briefing_points` and
# `_point_block` below are left whole and working — turning this back on is the
# only thing needed to get the second page back.
INCLUDE_BRIEFING = False


def briefing_points(L, df, asof, store, code=None, ff=None, targets=None):
    """[(action headline, supporting sentence), …] — at most MAX_POINTS."""
    asof = pd.Timestamp(asof)
    ff = ff or {}
    targets = SN._targets_for(asof) if targets is None else targets

    k = SN.store_kpis(L, df, asof, "MTD", store)
    tp = SN.target_progress(L, asof, "MTD", store, code,
                            achieved=k["ty"]["sale"], targets=targets)
    kp = SN.period_kpis(L, df, asof, store, ff, code)
    att = SN.attach_rate(L, df, asof, "MTD", store)
    drv, types = L.degrowth_drivers(df, asof=asof, kind="MTD",
                                    only_declining=False, stores_only=[store],
                                    products_under="every",
                                    top_products=DRIVER_DIVISIONS,
                                    level="division", both_ways=True)
    ty, ly = k["ty"], k["ly"]
    days = max(tp["days_left"], 1)
    out = []

    # 1 ─ the number for the rest of the month -------------------------------
    if tp["target"] and tp["per_day"]:
        proj = tp["avg_day"] * (tp["elapsed"] + tp["days_left"])
        out.append((
            f"Take {_rs(tp['per_day'])} a day for the {tp['days_left']} days left",
            f"You were asked for {_rs(tp['target'])} and have {_rs(tp['achieved'])} "
            f"— {_n(tp['ach_pct'], 0)}% with {_n(tp['pace_pct'] or 0, 0)}% of the "
            f"month gone. Carry on at today's {_rs(tp['avg_day'])} a day and you "
            f"finish at {_rs(proj)}, {_rs(tp['target'] - proj)} short."))
    elif tp["target"]:
        out.append((
            f"Target is covered — hold {_rs(tp['avg_day'])} a day",
            f"{_rs(tp['achieved'])} taken against {_rs(tp['target'])} asked. "
            f"Everything from here is on top of it."))
    else:
        out.append((
            f"No target set this month — you are {_n(k['move'] / ly['sale'] * 100, 1) if ly['sale'] else '—'}% on last year",
            f"{_rs(ty['sale'])} against {_rs(ly['sale'])}. Ask for the month's "
            f"target so the sheet can tell you whether that is enough."))

    # 2 ─ the driver carrying the shortfall -----------------------------------
    split = sorted([("bills", "the number of bills you write", k["d_bills"]),
                    ("abs", "the number of pieces on each bill", k["d_abs"]),
                    ("asp", "the price of each piece", k["d_asp"])],
                   key=lambda x: x[2])
    which, phrase, val = split[0]
    if val < 0:
        was = {"bills": f"{_n(ty['bills'])} bills against {_n(ly['bills'])}",
               "abs": f"{_n(ty['abs'], 2)} pieces a bill against {_n(ly['abs'], 2)}",
               "asp": f"Rs {_n(ty['asp'])} a piece against Rs {_n(ly['asp'])}"}[which]
        out.append((
            f"The money is going out through {phrase} — {_rs(abs(val))}",
            f"{was}. The other two are steadier, so fixing them alone will not "
            f"close the month."))

    # 3 ─ the ask, in bills a day ---------------------------------------------
    # ★ THE ASK IS THE TARGET, NOT LAST YEAR. Point 1 states the target in
    # rupees a day; this one states the SAME ask in the only currency a floor
    # can act on. Sizing it off the year-on-year gap instead put two different
    # demands on one page — Agartala read "Rs 1.68 L a day" above "4 more bills
    # a day", and four bills is a fifth of what Rs 1.68 L needs.
    goal = tp["balance"] if (tp["target"] and tp["balance"] and tp["balance"] > 0) \
        else (abs(k["move"]) if k["move"] < 0 else 0)
    if goal > 0 and ty["abv"]:
        per = max(goal / ty["abv"] / days, 1)
        ly_gap = abs(k["move"]) if k["move"] < 0 else 0
        also = ""
        if ly_gap and tp["target"] and abs(ly_gap - goal) > ty["abv"]:
            also = (f" Just to match last year is "
                    f"{_n(max(ly_gap / ty['abv'] / days, 1))} a day.")
        out.append((
            f"Write {_n(per)} more bills a day",
            f"That covers {_rs(goal)} at the Rs {_n(ty['abv'])} you already "
            f"average on a bill. Not a better bill — the same bill, more "
            f"often.{also}"))

    # 4 ─ the line to put in front --------------------------------------------
    lose = _movers(drv, types, worst=True, n=1)
    if lose:
        b, dv, v, pc = lose[0]
        out.append((
            f"Put {b} {dv} in front of the customer — it is {_rs(abs(v))} behind",
            f"{_n(abs(pc), 0)}% down on last year and the single biggest line "
            f"losing money this month." if pd.notna(pc) else
            f"The single biggest line losing money this month."))

    # 5 ─ the line that is working --------------------------------------------
    gain = _movers(drv, types, worst=False, n=1)
    if gain:
        b, dv, v, pc = gain[0]
        out.append((
            f"Do more of what is working on {b} {dv} — it is {_rs(v)} up",
            f"{_n(pc, 0)}% ahead of last year. Whatever the floor is doing on "
            f"this one, ask them and repeat it." if pd.notna(pc) else
            f"Ahead of last year. Ask the floor what they are doing and repeat it."))

    # 6 ─ the second piece -----------------------------------------------------
    t = kp["MTD"]["ty"]
    if t["bills"] and t["single"] and ty["asp"]:
        gain10 = t["single"] * 0.10 * ty["asp"]
        out.append((
            f"Add a second piece to 1 in 10 single-item bills — {_rs(gain10)}",
            f"{_n(t['single'])} of your {_n(t['bills'])} bills this month left "
            f"with one piece. Ten in every hundred of those taking a second at "
            f"your Rs {_n(ty['asp'])} a piece is {_rs(gain10)}."))

    # 7 ─ accessories ----------------------------------------------------------
    a_t, a_l = att.get("ty"), att.get("ly")
    if a_t and a_t["bills"]:
        ap = _accessory_price(L, df, asof, store)
        if ap and a_t["rate"] < 0.25:
            more = (0.25 - a_t["rate"]) * a_t["bills"]
            out.append((
                f"Attach an accessory to {_n(more)} more garment bills — "
                f"{_rs(more * ap)}",
                f"Only {_n(a_t['with'])} of {_n(a_t['bills'])} saree, lehenga "
                f"and sherwani bills took one — {_n(a_t['rate'] * 100, 0)}%"
                + (f", against {_n(a_l['rate'] * 100, 0)}% last year" if a_l else "")
                + f". The customer is already buying the garment."))
        else:
            out.append((
                f"Hold the accessory habit — {_n(a_t['rate'] * 100, 0)}% of "
                f"garment bills take one",
                f"{_n(a_t['with'])} of {_n(a_t['bills'])} saree, lehenga and "
                f"sherwani bills"
                + (f", against {_n(a_l['rate'] * 100, 0)}% last year" if a_l else "")
                + ". This one is purely a habit on the floor."))

    return out[:MAX_POINTS]


def _point_block(width, n, headline, body):
    """One numbered instruction: the action in bold, the evidence under it."""
    num_f = _ft(52)[1]
    head_f = _ft(50)[1]
    body_f = _ft(42)[0]
    gutter = 96
    scratch = ImageDraw.Draw(Image.new("RGB", (1, 1)))

    tw = width - gutter
    hl = PP._wrap(scratch, headline, head_f, tw)
    bl = PP._wrap(scratch, body, body_f, tw) if body else []
    H = (sum(_h(head_f) + 6 for _ in hl) + (10 if bl else 0)
         + sum(_h(body_f) + 6 for _ in bl) + 34)
    img = Image.new("RGB", (width, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    d.text((0, 2), str(n), font=num_f, fill=SUB)
    y = 0
    for ln in hl:
        d.text((gutter, y), ln, font=head_f, fill=INK)
        y += _h(head_f) + 6
    y += 10 if bl else 0
    for ln in bl:
        d.text((gutter, y), ln, font=body_f, fill=(60, 60, 60))
        y += _h(body_f) + 6
    return img


# --------------------------------------------------------------------------- #
#  The six-KPI grid, at print scale                                            #
# --------------------------------------------------------------------------- #
# A print copy of `snapshots._kpi_grid` WITHOUT its short note block — the notes
# are the whole back of this sheet now. The KPI arithmetic, the labels, the
# good/bad direction and the DAY/MTD/YTD spine are all read from `snapshots`,
# so the two documents cannot drift apart.

def _kpi_grid_a4(kpis, width, label_px=24, value_px=40, sub_px=21, per_px=26):
    # The four defaults ARE the live sheet, so every existing caller draws
    # exactly what it drew before. They are arguments only so the one-page
    # experiment can size this grid like the card strips above it.
    lab_f, _ = _ft(label_px)
    _, val_b = _ft(value_px)
    sub_f, _ = _ft(sub_px)
    per_f, per_b = _ft(per_px)

    per_w, gap = 64, SN.CARD_GAP
    spec = SN._KPI_SPEC
    n = len(spec)
    cw = (width - per_w - gap * n) // n
    lh, vh, sh = _h(lab_f), _h(val_b), _h(sub_f)
    # ★ ROOM FOR A TWO-LINE SUB — the bills pill spells itself out now.
    _subs = max(len(str(SN._fmt_kpi(w, kpis[SN.PERIODS[0]]["ty"],
                                    kpis[SN.PERIODS[0]]["ly"])[1]).split("\n"))
                for w, _l, _g in spec)
    row_h = SN.CARD_PAD_Y * 2 + lh + vh + sh * _subs + 10

    H = len(SN.PERIODS) * (row_h + gap) - gap
    img = Image.new("RGB", (width, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    y = 0
    for kind in SN.PERIODS:
        k = kpis[kind]
        t, l = k["ty"], k["ly"]
        img.paste(SN._period_spine(kind, per_b, per_w - gap, row_h), (0, y))
        for i, (which, label, good) in enumerate(spec):
            x = per_w + i * (cw + gap)
            d.rectangle([x, y, x + cw - 1, y + row_h - 1],
                        fill=SN.CARD_BG, outline=SN.CARD_EDGE)
            head, sub = SN._fmt_kpi(which, t, l)
            cur_v, ly_v = SN._kpi_pair(which, t, l)
            ink = SN.KPI_INK
            if cur_v is not None and ly_v is not None and ly_v:
                ink = SN.KPI_GOOD if (cur_v - ly_v) * good >= 0 else SN.KPI_BAD
            d.text((x + SN.CARD_PAD_X, y + SN.CARD_PAD_Y), label,
                   font=lab_f, fill=SN.SUB_INK)
            d.text((x + SN.CARD_PAD_X, y + SN.CARD_PAD_Y + lh + 2), head,
                   font=val_b, fill=ink)
            for _i, _ln in enumerate(str(sub).split("\n")):
                d.text((x + SN.CARD_PAD_X,
                        y + SN.CARD_PAD_Y + lh + vh + 8 + _i * sh), _ln,
                       font=sub_f, fill=SN.SUB_INK)
        y += row_h + gap
    return img


# --------------------------------------------------------------------------- #
#  Two-column flow for the briefing                                            #
# --------------------------------------------------------------------------- #

def _put_two_col(sheet, blocks, gap=70):
    """Flow the briefing into two columns.

    ★ THE LAST PAGE IS BALANCED, NOT FILLED. Pouring what is left down the left
    column and stopping leaves half a sheet white — on Grand Kamraj Road that
    was four sections in the left half of an otherwise empty page. So when the
    remainder fits inside one column, it is split across both by height and the
    page reads as though it was meant to end there.
    """
    col_w = (CONTENT_W - gap) // 2
    i, guard = 0, 0
    while i < len(blocks) and guard < 400:
        guard += 1
        if sheet._img is None or sheet.room() < 320:
            sheet._new()
        top, avail = sheet._y, sheet.room()
        rem = sum(b.height for b in blocks[i:])
        half = rem / 2 if rem <= avail else avail
        started, bottom = i, top
        for col, cap in ((0, top + min(half, avail)), (1, top + avail)):
            x = MARGIN + col * (col_w + gap)
            y = top
            while i < len(blocks) and y + blocks[i].height <= cap:
                sheet._img.paste(blocks[i], (x, y))
                y += blocks[i].height
                i += 1
            bottom = max(bottom, y)
        if i == started:
            # Taller than a whole column. It has to go somewhere, so it goes
            # here rather than looping forever on a page it can never fill.
            sheet._img.paste(blocks[i], (MARGIN, top))
            bottom = max(bottom, top + blocks[i].height)
            i += 1
        sheet._y = bottom + 20


# --------------------------------------------------------------------------- #
#  The sheet                                                                   #
# --------------------------------------------------------------------------- #
# TWO SHEETS OF PAPER, AND THEY DIVIDE THE WORK:
#   Page 1  the numbers — the ask, both periods' drivers, the six measures
#   Page 2  the briefing — what to say about them on the floor
# Everything on page 1 except the two tables has a height that does not depend
# on the type size, so those are built and measured FIRST and the tables are
# then fitted into exactly what is left. Guessing that budget (an earlier
# version did) printed the tables three sizes smaller than the page could carry
# and still spilled onto a third sheet.


def _stack(imgs, gap=16):
    """Glue blocks into one, so a page break can never fall between them."""
    imgs = [i for i in imgs if i is not None]
    w = max(i.width for i in imgs)
    out = Image.new("RGB", (w, sum(i.height for i in imgs) + gap * (len(imgs) - 1)),
                    (255, 255, 255))
    y = 0
    for i in imgs:
        out.paste(i, (0, y))
        y += i.height + gap
    return out


def _widen(m, target_w):
    """Spread a table across the full measure once its type size is settled.

    Fitting by height leaves a six-column table sitting in half the page with
    white either side, which on paper reads as a mistake. The columns keep
    their proportions; only the slack is shared out.
    """
    if m["W"] >= target_w or m["W"] <= 0:
        return m
    extra = target_w - m["W"]
    w = m["col_w"]
    add = [extra * c // m["W"] for c in w]
    add[-1] += extra - sum(add)
    m["col_w"] = [a + b for a, b in zip(w, add)]
    m["W"] = sum(m["col_w"])
    return m


def _caption(width, text, sub=""):
    """A compact section label — the big rule-and-subtitle heading eats the
    very height the tables need."""
    _, b = _ft(32)
    sf, _u = _ft(23)
    runs = [(text, b, INK)] + ([(sub, sf, SUB)] if sub else [])
    blk = _text_block(width, runs, gap=6)
    img = Image.new("RGB", (width, blk.height + 10), (255, 255, 255))
    img.paste(blk, (0, 0))
    return img


def _beside(a, b, gutter=64):
    """Two blocks in two columns, top-aligned."""
    if b is None:
        return a
    h = max(a.height, b.height)
    out = Image.new("RGB", (a.width + gutter + b.width, h), (255, 255, 255))
    out.paste(a, (0, 0))
    out.paste(b, (a.width + gutter, 0))
    return out


# --------------------------------------------------------------------------- #
#  Twamev, one level deeper                                                    #
# --------------------------------------------------------------------------- #
# Manav, 26 Aug: *"only for twamev do i want this breakdown, because for
# manyavar and mohey, the breakdown is good enough how it is right now."*
#
# TWAMEV-MEN as a single line nets +Rs 29 L on the year — and hides kurta and
# jodhpuri up Rs 45 L against suit set and sherwani down Rs 23.7 L. That is the
# offset the drivers table exists to expose, one level further down than it
# currently looks.
#
# ★ DONE BY SPLICING, NOT BY CHANGING THE DRIVERS. `loader.degrowth_drivers`
# already takes a level; it is called a second time at SECTION level and only
# Twamev's product rows are lifted out of it. The Twamev brand total and the
# store TOTAL still come from the division-level call, so every figure ties to
# the WhatsApp image exactly as before. Manyavar and Mohey are untouched.
# ★ HOW MANY DIVISIONS A BRAND GETS ON THE SHEET, by size of move. Six was
# chosen when the page was fighting for room and could hold five Twamev
# sections at best; the A4 print sheet now carries eighteen at 6.0pt, so the
# constraint that set this number is gone. At six, only 64% of the estate's
# division movement reached a row — and at the thinnest store, City Centre GHY,
# six rows carried 14% of the month. The totals were always right; what was
# missing was the line explaining them.
DRIVER_DIVISIONS = 10

TWAMEV_DETAIL = True
TWAMEV_BRAND = "Twamev"
# ★ FIVE IS FREE, SIX IS NOT. Measured against the fitter on the three stores
# where Twamev is material: at five sections the tables still set at 5.8pt —
# exactly what they read with the breakdown OFF — and at six Grand Kamraj Road
# drops to 5.3pt and M.G. Road to 5.5pt. At eight, M.G. Road was 4.1pt, which
# is not a printable size. So the detail costs nothing up to five.
TWAMEV_SECTIONS = 5
# The floor the tables must still clear once the sections are in. 5.5pt is
# below the house 7pt print target, but the sheet already sits there on the
# densest stores; this stops the Twamev detail dragging it lower still.
TWAMEV_MIN_PX = 23           # 23/300*72 = 5.5pt


# ★ AT LEAST ONE LINE PER TWAMEV DIVISION. Manav, 26 Aug: *"for twamev, why
# cant i see womens?"* Because M.G. Road barely sells it — its only womenswear
# line this month is stitched suit at Rs 12,999 falling to nil, which ranked
# eighth and went into the rollup. Ranking purely by size of move is right
# within a division and wrong across two: a manager seeing only MEN lines
# cannot tell whether womenswear is absent or merely hidden. So each division
# that traded gets its biggest mover reserved, and the rest of the cap is
# filled by size as before.
TWAMEV_PER_DIVISION = 1

# ★ BRANDS AND LINES THAT ARE NOISE IN EVERY STORE. Manav, 26 Aug: *"remove
# mebaz and output items, they are irrelevant in any store."* Measured: Mebaz
# is Rs 10.66 L across the whole year and four stores — 0.3% of the estate,
# OUTPUT ITEM is Rs 599 in one store, and Manthan is Rs 0.32 L for the year.
#   ⚠ THE STORE TOTAL IS NOT REDUCED. It stays the store's real total, so it
#   still ties to the MTD/YTD cards and to the WhatsApp image. Dropping these
#   only stops them taking a row; it never moves a figure. (The table already
#   works this way — `top_products` truncates without changing the totals.)
EXCLUDE_BRANDS = {"Mebaz", "Manthan"}
EXCLUDE_DIVISIONS = {"OUTPUT ITEM"}


def _drop_noise(base, types):
    """Remove the excluded brands and lines, and any subtotal left orphaned."""
    b = base.assign(_t=list(types)).reset_index(drop=True)
    brand = b["Brand"].astype(str).str.strip()
    div = b["Division"].astype(str).str.strip().str.upper()
    kill = brand.isin(EXCLUDE_BRANDS) | (
        (b["_t"] == "store") & div.isin({d.upper() for d in EXCLUDE_DIVISIONS}))
    b = b[~kill]
    # A brand whose only product line was excluded would otherwise keep a total
    # sitting under nothing.
    live = set(b.loc[b["_t"] == "store", "Brand"].astype(str))
    b = b[~((b["_t"] == "subtotal") & (~b["Brand"].astype(str).isin(live)))]
    return (b.drop(columns="_t").reset_index(drop=True), list(b["_t"]))


def _short_div(v):
    """TWAMEV-MEN → MEN. The Brand column beside it already says Twamev."""
    v = str(v).strip().upper()
    return v[7:] if v.startswith("TWAMEV-") else v


def _short_sec(v):
    """TWAM KURTA SET → KURTA SET."""
    v = str(v).strip().upper()
    return v[5:].strip() if v.startswith("TWAM ") else v


def _twamev_ranked(L, df, asof, kind, store):
    """(base table, its row types, Twamev's sections ranked by size of move).

    Queried ONCE. `_with_cap` then splices any number of sections in without
    going back to the loader, which is what lets the sheet try five, then four,
    then three and keep whichever still prints at a readable size.
    """
    base, btypes = L.degrowth_drivers(
        df, asof=asof, kind=kind, only_declining=False, stores_only=[store],
        products_under="every", top_products=DRIVER_DIVISIONS, level="division",
        both_ways=True)   # this sheet prints a growing table — see loader
    base, btypes = _drop_noise(base, btypes)
    if base.empty or not TWAMEV_DETAIL:
        return base, btypes, None

    b = base.assign(_t=list(btypes)).reset_index(drop=True)
    mask = (b["Brand"].astype(str) == TWAMEV_BRAND) & (b["_t"] == "store")
    if not mask.any():
        return base, btypes, None

    sec, stypes = L.degrowth_drivers(
        df, asof=asof, kind=kind, only_declining=False, stores_only=[store],
        products_under="every", top_products=10_000, level="section")
    t = sec.assign(_t=list(stypes))
    t = t[(t["Brand"].astype(str) == TWAMEV_BRAND) & (t["_t"] == "store")]
    # One section per division is the same row twice — leave those stores alone.
    if len(t) <= int(mask.sum()):
        return base, btypes, None
    ranked = t.reindex(t["Shortfall"].abs().sort_values(ascending=False).index)
    return base, btypes, ranked


def _with_cap(base, btypes, ranked, kind, cap):
    """Splice `cap` Twamev sections into the base table; 0 leaves it alone."""
    if ranked is None or cap <= 0:
        return base, btypes
    ly, ty = f"{kind} LY", f"{kind} TY"
    b = base.assign(_t=list(btypes)).reset_index(drop=True)
    mask = (b["Brand"].astype(str) == TWAMEV_BRAND) & (b["_t"] == "store")
    t = ranked
    # ★ CHOSEN BY SIZE OF MOVE, NOT BY WORST FIRST. The drivers sort ascending,
    # so taking the head would have shown Twamev's biggest LOSSES and rolled
    # kurta (+Rs 23 L) and jodhpuri (+Rs 21 L) into "other" — hiding the half of
    # the story a manager can repeat. Selection is by absolute movement; the
    # rows are then put back in the table's own worst-first order.
    ident = {c: b.loc[mask.idxmax(), c]
             for c in ("DATE", "Region", "STORE CODE", "LOCATION")}
    picked = []
    for d in dict.fromkeys(t["Division"].astype(str)):
        sub = t[t["Division"].astype(str) == d]
        for i in sub.index[:TWAMEV_PER_DIVISION]:
            if len(picked) < cap and i not in picked:
                picked.append(i)
    for i in t.index:                       # fill what is left by size of move
        if len(picked) >= cap:
            break
        if i not in picked:
            picked.append(i)
    keep = t.loc[picked].sort_values("Shortfall")
    rest = t.drop(index=picked)

    made = []
    for _, r in keep.iterrows():
        made.append({**ident, "Brand": TWAMEV_BRAND,
                     "Division": f"{_short_div(r['Division'])} · "
                                 f"{_short_sec(r['Section'])}",
                     ly: r[ly], ty: r[ty], "Shortfall": r["Shortfall"],
                     "Degrowth %": r["Degrowth %"]})
    # ★ NO ROLLUP LINE. Manav, 28 Aug: *"dont do the other sections up (2), its
    # too vague to be useful … just show defined categories, so the manager can
    # focus."* A line that says "other sections" names nothing anyone can act
    # on. With the image unbounded there is no reason to hide any of them, so
    # the PNG asks for every section and nothing is rolled up; the totals then
    # tie to the named lines because the named lines are all of them.

    idx = list(b.index[mask])
    out = pd.concat([b.iloc[:idx[0]].drop(columns="_t"),
                     pd.DataFrame(made, columns=base.columns),
                     b.iloc[idx[-1] + 1:].drop(columns="_t")], ignore_index=True)
    types = (list(btypes[:idx[0]]) + ["store"] * len(made)
             + list(btypes[idx[-1] + 1:]))
    return out, types



# --------------------------------------------------------------------------- #
#  Falling and rising, told apart                                              #
# --------------------------------------------------------------------------- #
# Manav, 28 Aug: *"the column says shortfall and degrowth, but there are a lot
# of entries which are in growth."* He is right — a +75% line under a heading
# that says "Degrowth %" is simply mislabelled, and a reader scanning the column
# has to check the sign of every row to know what they are looking at.
#
# So each period becomes TWO tables: what fell, and what grew. The headings then
# mean what they say — Shortfall / Degrowth % on one, Gain / Growth % on the
# other — and no row has to be read against a label that contradicts it.
#
# ★ EACH TABLE TOTALS ITSELF. Brand subtotals are rebuilt from the lines
# actually shown, so every figure adds up on the page rather than referring to
# rows that are now in the other table. The two totals still sum to the store's
# net movement, which is the check that they are a partition and not a filter.

def _split_drivers(drv, types, kind):
    """(falling, rising) as (frame, row_types) pairs, each totalling itself."""
    ly, ty = f"{kind} LY", f"{kind} TY"
    d = drv.assign(_t=list(types)).reset_index(drop=True)
    det = d[d["_t"] == "store"].copy()
    det["_sh"] = pd.to_numeric(det["Shortfall"], errors="coerce").fillna(0.0)
    ident = {c: (det[c].iloc[0] if len(det) else "")
             for c in det.columns if c in ("DATE", "Region", "STORE CODE", "LOCATION")}

    out = []
    for falling in (True, False):
        sub = det[det["_sh"] < 0] if falling else det[det["_sh"] > 0]
        sub = sub.sort_values("_sh", ascending=falling)
        rows, rt = [], []
        for brand in dict.fromkeys(sub["Brand"].astype(str)):
            g = sub[sub["Brand"].astype(str) == brand]
            for _, r in g.iterrows():
                rows.append({c: r[c] for c in drv.columns}); rt.append("store")
            b_ly, b_ty = float(g[ly].sum()), float(g[ty].sum())
            rows.append({**ident, "Brand": brand, "Division": "Total",
                         ly: b_ly, ty: b_ty, "Shortfall": b_ty - b_ly,
                         "Degrowth %": ((b_ty - b_ly) / b_ly * 100) if b_ly else None})
            rt.append("subtotal")
        t_ly, t_ty = float(sub[ly].sum()), float(sub[ty].sum())
        rows.append({**ident, "Brand": "TOTAL", "Division": "",
                     ly: t_ly, ty: t_ty, "Shortfall": t_ty - t_ly,
                     "Degrowth %": ((t_ty - t_ly) / t_ly * 100) if t_ly else None})
        rt.append("block")
        f = pd.DataFrame(rows, columns=list(drv.columns))
        if not falling:
            # the headings now say what the numbers are
            f = f.rename(columns={"Shortfall": "Gain", "Degrowth %": "Growth %"})
            base = pd.to_numeric(f[ly], errors="coerce")
            f.loc[base <= 0, "Growth %"] = None
        out.append((f, rt))
    return out


def _period_block(L, df, asof, store, code, kind, targets, drv, types,
                  label_px=23, value_px=42):
    """Everything for one period except the table itself.

    `label_px` / `value_px` default to the live sheet's own sizes, so every
    existing caller draws exactly what it drew before.
    """
    if drv is None or drv.empty:
        return None
    (down, dt), (up, ut) = _split_drivers(drv, types, kind)
    lean, lifted = _lift_constants(drv)
    d_lean, _ = _lift_constants(down)
    u_lean, _ = _lift_constants(up)
    return dict(kind=kind, drv=lean, types=types, lifted=lifted,
                down=(d_lean, dt), up=(u_lean, ut),
                **_period_cards(L, df, asof, store, code, kind, targets,
                                label_px, value_px))


def _period_cards(L, df, asof, store, code, kind, targets, label_px=23,
                  value_px=42):
    """The period's caption and its ten target / trading cards — page one's
    strip, drawn alone so page two can repeat it (Manav, 26 Oct 2026: the
    categories page carries the same MTD / YTD cards and the seven measures)."""
    k = SN.store_kpis(L, df, asof, kind, store)
    tp = SN.target_progress(L, asof, kind, store, code,
                            achieved=k["ty"]["sale"], targets=targets)
    sb = SN.single_bill_share(L, df, asof, kind, store)
    grow = (PP.GREEN if k["move"] > 0
            else (PP.NEG_INK if k["move"] < 0 else None))
    c = SN.target_cards(tp, kind)
    # ★ 12 Nov 2026 (Manav: "All comparisons to follow B and pointed out accordingly"): when the month has slabs,
    # the month's target IS slab B — the cards say so, and the slab strip below plots all four.
    slab = {}
    if kind == "MTD":
        try:
            import slabs as _SL
            slab = _SL.for_store(code, asof)
        except Exception:
            slab = {}
        if slab:
            c = [(f"{c[0][0]} (B)",) + tuple(c[0][1:]), c[1], c[2], c[3],
                 ("Balance to B",) + tuple(c[4][1:]), (c[5][0].replace("Per day reqd", "Per day for B"),) + tuple(c[5][1:])]
    rows = [
        [c[0], c[1], c[2], c[4], c[5]],
        [c[3],
         ("Movement", f"Rs {k['move'] / 1e5:,.2f} L", grow),
         (f"{kind} vs last year",
          f"{k['move'] / k['ly']['sale'] * 100:,.2f}%"
          if k["ly"]["sale"] else "—", grow),
         (f"Bills (LY {k['ly']['bills']:,})" if k["ly"]["bills"] else "Bills",
          f"{k['ty']['bills']:,}",
          PP.GREEN if k["ty"]["bills"] > k["ly"]["bills"]
          else (PP.NEG_INK if k["ty"]["bills"] < k["ly"]["bills"] else None)),
         SN._single_bill_card(sb)],
    ]
    label = "the month so far" if kind == "MTD" else "the year to date"
    return dict(cap=_caption(CONTENT_W, f"{kind} — {label}",
                             "target, achievement and how the trading is going"),
                cards=SN._cards_image(rows, CONTENT_W, label_px=label_px,
                                      value_px=value_px),
                # ★ the slab strip itself lives on page two (12 Nov 2026, Manav: page one's tables came out "too
                # small" with it here); page one keeps only the (B) labels above
                slabs=None)


def store_sheet(L, df, asof, store, code=None, pf=None, ff=None, targets=None,
                fmt="pdf"):
    """One store → (filename, PDF bytes).

    ★ EVERY DATA POINT ON SHEET ONE. Manav, 23 Aug: *"atleast all the data
    points should be made so that it can fit in one a4 sheet."* Stacked, the
    two drivers tables are forty-two rows and no A4 holds them beside the cards
    and the six measures. Side by side they are as tall as the LONGER of the
    two, which halves the problem — and the page had the width going spare
    anyway once the four repeating identity columns came out of the tables.

    Landscape was measured and is worse, not better: the ten cards a period
    carry need the full portrait width, and after them landscape leaves 468px
    of vertical budget against portrait's ~1500.

    The tables themselves are UNTOUCHED — same rows, same columns, same order
    as the WhatsApp image. They are only placed next to each other.
    """
    asof = pd.Timestamp(asof)
    # ★ THE PRINTED SHEET IS NOW THE FULL ONE (Manav, 29 Aug: "the a4 is also
    # approved. so, this format now applies to all store drivers"). Everything
    # below this line builds the IMAGE — one page as tall as it needs to be.
    # The PDF goes to `store_sheet_print`, which fits every Twamev section onto
    # a single A4 instead of stepping the breakdown down to nothing to protect
    # the type. It is reached through here rather than called directly so that
    # `store_sheets`, the REPORTS PDF tab and `scripts_a4_briefing` all move
    # together and cannot end up on two different sheets.
    if fmt in ("pdf", "pages"):
        return store_sheet_print(L, df, asof, store, code, pf=pf, ff=ff,
                                 targets=targets, fmt=fmt)
    if ff is None:
        ff = SN.footfall_map(pf) if pf is not None else {}
    targets = SN._targets_for(asof) if targets is None else targets

    # Everything that does not depend on how many Twamev rows are spliced in
    # is built once, so the cap loop below only re-measures the tables.
    GAP, GUT = 22, 64
    half = (CONTENT_W - GUT) // 2
    usable = PAGE_H - 2 * MARGIN - int(round(9 / 25.4 * DPI))
    kpis = SN.period_kpis(L, df, asof, store, ff, code)
    kpi = _stack([_caption(CONTENT_W, "The seven measures",
                           "the same seven on the day, the month and the year"),
                  _kpi_grid_a4(kpis, CONTENT_W)], gap=10)
    tcap_h = _caption(half, "MTD — where the movement comes from",
                      "by brand and product, this year against last").height

    # ★ THE TWAMEV DETAIL IS TAKEN ONLY WHERE IT IS FREE. Splicing extra rows
    # into both tables costs height, and height is type size: at eight sections
    # M.G. Road set at 4.1pt, which is not a printable size. So the sheet asks
    # for TWAMEV_SECTIONS, measures what that does to the type, and steps down
    # until the tables clear TWAMEV_MIN_PX. Grand Kamraj Road keeps all five at
    # no cost; a tighter store takes fewer, rather than every store paying for
    # the one that cannot afford it.
    prep = {k: _twamev_ranked(L, df, asof, k, store) for k in ("MTD", "YTD")}
    built = measures = font_px = None
    used_cap = 0
    # ★ An image has no page to overflow, so there is nothing to trade the
    # Twamev breakdown against: it takes EVERY section and the sheet grows.
    # The PDF still steps the cap down to protect type size on a fixed page.
    _caps = ([10_000] if fmt == "png"
             else [c for c in (TWAMEV_SECTIONS, 4, 3, 0) if c <= TWAMEV_SECTIONS])
    for cap in _caps:
        tabs = {k: _with_cap(b, bt, r, k, cap) for k, (b, bt, r) in prep.items()}
        built = [x for x in (_period_block(L, df, asof, store, code, k, targets,
                                           *tabs[k]) for k in ("MTD", "YTD"))
                 if x is not None]
        if not built:
            return None
        title_h = _heading(CONTENT_W, f"{store} — morning briefing",
                           f"as of {asof:%d %b %Y}").height
        fixed = (title_h + GAP
                 + sum(b["cap"].height + 8 + b["cards"].height + GAP
                       for b in built)
                 + 2 * (tcap_h + 8) + 24 + kpi.height + GAP + GAP)
        # ★ FOUR TABLES NOW, sized as one so the page never shows two type
        # sizes. `stacked_pairs` measures each PERIOD'S COLUMN — falling over
        # rising — and takes the taller of the two columns.
        pairs = []
        for b in built:
            pairs.append((b["kind"], b["down"][0]))
            pairs.append((b["kind"], b["up"][0]))
        _money_of = lambda k: list(L.drivers_money(k)) + ["Gain"]
        _pct_all = list(L.DRIVERS_PCT) + ["Growth %"]
        measures, font_px = _fit(pairs, _money_of, _pct_all, half,
                                 None if fmt == "png" else max(usable - fixed, 300),
                                 stacked_pairs=True)
        # Report what was actually spliced, not what was asked for: a store
        # whose Twamev has one section per division is skipped inside
        # `_with_cap`, and saying "5 sections" of it would be a lie.
        used_cap = (0 if not any(r is not None for _b, _t, r in prep.values())
                    else min(cap, max((len(r) for _b, _t, r in prep.values()
                                       if r is not None), default=0)))
        if font_px >= TWAMEV_MIN_PX or cap == 0:
            break

    lifted = built[0]["lifted"]
    context = " · ".join(str(v) for _c, v in lifted) if lifted else ""
    title = _heading(CONTENT_W, f"{store} — morning briefing",
                     (context + "  ·  " if context else "") +
                     f"as of {asof:%d %b %Y}  ·  print and brief the team")
    tcaps = [_caption(half, f"{b['kind']} — where the movement comes from",
                      "by brand and product, this year against last")
             for b in built]
    measures = [_widen(m, half) for m in measures]

    sheet = _Sheet(store, asof, context, bounded=(fmt != "png"))
    sheet.put(title, gap=GAP)
    for b in built:
        sheet.put(b["cap"], gap=8)
        sheet.put(b["cards"], gap=GAP)

    cols = []
    for i, b in enumerate(built):
        parts = []
        for j, (key, word) in enumerate((("down", "is falling"), ("up", "is growing"))):
            frame, rt = b[key]
            m = measures[i * 2 + j]
            cap = _caption(half, f"{b['kind']} — what {word}",
                           "by brand and product, this year against last")
            if len(frame) <= 1:      # only the TOTAL row: nothing moved that way
                parts.append(_stack([cap, _text_block(
                    half, [(f"Nothing {word.replace('is ', '')} this "
                            f"{'month' if b['kind'] == 'MTD' else 'year'}.",
                            _ft(30)[0], SUB)])], gap=8))
                continue
            tbl = PP._render_chunk(m, rt, list(range(len(frame))))
            parts.append(_stack([cap, tbl], gap=8))
        cols.append(_stack(parts, gap=24))
    sheet.put(_beside(cols[0], cols[1] if len(cols) > 1 else None, GUT), gap=GAP)
    sheet.put(kpi, gap=GAP)
    # ★ THE CONTRACT OF THIS SHEET, CHECKED RATHER THAN ASSUMED. If a store
    # ever carries a division list long enough to push the six measures onto a
    # second sheet, the caller must hear about it — silently printing a
    # two-page "one-page" document is exactly the failure that would go
    # unnoticed until a manager was standing at a printer.
    data_pages = len(sheet.pages)

    if INCLUDE_BRIEFING:
        # Sheet two: page one is the numbers, whole; page two is what to do
        # about them. Off by default — see INCLUDE_BRIEFING.
        sheet._new()
        sheet.put(_heading(CONTENT_W, "The briefing",
                           f"{store} · seven things to say to the team this "
                           f"morning · as of {asof:%d %b %Y}"), gap=34)
        for i, (headline, body) in enumerate(
                briefing_points(L, df, asof, store, code, ff, targets), 1):
            sheet.put(_point_block(CONTENT_W, i, headline, body), gap=16)

    tag = f"{code}_" if code is not None else ""
    stem = f"{asof:%Y-%m-%d}_{tag}{SN._slug(store)}_briefing_a4"
    if fmt == "png":
        # page one only: with INCLUDE_BRIEFING off that IS the whole sheet, and
        # a morning image is one picture by definition.
        return (f"{stem}.png", sheet.png(0), font_px, data_pages, used_cap)
    if fmt == "pages":
        return (f"{stem}.pdf", sheet.images(), font_px, data_pages, used_cap)
    return (f"{stem}.pdf", sheet.pdf(), font_px, data_pages, used_cap)


# --------------------------------------------------------------------------- #
#  Every store, for the 📄 REPORTS PDF tab                                     #
# --------------------------------------------------------------------------- #

def open_stores(L, df):
    """The stores a morning set goes to — closed ones excluded.

    ★ THE SAME RULE AS THE WHATSAPP SET, deliberately shared rather than
    re-typed: a store that stops appearing in one and not the other is exactly
    the kind of drift nobody notices until a manager asks why they stopped
    getting their sheet.
    """
    master = L.load_store_master().set_index("tableau_name")
    closed = L.closed_map()
    return [s for s in sorted(df[L.COL_STORE_LABEL].dropna().unique())
            if not (s in master.index and int(master.loc[s, "code"]) in closed)]


def store_sheets(L, df, asof, ff=None, pf=None, targets=None, progress=None,
                 folder="morning-snapshot"):
    """Every open store's A4 sheet, as [(name, PDF bytes), …].

    `progress(done, total, store)` is called as each sheet lands, because
    twenty of these take minutes and a download button that simply hangs looks
    broken. `folder` prefixes the names so they land in their own directory
    inside the zip rather than scattered among the other reports.

    ★ AND WITHIN IT, ONE DIRECTORY PER REGION (Manav, 6 Sep 2026): *"can the
    zip have 2 folders, one for north east and the other one for south. makes
    it easy to send and forward."* Twenty sheets in one directory have to be
    picked through by name before anything can be forwarded; two directories
    are two selections. The folder is the region exactly as every other report
    spells it — `East & NE` and `South` — so the zip uses the same vocabulary
    as the sheets inside it.

    ★ A STORE WITH NO REGION IS NOT DROPPED AND NOT GUESSED. It lands directly
    under `folder` and is named in the returned failure list, because a sheet
    that silently does not appear in either directory is a manager who silently
    does not get their morning.

    ★ THE FULL ESTATE, NEVER THE SIDEBAR. These go to individual managers; one
    built from whatever filter happened to be left set would be quietly wrong
    and the manager receiving it could not tell.
    """
    asof = pd.Timestamp(asof)
    if ff is None:
        ff = SN.footfall_map(pf) if pf is not None else {}
    targets = SN._targets_for(asof) if targets is None else targets
    master = L.load_store_master().set_index("tableau_name")

    stores = open_stores(L, df)
    try:
        _rv_in = reviews_inputs(L, df)            # read once for every store
    except Exception:
        _rv_in = None
    _fl_in = flows_inputs()                       # ★ 11 Dec 2026: online orders + GRT, once for every store
    out, failed, unfiled = [], [], []
    for i, s in enumerate(stores, 1):
        code = int(master.loc[s, "code"]) if s in master.index else None
        try:
            made = store_sheet(L, df, asof, s, code, ff=ff, targets=targets)
        except Exception as e:                  # one store must not sink the run
            failed.append(f"{s}: {e}")
            made = None
        if made:
            region = ""
            if s in master.index:
                r = master.loc[s].get("region")
                region = "" if r is None or pd.isna(r) else str(r).strip()
            if not region:
                unfiled.append(s)
            parts = [p for p in (folder, region) if p]
            out.append(("/".join(parts + [made[0]]) if parts else made[0],
                        made[1]))
        if progress:
            progress(i, len(stores), s)
    if unfiled:
        failed.append(f"{len(unfiled)} store(s) have no region and are at the "
                      f"top of the folder: " + ", ".join(sorted(unfiled)))
    return out, failed


def PACK_ORDER(brief, bg, cats, team):
    """The manager pack's page order — one place, shared with the WhatsApp bot (Manav, 12 Nov 2026:
    "the sequence should be page 2, 3, 1, 4"): targets, brand & gender · categories · briefing · team."""
    return list(bg) + list(cats) + list(brief) + list(team)


def store_packs(L, df, asof, ff=None, pf=None, targets=None, progress=None,
                folder="store-briefing"):
    """Every open store's morning A4 AND its team detail, bound as ONE PDF.

    ★ 18 Oct 2026: page two is now the same falling / growing BY CATEGORY
    (`category_sheet_print`); the team detail moves to page three.

    ★ Manav, 10 Oct 2026: combine the two into one, page one the morning
    briefing, page two the team detail (his sample: Grand Kamraj Road, merged
    by hand). It REPLACES the two separate tick-boxes; `store_sheets` and
    `salespeople.store_sheets` are untouched and still build them alone.

    ★ HALF A PACK IS STILL SENT, AND SAID. A store where nobody sold has no
    team page; one whose briefing fails still has its team. Either way the
    half that built goes in the zip and the missing half is named in the
    failure list — a manager missing a page must not look like a full pack.
    """
    import salespeople as SP
    asof = pd.Timestamp(asof)
    if ff is None:
        ff = SN.footfall_map(pf) if pf is not None else {}
    targets = SN._targets_for(asof) if targets is None else targets
    master = L.load_store_master().set_index("tableau_name")

    stores = open_stores(L, df)
    try:
        _rv_in = reviews_inputs(L, df)            # read once for every store
    except Exception:
        _rv_in = None
    _fl_in = flows_inputs()                       # ★ 11 Dec 2026: online orders + GRT, once for every store
    out, failed, unfiled = [], [], []
    for i, s in enumerate(stores, 1):
        code = int(master.loc[s, "code"]) if s in master.index else None
        # ★ PAGE ORDER (Manav, 12 Nov 2026: "the sequence should be page 2, 3, 1, 4"): targets, brand & gender →
        # categories → morning briefing → team detail. Each part is built on its own and a missing one is named.
        brief, bg, cats, team = [], [], [], []
        try:
            brief = store_sheet(L, df, asof, s, code, ff=ff, targets=targets,
                                fmt="pages")[1]
        except Exception as e:                  # one store must not sink the run
            failed.append(f"{s}: morning briefing — {e}")
        try:
            bg = brand_gender_page(L, df, asof, s, code)
        except Exception as e:
            failed.append(f"{s}: brand & gender page — {e}")
        try:
            cats = category_sheet_print(L, df, asof, s, code, ff=ff,
                                        targets=targets) or []
        except Exception as e:
            failed.append(f"{s}: categories page — {e}")
        try:
            made = SP.detailed_sheet(L, df, asof, s, code, fmt="pages")
            if made is None:
                failed.append(f"{s}: no team page — nobody sold")
            else:
                team = made[1]
        except Exception as e:
            failed.append(f"{s}: team detail — {e}")
        pages = PACK_ORDER(brief, bg, cats, team)
        if pages:
            pages = with_reviews(pages, L, df, asof, s, inputs=_rv_in, flows=_fl_in)   # ★ 3 Dec: reviews; 11 Dec: orders + GRT
            region = ""
            if s in master.index:
                r = master.loc[s].get("region")
                region = "" if r is None or pd.isna(r) else str(r).strip()
            if not region:
                unfiled.append(s)
            # ★ THE WHATSAPP BOT'S NAME (Manav, 10 Nov 2026: "same naming convention as the whatsapp report
            # bot"): "EAST 4 · Store sheet, Malda · 09-11-2026.pdf", numbered by the store's place among its
            # region's open stores, alphabetically — the bot's own rule — in an EAST / SOUTH folder.
            import report_names as RN
            rid = {"East & NE": "stores_east", "South": "stores_south"}.get(region)
            if rid:
                mates = sorted(x for x in stores if x in master.index
                               and str(master.loc[x].get("region") or "").strip() == region)
                name = RN.name(rid, asof, ".pdf", n=mates.index(s) + 1, store=s)
                out.append(("/".join([RN.BUCKETS[rid][0], name]), pages_pdf(pages)))
            else:
                tag = f"{code}_" if code is not None else ""
                name = f"{asof:%Y-%m-%d}_{tag}{SN._slug(s)}_briefing_team.pdf"
                parts = [p for p in (folder, region) if p]
                out.append(("/".join(parts + [name]), pages_pdf(pages)))
        if progress:
            progress(i, len(stores), s)
    if unfiled:
        failed.append(f"{len(unfiled)} store(s) have no region and are at the "
                      f"top of the folder: " + ", ".join(sorted(unfiled)))
    return out, failed


# --------------------------------------------------------------------------- #
#  Page 2: the same falling / growing, by CATEGORY across brands               #
# --------------------------------------------------------------------------- #
# Manav, 18 Oct 2026: *"just like we made the first page, where we see what is
# growing and what is falling, i want to add another page which shows me this
# category wise, so twamev kurta sets and manyavar kurta sets are one category of
# kurta sets … in that format, mtd ytd, what is falling, what is growing."*
#
# ★ THE SAME NUMBERS AS PAGE ONE, REGROUPED. The rows come from the very call page
# one makes (`degrowth_drivers`, same store, windows, like-to-like and takeover
# anchor), taken down to SECTION and with page one's exclusions, then each
# division + section is given its category by `category_pdf._one` — the map the
# Category analysis VFL report uses. So the two pages' totals are the same
# figure, and a category here is the same category on that report.

def _by_category(L, df, asof, kind, store):
    import category_pdf as C
    ly, ty = f"{kind} LY", f"{kind} TY"
    sec, st = L.degrowth_drivers(df, asof=asof, kind=kind, only_declining=False,
                                 stores_only=[store], products_under="every",
                                 top_products=10_000, level="section")
    sec, st = _drop_noise(sec, st)
    det = sec.assign(_t=list(st))
    det = det[det["_t"] == "store"].copy()
    if det.empty:
        return None
    div = det["Division"].astype(str).str.strip().str.upper()
    stem = (det["Section"].astype(str).str.strip().str.upper()
            .str.replace(C._CODE, "", regex=True))
    got = [C._one(a, b) for a, b in zip(div, stem)]
    det["Brand"], det["Division"] = [g[0] for g in got], [g[1] for g in got]
    a = det.groupby(["Brand", "Division"], sort=False)[[ly, ty]].sum().reset_index()
    a["Shortfall"] = a[ty] - a[ly]
    a["Degrowth %"] = [((t - l) / l * 100) if l > 0 else None for l, t in zip(a[ly], a[ty])]
    return a, ["store"] * len(a)


LAST_CATEGORY_FONT_PX = None


def category_sheet_print(L, df, asof, store, code=None, ff=None, targets=None):
    """One store → [PIL page]: MTD and YTD, what is falling and what is growing,
    by category (Menswear / Womenswear / Kidswear), in page one's print style.

    ★ Manav, 26 Oct 2026: page two repeats page one's MTD and YTD card strips at
    the top and the seven measures at the bottom, so either page can be handed
    over alone. They are drawn by the same calls page one makes
    (`_period_cards`, `SN.period_kpis`, `_kpi_grid_a4`) at the same print
    sizes, so the two pages cannot show different figures."""
    global MARGIN, CONTENT_W
    asof = pd.Timestamp(asof)
    GAP = 22
    targets = SN._targets_for(asof) if targets is None else targets
    _keep = (MARGIN, CONTENT_W, PP.PAD_Y, SN.CARD_PAD_Y)
    MARGIN = PRINT_MARGIN
    CONTENT_W = PAGE_W - 2 * MARGIN
    SN.CARD_PAD_Y = PRINT_CARD_PAD_Y
    try:
        half = (CONTENT_W - PRINT_GUT) // 2
        usable = PAGE_H - 2 * MARGIN
        built = []
        for kind in ("MTD", "YTD"):
            got = _by_category(L, df, asof, kind, store)
            if got is None:
                continue
            (down, dt), (up, ut) = _split_drivers(*got, kind)
            ren = {"Brand": "Group", "Division": "Category"}
            built.append(dict(kind=kind, down=(down.rename(columns=ren), dt),
                              up=(up.rename(columns=ren), ut)))
        if not built:
            return None
        strips = [_period_cards(L, df, asof, store, code, b["kind"], targets,
                                label_px=PRINT_CARD_LABEL_PX,
                                value_px=PRINT_CARD_VALUE_PX) for b in built]
        kpi = _stack([_caption(CONTENT_W, "The seven measures",
                               "the same seven on the day, the month and the year"),
                      _kpi_grid_a4(SN.period_kpis(L, df, asof, store, ff or {}, code),
                                   CONTENT_W, **PRINT_KPI)], gap=10)
        head = _heading(CONTENT_W, f"{store} — categories",
                        f"as of {asof:%d %b %Y}  ·  every brand's line in one category "
                        f"(Manyavar and Twamev kurta sets are one Kurta set)  ·  "
                        f"same months and stores as page one")
        tcap_h = _caption(half, "MTD — what is falling").height
        _money_of = lambda k: list(L.drivers_money(k)) + ["Gain"]
        _pct_all = list(L.DRIVERS_PCT) + ["Growth %"]
        _sign = ["Shortfall", "Gain"] + _pct_all
        budget = usable - (head.height + GAP
                           + sum(c["cap"].height + 8 + c["cards"].height + GAP for c in strips)
                           + 2 * (tcap_h + 8) + 24 + GAP + kpi.height + GAP)

        def measure(px):
            ms = {(b["kind"], k): _measure(b[k][0], _money_of(b["kind"]),
                                           _pct_all, _sign, px)
                  for b in built for k in ("down", "up")}
            col = max(sum(ms[(b["kind"], k)]["head_h"]
                          + ms[(b["kind"], k)]["row_h"] * len(b[k][0])
                          for k in ("down", "up")) for b in built)
            return ms, col, max(m["W"] for m in ms.values())

        # the same two passes as page one: largest type that fits, then open the rows
        PP.PAD_Y = PP._px(PRINT_PADS[-1])
        lo, hi, font_px, ms = FONT_MIN, FONT_MAX, None, None
        while lo <= hi:
            mid = (lo + hi) // 2
            m_, h, w = measure(mid)
            if w <= half and h <= budget:
                font_px, ms, lo = mid, m_, mid + 1
            else:
                hi = mid - 1
        if font_px is None:
            font_px, ms = FONT_MIN, measure(FONT_MIN)[0]
        pad_used = PRINT_PADS[-1]
        for pad in PRINT_PADS:
            PP.PAD_Y = PP._px(pad)
            m_, h, w = measure(font_px)
            if w <= half and h <= budget:
                pad_used, ms = pad, m_
                break
        PP.PAD_Y = PP._px(pad_used)

        sheet = _Sheet(store, asof, "", bounded=True, footer=False)
        sheet.put(head, gap=GAP)
        for c in strips:
            sheet.put(c["cap"], gap=8)
            sheet.put(c["cards"], gap=GAP)
        cols = []
        for b in built:
            parts = []
            for key, word in (("down", "is falling"), ("up", "is growing")):
                frame, rt = b[key]
                cap = _caption(half, f"{b['kind']} — what {word}")
                if len(frame) <= 1:
                    parts.append(_stack([cap, _text_block(
                        half, [(f"Nothing {word.replace('is ', '')} this "
                                f"{'month' if b['kind'] == 'MTD' else 'year'}.",
                                _ft(24)[0], SUB)])], gap=8))
                    continue
                m = _widen(ms[(b["kind"], key)], half)
                parts.append(_stack(
                    [cap, PP._render_chunk(m, rt, list(range(len(frame))))], gap=8))
            cols.append(_stack(parts, gap=24))
        sheet.put(_beside(cols[0], cols[1] if len(cols) > 1 else None, PRINT_GUT), gap=GAP)
        sheet.put(kpi, gap=GAP)
        global LAST_CATEGORY_FONT_PX
        LAST_CATEGORY_FONT_PX = font_px            # read by the sample script / tests
        return sheet.images()
    finally:
        MARGIN, CONTENT_W, PP.PAD_Y, SN.CARD_PAD_Y = _keep


# --------------------------------------------------------------------------- #
#  EXPERIMENT (Manav, 29 Aug): the IMAGE's content on ONE A4                   #
# --------------------------------------------------------------------------- #
# *"i told you to compromise on font, but make it all fit in one page."* Then:
# *"all the box pills that are there, reduce the size for that, so we have more
# space for the tables to expand a little. also for the page margins, no need to
# keep such wide margins, can be narrower."*
#
# Grand Kamraj Road's image carries EIGHTEEN Twamev sections, not the five the
# live one-pager was designed around, and `store_sheet` deals with that by
# stepping the breakdown down to nothing. This keeps every line and buys the
# room from four places instead — in the order they cost the reader least.
#
#   1. MARGINS   142px -> 96px (12.0mm -> 8.1mm). +92px of height and, more
#                usefully, +92px of WIDTH, which is what actually caps the type.
#   2. PILLS     the card strips and the six-measures grid come down: their
#                padding from 18px to 8px, the big figures from 42px to 32px,
#                the measures grid to 0.78. They are the sheet's most airy
#                blocks and the tables are its densest, so this is the cheapest
#                height on the page.
#   3. CAPTIONS  the table captions lose their sub-line ("by brand and product,
#                this year against last") — text, not data.
#   4. ROWS      a row is `ascender + descender + 2 x PAD_Y`, and at small sizes
#                the PADDING is the larger half: 37 rows of it is ~880px that
#                shrinking glyphs cannot touch. Font alone genuinely cannot fit
#                this page — at the module's 3.6pt floor the tables still
#                measured 1,654px against a 1,255px budget.
#
# ★ SO THE FIT SEARCHES BOTH AXES AND PREFERS TYPE. It walks row padding from
# the live 10px down to 2px, takes the largest font that fits at each, and keeps
# the biggest font — settling ties on the LOOSER rows, so the page is never
# tighter than it needs to be for the size it ends up at.
#
# ★ THE LAYOUT IS THE LIVE SHEET'S, unchanged: two columns, month left and year
# right, falling above growing — the four tables in the order already read.
#
# Revert = delete this block and the two defaulted arguments it uses
# (`_kpi_grid_a4(..., scale)`, `_period_block(..., label_px, value_px)`);
# `store_sheet` is untouched either way.

# ★ 68px = 5.8mm. THE LAST STEP OF TYPE IS BOUGHT HERE, and it is worth stating
# exactly what it costs: the widest table measures 1,156px at 6.0pt against
# 1,112px at 5.8pt, so the column has to reach 1,156px, and 68px margins are
# what reach it with a gutter still wide enough to read as two tables. 5.8mm is
# inside what current laser printers hold (4–5mm) but under the conservative
# 6.4mm some older ones want — if a print comes back clipped at the edge, put
# this back to 74 and the sheet drops to 5.8pt.
# 6.2pt is NOT available at any margin: it would need 2.4mm, which no printer
# will hold. 6.0pt is the ceiling for this layout.
PRINT_MARGIN = 68
PRINT_GUT = 32
PRINT_CARD_PAD_Y = 8
PRINT_CARD_VALUE_PX = 32
PRINT_CARD_LABEL_PX = 20
# ★ THE SIX MEASURES ARE NOW SIZED LIKE THE CARD STRIPS ABOVE THEM (Manav,
# 29 Aug: "the pills at the bottom were not made smaller. so make them the same
# dimensions as the pills at the top"). Same label and figure sizes, same
# padding; the grid stays a little taller per row only because each of its
# pills carries a third line the top ones do not ("was 16").
PRINT_KPI = dict(label_px=PRINT_CARD_LABEL_PX, value_px=PRINT_CARD_VALUE_PX,
                 sub_px=15, per_px=20)
PRINT_PADS = (14, 12, 10, 9, 8, 7, 6, 5, 4, 3, 2)


def store_sheet_print(L, df, asof, store, code=None, pf=None, ff=None,
                      targets=None, fmt="pdf"):
    """One store → (filename, PDF bytes) — every data point, ONE A4 page."""
    global MARGIN, CONTENT_W
    asof = pd.Timestamp(asof)
    if ff is None:
        ff = SN.footfall_map(pf) if pf is not None else {}
    targets = SN._targets_for(asof) if targets is None else targets

    GAP = 22
    # ★ Everything the page geometry depends on is swapped for the duration and
    # put back in `finally`. `_Sheet` and `_period_block` read these as module
    # globals at call time, so a narrower margin has to be set here rather than
    # passed — and must never leak into the live sheet drawn after it.
    _keep = (MARGIN, CONTENT_W, PP.PAD_Y, SN.CARD_PAD_Y)
    MARGIN = PRINT_MARGIN
    CONTENT_W = PAGE_W - 2 * MARGIN
    SN.CARD_PAD_Y = PRINT_CARD_PAD_Y
    try:
        half = (CONTENT_W - PRINT_GUT) // 2
        # ★ NO FOOTER (Manav, 29 Aug: "you can remove this text line ... and use
        # this area to fit our important data"). It said the store and the date,
        # both of which the title already says, and its band plus the rule above
        # it cost 106px — which goes to the tables instead.
        usable = PAGE_H - 2 * MARGIN

        kpis = SN.period_kpis(L, df, asof, store, ff, code)
        kpi = _stack([_caption(CONTENT_W, "The seven measures",
                               "the same seven on the day, the month and the year"),
                      _kpi_grid_a4(kpis, CONTENT_W, **PRINT_KPI)], gap=10)

        # EVERY section — the cap loop that protects the live sheet's type is
        # exactly what this variant exists to do without.
        prep = {k: _twamev_ranked(L, df, asof, k, store) for k in ("MTD", "YTD")}
        tabs = {k: _with_cap(b, bt, r, k, 10_000) for k, (b, bt, r) in prep.items()}
        built = [x for x in (_period_block(L, df, asof, store, code, k, targets,
                                           *tabs[k],
                                           label_px=PRINT_CARD_LABEL_PX,
                                           value_px=PRINT_CARD_VALUE_PX)
                             for k in ("MTD", "YTD")) if x is not None]
        if not built:
            return None
        used_cap = max((len(r) for _b, _t, r in prep.values() if r is not None),
                       default=0)

        title_h = _heading(CONTENT_W, f"{store} — morning briefing", "x").height
        tcap_h = _caption(half, "MTD — what is falling").height
        _money_of = lambda k: list(L.drivers_money(k)) + ["Gain"]
        _pct_all = list(L.DRIVERS_PCT) + ["Growth %"]
        _sign = ["Shortfall", "Gain"] + _pct_all
        fixed = (title_h + GAP
                 + sum(b["cap"].height + 8 + b["cards"].height + GAP
                       + (b["slabs"].height + GAP if b.get("slabs") is not None else 0)
                       for b in built)
                 + 2 * (tcap_h + 8) + 24 + kpi.height + GAP + GAP)
        budget = usable - fixed

        def measure(px):
            ms = {(b["kind"], k): _measure(b[k][0], _money_of(b["kind"]),
                                           _pct_all, _sign, px)
                  for b in built for k in ("down", "up")}
            # a column is falling ABOVE growing; the page holds the taller one
            col = max(sum(ms[(b["kind"], k)]["head_h"]
                          + ms[(b["kind"], k)]["row_h"] * len(b[k][0])
                          for k in ("down", "up")) for b in built)
            return ms, col, max(m["W"] for m in ms.values())

        # ★ TWO PASSES, BECAUSE THE PAGE IS CAPPED BY WIDTH AND SPENT BY HEIGHT.
        # The type can only grow until a table stops fitting its column — on
        # this store that bites well before the page is full — so maximising
        # font alone leaves the bottom third white. Pass one takes the largest
        # font that fits at the tightest rows; pass two then puts the leftover
        # height BACK into the rows, opening them as far as the page allows.
        # Manav, 29 Aug: "use as much of this sheet as possible, dont hold
        # back."
        PP.PAD_Y = PP._px(PRINT_PADS[-1])
        lo, hi, font_px, ms = FONT_MIN, FONT_MAX, None, None
        while lo <= hi:
            mid = (lo + hi) // 2
            m_, h, w = measure(mid)
            if w <= half and h <= budget:
                font_px, ms, lo = mid, m_, mid + 1
            else:
                hi = mid - 1
        if font_px is None:               # nothing fits even at the floor
            font_px, ms = FONT_MIN, measure(FONT_MIN)[0]
        pad_used = PRINT_PADS[-1]
        for pad in PRINT_PADS:            # loosest first — take the first fit
            PP.PAD_Y = PP._px(pad)
            m_, h, w = measure(font_px)
            if w <= half and h <= budget:
                pad_used, ms = pad, m_
                break
        PP.PAD_Y = PP._px(pad_used)       # draw at the setting that was chosen

        lifted = built[0]["lifted"]
        context = " · ".join(str(v) for _c, v in lifted) if lifted else ""
        sheet = _Sheet(store, asof, context, bounded=True, footer=False)
        sheet.put(_heading(CONTENT_W, f"{store} — morning briefing",
                           (context + "  ·  " if context else "")
                           + f"as of {asof:%d %b %Y}  ·  print and brief the team"),
                  gap=GAP)
        for b in built:
            sheet.put(b["cap"], gap=8)
            sheet.put(b["cards"], gap=GAP)
            if b.get("slabs") is not None:          # ★ 12 Nov 2026: the four slabs, under the month's cards
                sheet.put(b["slabs"], gap=GAP)

        cols = []
        for b in built:
            parts = []
            for key, word in (("down", "is falling"), ("up", "is growing")):
                frame, rt = b[key]
                cap = _caption(half, f"{b['kind']} — what {word}")
                if len(frame) <= 1:                # only the TOTAL row
                    parts.append(_stack([cap, _text_block(
                        half, [(f"Nothing {word.replace('is ', '')} this "
                                f"{'month' if b['kind'] == 'MTD' else 'year'}.",
                                _ft(24)[0], SUB)])], gap=8))
                    continue
                m = _widen(ms[(b["kind"], key)], half)
                parts.append(_stack(
                    [cap, PP._render_chunk(m, rt, list(range(len(frame))))], gap=8))
            cols.append(_stack(parts, gap=24))
        sheet.put(_beside(cols[0], cols[1] if len(cols) > 1 else None,
                          PRINT_GUT), gap=GAP)
        sheet.put(kpi, gap=GAP)
        # fmt="pages": the PIL pages, for `store_packs` to bind with the team.
        out = sheet.images() if fmt == "pages" else sheet.pdf()
        pages = len(sheet.pages)
    finally:
        MARGIN, CONTENT_W, PP.PAD_Y, SN.CARD_PAD_Y = _keep

    tag = f"{code}_" if code is not None else ""
    stem = f"{asof:%Y-%m-%d}_{tag}{SN._slug(store)}_briefing_a4"
    return (f"{stem}.pdf", out, font_px, pages, used_cap, pad_used)


# --------------------------------------------------------------------------- #
#  Target slabs and brand / gender — Manav, 12 Nov 2026                         #
# --------------------------------------------------------------------------- #
# "Targets all 4 to be plotted super a/a/b/c. All comparisons to follow B and pointed out accordingly. then we need
# gender/brand gd, gender contribution … make a new page if needed." Slabs from the `Target Slabs` tab (slabs.py);
# B IS the month target the cards already used, so nothing moves — it is named.
def _cr_l(v):
    if v is None or pd.isna(v):
        return "—"
    v = float(v)
    return f"{v / 1e7:,.2f} Cr" if abs(v) >= 1e7 else f"{v / 1e5:,.2f} L"


def slab_strip(width, achieved, slabs, asof, font_px=28):
    """The four slabs as one table (SLAB · TARGET · ACH % · BALANCE · PER DAY REQD · WHERE) and a bar plotting the
    month so far against all four, with today's B pace marked."""
    import calendar
    from PIL import Image, ImageDraw
    import festive_admin as FADM
    asof = pd.Timestamp(asof)
    days = calendar.monthrange(asof.year, asof.month)[1]
    left = days - asof.day
    pace = asof.day / days
    rows = []
    have = [s for s in ("SUPER A", "A", "B", "C") if slabs.get(s)]    # a slab blank in the tab is not printed
    for s in have:
        t = slabs.get(s)
        bal = (t - achieved) if t else None
        if not t:
            where = ""
        elif achieved >= t:
            where = "reached"
        elif achieved / t >= pace:
            where = "on pace"
        else:
            where = "behind pace"
        rows.append({"slab": s + ("  (target)" if s == "B" else ""), "target": _cr_l(t),
                     "pct": (achieved / t * 100) if t else None,
                     "bal": (f"{_cr_l(-bal)} ahead" if bal is not None and bal <= 0 else _cr_l(bal)),
                     "perday": (_cr_l(bal / left) if (bal and bal > 0 and left > 0) else ("—" if left <= 0 else "done")),
                     "where": where})
    spec = [("slab", "text", "SLAB"), ("target", "text", "TARGET"), ("pct", "pct", "ACHIEVED %"),
            ("bal", "text", "BALANCE"), ("perday", "text", f"PER DAY REQD ({left}d)"), ("where", "text", "WHERE")]
    tbl = FADM.table_image(rows, spec, width, font_px=font_px)

    # ---- the bar
    reg, bold = _ft(font_px - 2)
    H = int(font_px * 6.6)
    img = Image.new("RGB", (width, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    top = max(slabs.values()) * 1.06
    x0, x1 = 6, width - 6
    X = lambda v: x0 + (x1 - x0) * min(max(v / top, 0), 1)
    yb, hb = int(font_px * 2.3), int(font_px * 1.3)
    d.rectangle([x0, yb, x1, yb + hb], fill=(236, 236, 236))
    d.rectangle([x0, yb, X(achieved), yb + hb], fill=(46, 125, 50))
    d.text((x0 + 8, yb + (hb - font_px) // 2), f"sold {_cr_l(achieved)}", font=bold, fill=(255, 255, 255)
           if X(achieved) - x0 > font_px * 6 else (20, 20, 20))
    for s in ("C", "B", "A", "SUPER A"):
        v = slabs.get(s)
        if not v:
            continue
        x = X(v)
        w = 5 if s == "B" else 3
        d.rectangle([x - w // 2, yb - int(font_px * 0.5), x + w // 2, yb + hb + 4], fill=(20, 20, 20))
        lab = f"{s} {_cr_l(v)}"
        tw = d.textlength(lab, font=bold if s == "B" else reg)
        d.text((min(max(x - tw / 2, x0), x1 - tw), yb - int(font_px * 1.7)), lab,
               font=bold if s == "B" else reg, fill=(20, 20, 20))
    if slabs.get("B"):
        xp = X(slabs["B"] * pace)
        for yy in range(yb + hb + 6, yb + hb + int(font_px * 1.1), 6):
            d.line([(xp, yy), (xp, yy + 3)], fill=(178, 34, 34), width=3)
        lab = f"B pace today {_cr_l(slabs['B'] * pace)}"
        tw = d.textlength(lab, font=reg)
        d.text((min(max(xp - tw / 2, x0), x1 - tw), yb + hb + int(font_px * 1.15)), lab, font=reg, fill=(178, 34, 34))
    return _stack([_caption(width, "MTD target slabs",
                            " · ".join(have) + " — B is the month target every card on page one measures against"), tbl, img], gap=8)


def staff_week_grid(L, df, asof, store, width, max_h, font_px=30, min_px=17):
    """Salespeople down the side, the last 7 days across, each cell that person's sales that day (₹ lakh), with the
    week's total per person and per day (Manav, 13 Nov 2026: "i only want the staff grid … check if this fits for the
    bigger store like grand").

    ★ THE TEAM PAGE'S WEEK AND KEY: the 7 days up to the last day WITH bills (a night-fill day has takings but no
    salesperson), keyed on SALESPERSON_NO (salespeople.py: one person typed two ways is one id), shown under the
    name most used. Everyone with a line in the week is listed — never a top-n; the type shrinks to fit the room
    left on the page, down to `min_px`. Returns None only if even that cannot fit, so the caller can say so."""
    import festive_admin as FADM
    sid = "SALESPERSON_NO"
    d = df[df[L.COL_STORE_LABEL] == store]
    ok = d[d[sid].notna() & (d[sid].astype(str).str.strip() != "")]
    if ok.empty:
        return None, None
    end = ok["date"].max().normalize()
    days = [end - pd.Timedelta(days=k) for k in range(6, -1, -1)]
    w = ok[(ok["date"] >= days[0]) & (ok["date"] <= end)].copy()
    w["_id"] = w[sid].astype(str).str.strip()
    names = (w.groupby("_id")[L.COL_SALESPERSON].agg(lambda s: s.astype(str).str.strip().value_counts().index[0])
             .str.replace(r"\s+\.(?=\s|$)", "", regex=True).str.replace(r"\s+", " ", regex=True).str.strip()
             .str.title())                       # "ASIF . SHARIF" / "MUSKAN ." -> "Asif Sharif" / "Muskan"
    g = w.groupby(["_id", w["date"].dt.normalize()])[L.COL_AMOUNT].sum().unstack(fill_value=0.0)
    g = g.reindex(columns=days, fill_value=0.0)
    g["_wk"] = g.sum(axis=1)
    g = g.sort_values("_wk", ascending=False)

    def lakh(v):
        return "—" if abs(v) < 1 else f"{v / 1e5:,.2f}"

    cols = [f"d{i}" for i in range(7)]
    rows = []
    for pid, r in g.iterrows():
        row = {"who": names.get(pid, pid), "wk": lakh(r["_wk"])}
        row.update({c: lakh(r[dd]) for c, dd in zip(cols, days)})
        rows.append(row)
    tot = {"who": "TOTAL", "wk": lakh(g["_wk"].sum())}
    tot.update({c: lakh(g[dd].sum()) for c, dd in zip(cols, days)})
    spec = ([("who", "text", "SALESPERSON")] + [(c, "rtext", f"{dd:%a %d}") for c, dd in zip(cols, days)]
            + [("wk", "rtext", "WEEK")])
    sub = f"each salesperson's sales by day, ₹ lakh  ·  {days[0]:%d %b} – {end:%d %b} (the 7 days to the last day with bills)"
    cap = _caption(width, f"Team — the week by day  ·  {len(rows)} salespeople", sub)
    room = max_h - cap.height - 8
    # one table while it stays readable; a big team (Grand Kamraj: 28) goes into TWO halves side by side rather than
    # shrinking the type past reading — everyone stays listed, best first, the total at the end of the right half
    from PIL import Image as _I
    for px in range(font_px, 21, -1):
        img = FADM.table_image(rows, spec, width, font_px=px, total_row=tot, spread_numbers=True, spread_rtext=True)
        if img.height <= room:
            return _stack([cap, img], gap=8), len(rows)
    half = (len(rows) + 1) // 2
    gap = 24
    hw = (width - gap) // 2
    for px in range(min(font_px, 26), min_px - 1, -1):
        left = FADM.table_image(rows[:half], spec, hw, font_px=px, spread_numbers=True, spread_rtext=True)
        right = FADM.table_image(rows[half:], spec, hw, font_px=px, total_row=tot, spread_numbers=True, spread_rtext=True)
        if max(left.height, right.height) <= room:
            both = _I.new("RGB", (width, max(left.height, right.height)), (255, 255, 255))
            both.paste(left, (0, 0))
            both.paste(right, (hw + gap, 0))
            return _stack([cap, both], gap=8), len(rows)
    return None, len(rows)


_BRAND_FOLD = {"MANYAVAR": "Manyavar", "MOHEY": "Mohey", "TWAMEV MEN": "Twamev", "TWAMEV-WOMEN": "Twamev"}
_GENDER = {"MEN": "Men", "WOMEN": "Women", "CHILD": "Kids"}


def _bg_frames(L, df, asof, store):
    """{kind: (cur, prior, cur_l2l)} for one store. `cur` is ALL of this period's sales (what the TY columns and the
    contribution bars show — the G/D sheet's own figure); `prior` and `cur_l2l` are the LIKE TO LIKE pair behind the
    growth % (exec_snapshot.l2l_bounds — the store's own comparable span).

    ★ 12 Nov 2026: the TY columns first printed the like-to-like CUT, so Silchar (opened part-way through last year)
    read ₹1.12 Cr for the year against the G/D sheet's ₹1.49 Cr. TY is now the whole of TY; only G/D % is like to like.
    Last year is the whole of last year either way (l2l_bounds keeps every rupee of it)."""
    import exec_snapshot as ES
    key, amt = L.COL_STORE_LABEL, L.COL_AMOUNT
    hist = df[df[key] == store]
    bounds = ES.l2l_bounds(hist, key, amt, {}, asof)
    out = {}
    for kind in ("MTD", "YTD"):
        cur, pri = L.report_frames(df, kind, asof=asof)
        cur, pri = cur[cur[key] == store], pri[pri[key] == store]
        c_l2l, p_l2l = ES.l2l_frames(cur, pri, bounds, key)
        out[kind] = (cur, p_l2l, c_l2l)
    return out


def _gd_table(L, frames, by, labels, order, width, font_px):
    import festive_admin as FADM
    amt = L.COL_AMOUNT
    rows = []
    sums = {}
    for kind in ("MTD", "YTD"):
        c, p, cl = frames[kind]
        g_ = lambda f: f.assign(_g=by(f)).groupby("_g")[amt].sum()
        sums[kind] = (g_(c), g_(p), g_(cl))
    for g in order + ["TOTAL"]:
        r = {"g": g}
        for kind in ("MTD", "YTD"):
            ty_s, ly_s, tl_s = sums[kind]
            pick = (lambda x: float(x.sum())) if g == "TOTAL" else (lambda x: float(x.get(g, 0.0)))
            ty, ly, tl = pick(ty_s), pick(ly_s), pick(tl_s)
            r[f"{kind}_ty"], r[f"{kind}_ly"] = ty, ly          # TY = all of TY; LY = all of LY
            r[f"{kind}_gd"] = ((tl - ly) / ly * 100) if ly > 0 else ("new" if ty else None)   # growth like to like
        if g == "TOTAL" or any(r[f"{k}_ty"] or r[f"{k}_ly"] for k in ("MTD", "YTD")):
            rows.append(r)
    spec = [("g", "text", labels), ("MTD_ty", "money", "MTD TY"), ("MTD_ly", "money", "MTD LY"),
            ("MTD_gd", "gd", "MTD G/D %"), ("YTD_ty", "money", "YTD TY"), ("YTD_ly", "money", "YTD LY"),
            ("YTD_gd", "gd", "YTD G/D %")]
    return FADM.table_image(rows[:-1], spec, width, font_px=font_px, total_row=rows[-1])


def _contribution(L, frames, width, font_px):
    """Gender share of the store's sales — this month, this year, last year — a 100% bar each."""
    from PIL import Image, ImageDraw
    amt = L.COL_AMOUNT
    cols = {"Men": (31, 78, 121), "Women": (178, 34, 102), "Kids": (230, 145, 56)}
    by = lambda f: f["Men/Women/Child"].map(_GENDER).fillna("Men")
    series = [("This month", frames["MTD"][0]), ("This year", frames["YTD"][0]), ("Last year, same days", frames["YTD"][1])]
    reg, bold = _ft(font_px)
    rh = int(font_px * 2.0)
    lab_w = int(font_px * 11)
    img = Image.new("RGB", (width, rh * len(series) + int(font_px * 1.8)), (255, 255, 255))
    d = ImageDraw.Draw(img)
    for i, (name, f) in enumerate(series):
        # ★ 4 Dec 2026: a group can net NEGATIVE in a window (CMH Road, Dec: a ₹2,624 kids return against ₹2,299 of
        # kids sales) — it gets no width, and the shares are of the groups that sold (the page crashed otherwise)
        s = f.assign(_g=by(f)).groupby("_g")[amt].sum().clip(lower=0)
        tot = float(s.sum())
        y = i * rh + 4
        d.text((0, y + (rh - font_px) // 2 - 4), name, font=bold, fill=(20, 20, 20))
        x = lab_w
        for g in ("Men", "Women", "Kids"):
            share = float(s.get(g, 0.0)) / tot if tot else 0
            w = (width - lab_w) * share
            d.rectangle([x, y, x + w, y + rh - 10], fill=cols[g])
            if w > font_px * 3.5:
                d.text((x + 8, y + (rh - 10 - font_px) // 2 - 2), f"{share * 100:,.1f}%", font=bold, fill=(255, 255, 255))
            x += w
    ly = rh * len(series) + 6
    x = lab_w
    for g, c in cols.items():
        d.rectangle([x, ly + 4, x + font_px, ly + 4 + font_px], fill=c)
        d.text((x + font_px + 8, ly), g, font=reg, fill=(20, 20, 20))
        x += font_px * 7
    return img


def brand_gender_page(L, df, asof, store, code=None, font_px=34):
    """[PIL page] — the new page two of the manager pack (Manav, 12 Nov 2026): brand G/D, gender G/D and gender
    contribution, month and year, like to like, for this store."""
    global MARGIN, CONTENT_W
    asof = pd.Timestamp(asof)
    _keep = (MARGIN, CONTENT_W)
    MARGIN = PRINT_MARGIN
    CONTENT_W = PAGE_W - 2 * MARGIN
    try:
        fr = _bg_frames(L, df, asof, store)
        brand = lambda f: L.brand_line_vfl(f).map(_BRAND_FOLD).fillna("Manyavar")
        gender = lambda f: f["Men/Women/Child"].map(_GENDER).fillna("Men")
        sheet = _Sheet(store, asof, "", bounded=True, footer=False)
        sheet.put(_heading(CONTENT_W, f"{store} — targets, brand & gender",
                           f"as of {asof:%d %b %Y}  ·  growth like to like (the store's own comparable days)"), gap=26)
        # ★ the four slabs (moved here from page one, 12 Nov 2026) — the month's achievement against SUPER A / A / B / C
        try:
            import slabs as _SL
            slab = _SL.for_store(code, asof)
        except Exception:
            slab = {}
        if slab:
            ach = SN.store_kpis(L, df, asof, "MTD", store)["ty"]["sale"]
            sheet.put(slab_strip(CONTENT_W, ach, slab, asof, font_px=font_px), gap=34)
        else:
            sheet.put(_caption(CONTENT_W, "MTD target slabs", f"not set for {asof:%b %Y} — the month's target is B"), gap=26)
        sheet.put(_caption(CONTENT_W, "Brand — growth / degrowth", "Manyavar, Mohey, Twamev: this year against last"), gap=8)
        sheet.put(_gd_table(L, fr, brand, "BRAND", ["Manyavar", "Mohey", "Twamev"], CONTENT_W, font_px), gap=34)
        sheet.put(_caption(CONTENT_W, "Gender — growth / degrowth", "Men, Women, Kids: this year against last"), gap=8)
        sheet.put(_gd_table(L, fr, gender, "GENDER", ["Men", "Women", "Kids"], CONTENT_W, font_px), gap=34)
        sheet.put(_caption(CONTENT_W, "Gender contribution", "each gender's share of the store's sales"), gap=8)
        sheet.put(_contribution(L, fr, CONTENT_W, font_px), gap=34)
        # ★ the team's week by day in the room left (Manav, 13 Nov 2026) — sized to fit, every salesperson listed
        try:
            grid, n = staff_week_grid(L, df, asof, store, CONTENT_W, sheet.room() - 4, font_px=min(font_px, 30))
        except Exception as e:                    # a failure says so on the page, never a silent blank
            grid, n = None, None
            sheet.put(_caption(CONTENT_W, "Team — the week by day", f"could not be built ({type(e).__name__})"), gap=0)
        if grid is not None:
            sheet.put(grid, gap=0)
        elif n:
            sheet.put(_caption(CONTENT_W, "Team — the week by day",
                               f"{n} salespeople do not fit this page; the full team is on the team page"), gap=0)
        return sheet.images()
    finally:
        MARGIN, CONTENT_W = _keep


# ── Google reviews: one line at the end of the manager pack (Manav, 3 Dec 2026) ─────────────────────────────────
# "dont show the region thing, just show the stores own data, that too a small one line table is enough" — on a
# page towards the end. The line goes under the team detail when the last page has room, else on a short page of
# its own. Same source and pairing as the ⭐ Google Reviews tab (reviews.load_best + reviews.build), so the
# figures always agree with it.
def reviews_inputs(L, df):
    """(reviews, bills) once per run — None when no review source answers."""
    import reviews as RV
    rv, _src = RV.load_best()
    if rv is None or rv.empty:
        return None
    bb = df[df[L.COL_BILL_UID].notna()]
    bills = bb.groupby([L.COL_STORE_LABEL, "date"])[L.COL_BILL_UID].nunique().reset_index()
    bills.columns = ["store", "date", "bills"]
    return rv, bills


def _reading(store, asof):
    """The store's Google rating and total as read the morning after `asof` (or the last reading before)."""
    import google_reviews as G
    s = pd.read_csv(G.SNAPSHOT_CSV, parse_dates=["date"])
    s = s[(s["store"] == store) & (s["date"] <= pd.Timestamp(asof) + pd.Timedelta(days=1))]
    if s.empty:
        return None, None
    r = s.sort_values("date").iloc[-1]
    return r["rating"], r["total_reviews"]


def reviews_line(L, df, asof, store, width, font_px=30, inputs=None):
    """[PIL] caption + ONE-row table of the store's own review figures, or None if the store is not covered."""
    import festive_admin as FADM
    import reviews as RV
    asof = pd.Timestamp(asof)
    inputs = reviews_inputs(L, df) if inputs is None else inputs
    if inputs is None:
        raise RuntimeError("no Google reading available")   # said on the page, never a silent gap
    rv, bills = inputs
    rv, bills = rv[rv["store"] == store], bills[bills["store"] == store]
    if rv.empty:
        return None
    rep = RV.build(rv, bills, asof)
    get = lambda k, c: (rep[k].loc[store, c] if store in rep[k].index else None)
    rating, total = _reading(store, asof)
    # ★ DAY, MONTH AND YEAR, EACH AGAINST ITS OWN BILLS (Manav, 6 Dec 2026: "its day reviews, against bills for the
    # day. and the same for MTD, and ytd"). One row per window, so the reviews and the bills behind every rate sit
    # side by side. Bills are those of the days Google was read (reviews.build pairs them), so the year starts at
    # 23 Aug, when reading began, and the row says so. Not read = blank, never 0.
    win = rep.get("_windows") or {}
    start = pd.Timestamp("2026-08-23")
    rows = []
    for k, label in (("Day", f"DAY · {asof:%d %b}"),
                     ("MTD", f"MTD · {asof.replace(day=1):%d %b}–{asof:%d %b}"),
                     ("YTD", f"YTD · {max(start, win.get('YTD', (start,))[0]):%d %b}–{asof:%d %b}")):
        read = get(k, "Days") not in (None, 0)
        rows.append({"p": label,
                     "rv": int(get(k, "Reviews")) if read else None,
                     "bl": int(get(k, "Bills") or 0) if read else None,
                     "rt": get(k, "Rate %") if read else None,
                     "dy": int(get(k, "Days")) if read else None})
    spec = [("p", "text", "PERIOD"), ("rv", "int", "REVIEWS"), ("bl", "int", "BILLS"),
            ("rt", "pct", "REVIEWS PER 100 BILLS"), ("dy", "int", "DAYS READ")]
    table = FADM.table_image(rows, spec, width, font_px=font_px, spread_numbers=True)
    head = ("Rating " + (f"{rating:.1f} / 5" if rating is not None and pd.notna(rating) else "not read")
            + (f" · {int(total):,} reviews on Google" if total is not None and pd.notna(total) else ""))
    cap = _caption(width, "Google reviews",
                   f"{head} · new reviews against the store's bills on the same days · Google is read every "
                   "morning since 23 Aug · a blank = not read, not zero")
    return _stack([cap, table], gap=8)


def _bottom_of_content(page, foot_from):
    """The last row above `foot_from` with anything drawn on it."""
    import numpy as np
    a = np.asarray(page.convert("RGB"))[:foot_from]
    ink = (a < 235).any(axis=2).any(axis=1)
    idx = np.nonzero(ink)[0]
    return int(idx[-1]) if len(idx) else 0


def flows_inputs():
    """Online orders + GRT files for every store, once per run (store_flows.inputs); the exception itself when the
    shared drives cannot be read, so each store's page can say so."""
    import store_flows as FL
    try:
        return FL.inputs()
    except Exception as e:
        return e


def _flow_blocks(L, asof, store, W, flows):
    """★ 11 Dec 2026 (Manav: "i want both of these things to be part of the SM report … as 2 more tables below the
    google reviews"): online orders (Browntape) and stock out (GRT, by where it went) for a STORE; nothing for a
    name that is not a store (the portfolio packs call with_reviews too)."""
    import store_flows as FL
    try:
        m = L.load_store_master().set_index("tableau_name")
        code = int(m.loc[store, "code"]) if store in m.index else None
    except Exception:
        code = None
    if code is None:
        return []
    if isinstance(flows, Exception):
        return [_caption(W, "Online orders and stock out", f"could not be read ({type(flows).__name__})")]
    try:
        return FL.blocks(flows, code, asof, W)
    except Exception as e:                    # never a silent blank
        return [_caption(W, "Online orders and stock out", f"could not be drawn ({type(e).__name__})")]


def _addon_pages(L, df, asof, store):
    """★ 19 Dec 2026 — Manav (#46): "add this to all the manager packs, and add this before all the stock data, so
    basically after the salesman table". The add-on page (addons_page.py) goes after the team pages and before the
    reviews / online orders / stock-out blocks and the stock actions pages. Both the dashboard's packs and the WhatsApp
    sender's go through with_reviews, so this one call puts it in every manager pack. A store the frozen study does not
    cover (a new store) gets no page; a failure says so on a page of its own, never a silent gap. No loader (L is
    None — only tests that look at the reviews line alone) means nothing to draw from: no page."""
    if L is None:
        return []
    try:
        import addons_page as AP
        m = L.load_store_master()
        hit = m[m["tableau_name"].astype(str) == str(store)]
        code = int(hit["code"].iloc[0]) if len(hit) and str(hit["code"].iloc[0]).strip() not in ("", "nan") else None
        return AP.page(L, df, asof, store, code)
    except Exception as e:
        from PIL import Image
        W = PAGE_W - 2 * PRINT_MARGIN
        page = Image.new("RGB", (PAGE_W, PAGE_H), "white")
        page.paste(_caption(W, f"{store} — add-ons", f"could not be built ({type(e).__name__}: {str(e)[:80]})"),
                   (PRINT_MARGIN, PRINT_MARGIN))
        return [page]


def with_reviews(pages, L, df, asof, store, inputs=None, flows=None):
    """The pack's pages with the Google reviews line at the end — and, ★ 11 Dec 2026, the online orders and stock-out
    tables under it when `flows` (flows_inputs()) is given: under the last page's content when it all fits, else on
    a page of its own. A failure says so on the page; a store Google does not cover gets no reviews line."""
    from PIL import Image
    if not pages:
        return pages
    add = _addon_pages(L, df, asof, store)
    n0 = len(pages)
    out = _with_reviews_tail(list(pages) + add, L, df, asof, store, inputs, flows)
    if not add:
        return out
    # ★ 19 Dec 2026 — Manav: "make the add-on page PAGE 2 of the pack" (it was after the team pages, #46). The pack is
    # built exactly as before, then the add-on page(s) move to right after page 1; every other page keeps its order
    # and its pixels.
    k = len(add)
    return list(out[:1]) + list(out[n0:n0 + k]) + list(out[1:n0]) + list(out[n0 + k:])


def _with_reviews_tail(pages, L, df, asof, store, inputs=None, flows=None):
    """with_reviews' reviews / online orders / stock-out step, unchanged (pages already carry the add-on page)."""
    from PIL import Image
    W = PAGE_W - 2 * PRINT_MARGIN
    try:
        block = reviews_line(L, df, asof, store, W, inputs=inputs)
    except Exception as e:                    # never a silent blank
        block = _caption(W, "Google reviews", f"could not be read ({type(e).__name__})")
    extra = _flow_blocks(L, asof, store, W, flows) if flows is not None else []
    parts = ([block] if block is not None else []) + extra
    if not parts:
        return pages
    block = _stack(parts, gap=40)
    last = pages[-1].copy()
    foot_from = int(last.height * 0.95)       # the footer band of the team page
    y = _bottom_of_content(last, foot_from) + 60
    if y + block.height <= foot_from - 20:
        last.paste(block, (PRINT_MARGIN, y))
        return list(pages[:-1]) + [last]
    page = Image.new("RGB", (PAGE_W, PAGE_H), "white")
    head = _heading(W, f"{store} — Google reviews" + (", online orders, transfers & stock out" if extra else ""),
                    f"as of {pd.Timestamp(asof):%d %b %Y}")
    page.paste(head, (PRINT_MARGIN, PRINT_MARGIN))
    page.paste(block, (PRINT_MARGIN, PRINT_MARGIN + head.height + 26))
    return list(pages) + [page]
