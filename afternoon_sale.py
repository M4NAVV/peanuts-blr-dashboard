"""The afternoon sale pictures — ONE place that draws them (moved here from the WhatsApp sender, 26 Oct 2026).

Used twice: the dashboard's 🕒 Afternoon Sales tab (look + download the seven as a zip) and the WhatsApp sender
(peanuts-whatsapp-sender/afternoon.py, which imports this file from its dashboard checkout and only SENDS).
One copy, so a change to a layout shows up in both and the two can never disagree.

★ WHERE THE NUMBERS COME FROM (Manav, 26 Oct 2026). One person in the back office types every store's net sales
till 3:30 into the afternoonsales tab, plus today's target for the 20 VFL stores, then ticks SEND.

★ THE LAYOUT IS HIS, THE LOOK IS THE BRAND'S. The seven images copy the segregation of the sheets he used to
make by hand (Siliguri by mall, outstation by city, VFL ranked, store-wise by city and location, a block-wise
summary) and are drawn in the Peanuts brand: green #14532d, amber, ivory, Hanken Grotesk, the horizontal
colour-on-light lockup.

★ STOREMASTER DECIDES WHO IS OPEN ("follow the storemaster as the source of truth"). A store with a CLOSURE DATE
on or before the day is left out of every picture and every count.

★ BLANK IS NOT ZERO. A blank cell is a figure that never arrived: shown as "—", never added, never counted live,
and named in the footer. Zero is a store that sold nothing.

★ CHROME DRAWS THEM. The Docker image installs chromium for this (Dockerfile); locally the Mac's Chrome is used.

    python afternoon_sale.py               # the 25 Oct 2026 sample → out_afternoon/sample/
"""
from __future__ import annotations

import base64
import csv
import datetime as dt
import html
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


HERE = Path(__file__).resolve().parent
OUT = HERE / "out_afternoon"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

AFTERNOON_GID = "1530153030"     # the `afternoonsales` tab
STOREMASTER_GID = "1723658342"   # the `storemaster` tab

# ── who is where, in his order ─────────────────────────────────────────────────────────────────────────────────
# Codes, never names (a POS rename once stranded 13 crore of history). The names are his, as on his sheets.
SILIGURI = [   # (block, [(code, name)])
    ("CITY CENTRE MALL", [(56, "MANYAVAR"), (45, "GINI & JONY"), (37, "COLOR PLUS"), (23, "MADAME"),
                          (81, "NUMERO UNO"), (42, "SABHYATA"), (83, "MINI KLUB"), (95, "AURELIA"), (98, "TURTLE")]),
    ("COSMOS MALL", [(18, "GINI & JONY"), (22, "MADAME"), (47, "TURTLE"), (25, "BINGE"), (6, "SUCCESS"),
                     (9, "COBB"), (88, "VH")]),
    ("PLANET MALL", [(58, "MANYAVAR & MOHEY")]),
    ("ON ROAD", [(35, "CASUAL HCR"), (10005, "MANYAVAR SEVOKE ROAD")]),
    ("VEGA MALL", [(10, "CALVIN KLEIN")]),
]
OUTSTATION = [  # (city, [(code, name)])
    ("KOLKATA", [(41, "CP CITY CENTRE"), (40, "CP MANISQUARE"), (61, "MANYAVAR MANISQUARE"), (68, "TURTLE GORIA"),
                 (96, "TURTLE MANISQUARE"), (90, "MANYAVAR RAJARHAT CC2"), (101, "MANYAVAR & MOHEY FAIR FIELD")]),
    ("DURGAPUR", [(64, "SABHYATA")]),
    ("GUWAHATI", [(69, "TURTLE CITY CENTRE"), (89, "MANYAVAR CITY CENTRE"), (93, "SABHYATA CITY CENTRE")]),
    ("JAMSHEDPUR", [(54, "COLORPLUS")]),
    ("BHUBANESWAR", [(62, "SABHYATA")]),
    ("GANGTOK", [(82, "MADAME"), (104, "TURTLE")]),
    ("ROURKELA", [(74, "BINGE")]),
    ("AGARTALA", [(91, "MANYAVAR & MOHEY")]),
    ("MALDA", [(92, "MANYAVAR & MOHEY")]),
    ("JORHAT", [(97, "MANYAVAR & MOHEY")]),
    ("SILCHAR", [(105, "MANYAVAR & MOHEY")]),
    ("DIBRUGARH", [(106, "MANYAVAR & MOHEY")]),
]
SOUTH = [(107, "GRAND KAMRAJ ROAD"), (108, "COMMERCIAL STREET"), (109, "KAMRAJ ROAD"), (110, "M.G. ROAD"),
         (111, "ORION MALL"), (112, "JAYANAGAR"), (113, "CMH ROAD"), (114, "DVG ROAD")]
# ★ SOUTH'S NON VFL STORES (Manav, 17 Dec 11:52 / 12:00: "for south it goes in 2 sub sections, VFL and Non VFL, then
# south total … the non VFL can show subsections as the brands"). They sit INSIDE South, after its VFL stores, brand
# by brand, never on the VFL pages. Indian Garage is named here; a LATER South store joins by itself from storemaster:
# not on a layout above, PRINCIPAL not VFL, state Karnataka, first bill from 1 Dec 2026 up to the day, open.
# East & NE is untouched — its mall counters stay where they are (Manav, 17 Dec 11:26: "no" to moving them).
NON_VFL = [(115, "INDIAN GARAGE")]


def non_vfl(d: "Day") -> list[int]:
    """South's NON VFL codes for this day: the named ones plus any new non-VFL South store storemaster knows."""
    fixed = {c for _, g in SILIGURI for c, _ in g} | {c for _, g in OUTSTATION for c, _ in g} | {c for c, _ in SOUTH}
    out = [c for c, _ in NON_VFL if c not in d.closed]
    for c, m in sorted(d.master.items()):
        if c in fixed or c in out or c in d.closed:
            continue
        if str(m.get("PRINCIPAL", "")).strip().upper() == "VFL":
            continue
        if str(m.get("STATE", "")).strip().upper() != "KARNATAKA":
            continue                                               # a new East store is not South's; check() names it
        first = _date(m.get("FIRST BILL DATE"))
        if first and dt.date(2026, 12, 1) <= first <= d.date:     # new stores only — never sweep up a legacy row
            out.append(c)
    return out
VFL = {  # (region, format) -> [(code, name in the ranked tables, short name for "No. 1 store")]
    ("EAST", "MANYAVAR & MOHEY"): [(58, "MANYAVAR & MOHEY PLANET MALL", "Planet Mall"),
                                   (106, "MANYAVAR & MOHEY DIBRUGARH", "Dibrugarh"),
                                   (101, "MANYAVAR & MOHEY FAIR FIELD", "Fair Field"),
                                   (97, "MANYAVAR & MOHEY JORHAT", "Jorhat"), (92, "MANYAVAR & MOHEY MALDA", "Malda"),
                                   (91, "MANYAVAR & MOHEY AGARTALA", "Agartala"),
                                   (105, "MANYAVAR & MOHEY SILCHAR", "Silchar")],
    ("EAST", "MANYAVAR"): [(10005, "MANYAVAR SEVOKE ROAD", "Sevoke Road"),
                           (56, "MANYAVAR CITY CENTRE SILIGURI", "City Centre Siliguri"),
                           (89, "MANYAVAR CITY CENTRE GUWAHATI", "City Centre Guwahati"),
                           (90, "MANYAVAR RAJARHAT CC2", "Rajarhat CC2"), (61, "MANYAVAR MANISQUARE", "Manisquare")],
    ("SOUTH", "MANYAVAR & MOHEY"): [(107, "GRAND KAMRAJ ROAD", "Grand Kamraj Road"), (112, "JAYANAGAR", "Jayanagar"),
                                    (111, "ORION MALL", "Orion Mall"), (110, "M.G. ROAD", "M.G. Road"),
                                    (108, "COMMERCIAL STREET", "Commercial Street")],
    ("SOUTH", "MANYAVAR"): [(114, "DVG ROAD", "DVG Road"), (109, "KAMRAJ ROAD", "Kamraj Road"),
                            (113, "CMH ROAD", "CMH Road")],
}
# ★ A NEW STORE PLACES ITSELF FROM STOREMASTER (T36 step 2, Manav 17 Dec 12:40: "important to get done"). The team fills
# only storemaster (+ Targets New and the afternoonsales row); a code open there, first bill from NEW_FROM up to the
# day, on none of the layouts above, is placed by the same rules everywhere:
#   KARNATAKA → South (VFL: the South list + its VFL format block; non-VFL: `non_vfl` below, brand by brand);
#   else East & NE — CITY SILIGURI → the Siliguri block its LOCATION names (City Centre / Cosmos / Planet / Vega, else
#   On Road); any other city → that city's Outstation band (a new band at the end if the city is new); a VFL store
#   also joins its region's VFL block by format (STORE NAME with MOHEY → "MANYAVAR & MOHEY", else "MANYAVAR").
# The named lists above always WIN; derivation only fills codes they do not hold. Never a legacy row (NEW_FROM).
NEW_FROM = dt.date(2026, 12, 1)
NON_STORE_CODES = {1001}                                 # head office (master_lookup.NON_STORE_CODES)


@dataclass
class Layout:
    siliguri: list
    outstation: list
    south: list
    vfl: dict
    placed: list                                         # [(code, where)] derived this run, for the footnote / log


def _fixed_codes() -> set[int]:
    return ({c for _, g in SILIGURI for c, _ in g} | {c for _, g in OUTSTATION for c, _ in g}
            | {c for c, _ in SOUTH} | {c for c, _ in NON_VFL})


def _new_codes(d: "Day") -> list[int]:
    fixed = _fixed_codes()
    out = []
    for c, m in sorted(d.master.items()):
        if c in fixed or c in d.closed or c in NON_STORE_CODES:
            continue
        first = _date(m.get("FIRST BILL DATE"))
        if first and NEW_FROM <= first <= d.date:
            out.append(c)
    return out


def _is_vfl(m: dict) -> bool:
    return str(m.get("PRINCIPAL", "")).strip().upper() == "VFL"


def _vfl_format(m: dict) -> str:
    return "MANYAVAR & MOHEY" if "MOHEY" in str(m.get("STORE NAME", "")).upper() else "MANYAVAR"


def _city_key(city: str) -> str:
    """Storemaster spells some cities differently from his bands (BHUBANESHWAR / BHUBANESWAR)."""
    return re.sub(r"[^A-Z]", "", city.upper()).replace("SH", "S")


def layout(d: "Day") -> Layout:
    """His layouts, plus any new store storemaster knows, placed by the rules above. Copies — the constants never move."""
    sil = [(b, list(g)) for b, g in SILIGURI]
    out = [(c, list(g)) for c, g in OUTSTATION]
    south = list(SOUTH)
    vfl = {k: list(v) for k, v in VFL.items()}
    placed = []
    for c in _new_codes(d):
        m = d.master[c]
        brand = str(m.get("STORE NAME", "")).strip().upper()
        loc = str(m.get("LOCATION", "")).strip().upper()
        city = str(m.get("CITY", "")).strip().upper()
        state = str(m.get("STATE", "")).strip().upper()
        if state == "KARNATAKA":
            if not _is_vfl(m):
                continue                                 # South non-VFL: `non_vfl` places it, brand by brand
            south.append((c, loc))
            vfl[("SOUTH", _vfl_format(m))].append((c, loc, loc.title()))
            placed.append((c, "South VFL"))
            continue
        if city == "SILIGURI":
            block = next((b for b, key in (("CITY CENTRE MALL", "CITY CENTRE"), ("COSMOS MALL", "COSMOS"),
                                           ("PLANET MALL", "PLANET"), ("VEGA MALL", "VEGA")) if key in loc), "ON ROAD")
            next(g for b, g in sil if b == block).append((c, brand))
            placed.append((c, f"Siliguri · {block}"))
        else:
            band = next((g for name, g in out if _city_key(name) == _city_key(city)), None)
            if band is None:
                band = []
                out.append((city, band))
            band.append((c, f"{brand} {loc}" if loc and loc != city else brand))
            placed.append((c, f"Outstation · {city}"))
        if _is_vfl(m):
            fmt = _vfl_format(m)
            short = (loc or city).title()
            vfl[("EAST", fmt)].append((c, f"{fmt} {loc or city}", short))
    return Layout(sil, out, south, vfl, placed)


# Image 5 (store-wise) reads city / location / brand. Storemaster's own words, except where his sheet names a
# place or a brand differently (Planet Mall is storemaster's "Sevok Road" 58; 18 and 45 trade as Gini & Jony).
STOREWISE_OVERRIDE = {
    58: ("SILIGURI", "PLANET MALL", "MANYAVAR & MOHEY"), 10005: ("SILIGURI", "SEVOKE ROAD", "MANYAVAR"),
    45: (None, None, "GINI & JONY"), 18: (None, None, "GINI & JONY"), 68: (None, "GORIA", None),
    37: (None, None, "COLOR PLUS"), 83: (None, None, "MINI KLUB"), 88: (None, None, "VH"),
    69: (None, "CITY CENTRE", None), 89: (None, "CITY CENTRE", None), 93: (None, "CITY CENTRE", None),
    82: (None, "M G MARG", None), 62: ("BHUBANESWAR", "BHUBANESWAR", None), 101: (None, "FAIR FIELD", None),
    74: (None, "ROURKELA", None),
}


# ── the data ───────────────────────────────────────────────────────────────────────────────────────────────────
@dataclass
class Day:
    date: dt.date
    taken: str                      # "15:30", or "" if not typed
    sale: dict[int, float | None]   # every listed store; None = blank (not received)
    target: dict[int, float | None]
    master: dict[int, dict]         # storemaster row by code
    closed: set[int]                # storemaster says closed on or before `date`


def _num(s) -> float | None:
    s = str(s if s is not None else "").replace(",", "").replace("₹", "").strip()
    if s in ("", "-", "—"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _date(s) -> dt.date | None:
    s = str(s or "").strip()
    for f in ("%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y", "%d-%B-%Y", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def _csv_url(gid: str) -> str:
    """The tab's CSV export, on the same workbook the dashboard reads (derived, not another secret)."""
    base = os.environ.get("PORTFOLIO_CSV_URL", "") or os.environ.get("SHEET_CSV_URL", "")
    if not base:
        try:                                            # the dashboard: Streamlit secrets, as portfolio_loader reads them
            import portfolio_loader as PL
            base = PL._sheet_url() or ""
        except Exception:
            base = ""
    m = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", base)
    if not m:
        raise SystemExit("PORTFOLIO_CSV_URL is not set, so the workbook cannot be found")
    return f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=csv&gid={gid}"


def _fetch(gid: str) -> list[list[str]]:
    import requests
    r = requests.get(_csv_url(gid), timeout=60)
    r.raise_for_status()
    return list(csv.reader(io.StringIO(r.content.decode("utf-8"))))


def parse(tab: list[list[str]], master_rows: list[list[str]]) -> Day:
    cell = lambda r, c: tab[r][c] if r < len(tab) and c < len(tab[r]) else ""
    day = _date(cell(1, 1))
    if day is None:
        raise ValueError(f"the DATE cell (B2) holds {cell(1, 1)!r}, not a date")
    head = [h.strip().upper() for h in tab[3]]
    ci = head.index("STORE CODE")
    cs = next(i for i, h in enumerate(head) if h.startswith("NET SALES"))
    ct = next((i for i, h in enumerate(head) if h.startswith("TODAY TARGET")), None)
    sale, target = {}, {}
    for row in tab[4:]:
        code = _num(row[ci] if ci < len(row) else "")
        if code is None:
            continue                                   # the TOTAL / STORES FILLED rows
        code = int(code)
        sale[code] = _num(row[cs] if cs < len(row) else "")
        target[code] = _num(row[ct]) if ct is not None and ct < len(row) else None
    mh = [h.strip().upper() for h in master_rows[0]]
    master, closed = {}, set()
    for row in master_rows[1:]:
        # ★ storemaster has TWO "LOCATION" columns (J = the place, AI = a Google Maps link); the first of a name wins
        r = {}
        for h, v in zip(mh, row):
            r.setdefault(h, v)
        c = _num(r.get("STORE CODE"))
        if c is None:
            continue
        master[int(c)] = r
        shut = _date(r.get("CLOSURE DATE"))
        if shut and shut <= day:
            closed.add(int(c))
    return Day(day, cell(1, 3).strip(), sale, target, master, closed)


def load() -> Day:
    return parse(_fetch(AFTERNOON_GID), _fetch(STOREMASTER_GID))


def check(d: Day, today: dt.date) -> list[str]:
    """Reasons not to send. Empty = go."""
    why = []
    if d.date != today:
        why.append(f"the sheet's DATE is {d.date:%d %b %Y}, not today ({today:%d %b %Y}) — yesterday's figures?")
    L = layout(d)
    listed = ({c for _, g in L.siliguri for c, _ in g} | {c for _, g in L.outstation for c, _ in g}
              | {c for c, _ in L.south} | set(non_vfl(d)))
    # ★ A STRAY IS NOW ONLY A CODE STOREMASTER DOES NOT KNOW (T36 step 2): a store it knows is placed by `layout`.
    stray = sorted(c for c in set(d.sale) - listed if c not in d.master)
    if stray:
        why.append(f"store code(s) {stray} are in the tab but not in storemaster — add them to storemaster first")
    unplaced = sorted(c for c in set(d.sale) - listed if c in d.master and c not in d.closed)
    if unplaced:
        why.append(f"store code(s) {unplaced} are in storemaster but cannot be placed — check STATE / CITY / "
                   f"FIRST BILL DATE (a first bill before {NEW_FROM:%d %b %Y} is never placed by itself)")
    missing = sorted(c for c in listed - set(d.sale) if c not in d.closed)
    if missing:
        why.append(f"open store code(s) {missing} are missing from the tab")
    if all(v is None for v in d.sale.values()):
        why.append("no sales typed at all")
    return why


# ── numbers and words ──────────────────────────────────────────────────────────────────────────────────────────
def inr(v: float | None) -> str:
    """₹ with Indian grouping: 17,95,242."""
    if v is None:
        return "—"
    n = int(round(v))
    s, neg = str(abs(n)), n < 0
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join(re.findall(r"\d{1,2}", head[::-1]))[::-1] if head else ""
        s = f"{head},{tail}"
    return ("−" if neg else "") + "₹" + s


def pct(a: float | None, b: float | None, dp: int = 0) -> str:
    return "—" if a is None or not b else f"{100 * a / b:.{dp}f}%"


def esc(s) -> str:
    return html.escape(str(s))


def _sum(vals) -> float:
    return float(sum(v for v in vals if v is not None))


# ── the look ───────────────────────────────────────────────────────────────────────────────────────────────────
GREEN, AMBER, IVORY, INK, QUIET, RULE, MARIGOLD, STONE, SAND = (
    "#14532d", "#e8a33d", "#f6f1e7", "#101814", "#7b847e", "#e2e3de", "#a8771c", "#f3f3f0", "#efe3c8")

CSS = f"""
@import url('https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;500;600;700;800&display=block');
*{{box-sizing:border-box}}
html,body{{margin:0;background:{STONE};font-family:'Hanken Grotesk',-apple-system,'Segoe UI',Roboto,sans-serif;color:{INK};
  font-variant-numeric:tabular-nums}}
.page{{width:1080px;padding:36px}}
.card{{background:#fff;border-radius:22px;overflow:hidden;box-shadow:0 2px 0 {RULE}}}
.hd{{background:{GREEN};color:#fff;padding:34px 44px 30px;display:flex;justify-content:space-between;align-items:flex-end}}
.kick{{color:{AMBER};font-weight:800;letter-spacing:.2em;font-size:17px;text-transform:uppercase;margin-bottom:8px}}
.ttl{{font-weight:800;font-size:44px;line-height:1.05;letter-spacing:-.01em}}
.dt{{text-align:right}} .dt .l{{color:#cfe3d6;font-size:17px}} .dt .v{{font-weight:800;font-size:36px;margin-top:4px}}
.tiles{{display:grid;grid-template-columns:repeat(4,1fr);border-bottom:1px solid {RULE}}}
.tile{{padding:22px 26px;border-right:1px solid {RULE}}} .tile:last-child{{border-right:0}}
.tile .k{{font-size:14px;letter-spacing:.12em;color:{QUIET};font-weight:700;text-transform:uppercase}}
.tile .v{{font-size:32px;font-weight:800;margin-top:6px;line-height:1.1}} .tile .v.hi{{color:{GREEN}}}
.body{{padding:26px 44px 10px}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:36px}}
.sec{{color:{MARIGOLD};font-weight:800;letter-spacing:.16em;font-size:15px;margin:18px 0 8px;text-transform:uppercase}}
table{{width:100%;border-collapse:collapse;font-size:21px}}
th{{text-align:left;font-size:13px;letter-spacing:.14em;color:{QUIET};font-weight:700;padding:10px 12px;border-bottom:2px solid {INK};
  text-transform:uppercase}}
th.r,td.r{{text-align:right}} th.c,td.c{{text-align:center}}
td{{padding:12px 12px;border-bottom:1px solid {RULE}}}
tr.zero td{{color:#a7aea9}}
tr.band td{{background:{IVORY};color:{MARIGOLD};font-weight:800;font-size:14px;letter-spacing:.14em;padding:9px 12px}}
tr.sub td{{background:{STONE};font-weight:800}}
tr.tot td{{background:{AMBER};font-weight:800;font-size:23px;color:{INK}}}
tr.grand td{{background:{GREEN};color:#fff;font-weight:800;font-size:23px}}
.rk{{display:inline-flex;width:34px;height:34px;border-radius:50%;align-items:center;justify-content:center;font-weight:800;
  font-size:16px;background:{STONE};color:{INK}}} .rk.top{{background:{AMBER}}}
.bar{{display:inline-block;width:110px;height:10px;border-radius:5px;background:{STONE};vertical-align:middle;position:relative}}
.bar i{{position:absolute;left:0;top:0;bottom:0;border-radius:5px;background:{GREEN}}}
.ft{{display:flex;justify-content:space-between;align-items:center;padding:20px 44px 26px;border-top:1px solid {RULE};margin-top:18px}}
.ft .n{{color:{QUIET};font-size:15px;max-width:720px;line-height:1.4}}
.ft img{{height:38px}}
table.grid td,table.grid th{{border:1px solid {RULE};font-size:17px;padding:8px 10px}}
table.grid th{{border-bottom:2px solid {INK}}}
"""


def _logo() -> str:
    b = (HERE / "assets" / "logo-horizontal.png").read_bytes()
    return "data:image/png;base64," + base64.b64encode(b).decode()


def page(kicker, title, d: Day, tiles, body, note) -> str:
    tl = "".join(f"<div class=tile><div class=k>{esc(k)}</div><div class='v{' hi' if i == 0 else ''}'>{esc(v)}</div></div>"
                 for i, (k, v) in enumerate(tiles))
    taken = f" · {esc(d.taken)}" if d.taken else ""
    return f"""<!doctype html><html><head><meta charset=utf-8><style>{CSS}</style></head><body><div class=page><div class=card>
<div class=hd><div><div class=kick>{esc(kicker)}</div><div class=ttl>{esc(title)}</div></div>
<div class=dt><div class=l>Afternoon sale{taken}</div><div class=v>{d.date:%d.%m.%Y}</div></div></div>
<div class=tiles>{tl}</div><div class=body>{body}</div>
<div class=ft><div class=n>{note}</div><img src="{_logo()}"></div></div></div></body></html>"""


def _row(name, v, cls="") -> str:
    z = " zero" if (v is None or v == 0) else ""
    return f"<tr class='{cls}{z}'><td>{esc(name)}</td><td class=r>{inr(v)}</td></tr>"


def _missing_note(d: Day, codes) -> str:
    gone = [c for c in codes if c not in d.closed and d.sale.get(c) is None]
    if not gone:
        return ""
    return " · <b>Not received</b> (shown —, not counted): " + ", ".join(str(c) for c in gone)


# ── the seven ──────────────────────────────────────────────────────────────────────────────────────────────────
def img_siliguri(d: Day) -> str:
    def block(name, rows):
        rows = [(c, n) for c, n in rows if c not in d.closed]
        if not rows:
            return "", 0.0
        tot = _sum(d.sale.get(c) for c, _ in rows)
        label = {"CITY CENTRE MALL": "CITY CENTRE", "COSMOS MALL": "COSMOS"}.get(name, name)
        h = (f"<div class=sec>{esc(name)}</div><table><tr><th>Brand / store</th><th class=r>Sale</th></tr>"
             + "".join(_row(n, d.sale.get(c)) for c, n in rows)
             + f"<tr class=sub><td>{esc(label)} TOTAL</td><td class=r>{inr(tot)}</td></tr></table>")
        return h, tot
    L = layout(d)
    parts = {name: block(name, rows) for name, rows in L.siliguri}
    left = "".join(parts[n][0] for n in ("CITY CENTRE MALL", "PLANET MALL"))
    right = "".join(parts[n][0] for n in ("COSMOS MALL", "ON ROAD", "VEGA MALL"))
    total = sum(t for _, t in parts.values())
    body = (f"<div class=cols><div>{left}</div><div>{right}</div></div>"
            f"<table style='margin-top:22px'><tr class=tot><td>SILIGURI STORE TOTAL</td><td class=r>{inr(total)}</td></tr></table>")
    tiles = [("Siliguri total", inr(total)), ("City Centre", inr(parts["CITY CENTRE MALL"][1])),
             ("Cosmos", inr(parts["COSMOS MALL"][1])), ("Planet Mall", inr(parts["PLANET MALL"][1]))]
    codes = [c for _, g in L.siliguri for c, _ in g]
    return page("Siliguri", "Siliguri — Mall & On Road", d, tiles, body,
                "Net sales till the afternoon cut-off" + _missing_note(d, codes))


def img_outstation(d: Day) -> str:
    rows, city_tot = [], {}
    L = layout(d)
    for city, stores in L.outstation:
        stores = [(c, n) for c, n in stores if c not in d.closed]
        if not stores:
            continue
        t = _sum(d.sale.get(c) for c, _ in stores)
        city_tot[city] = t
        rows.append(f"<tr class=band><td>{esc(city)}</td><td class=r>{inr(t) if len(stores) > 1 else ''}</td></tr>")
        rows += [_row(n, d.sale.get(c)) for c, n in stores]
    total = sum(city_tot.values())
    top = max(city_tot, key=city_tot.get) if city_tot else "—"
    body = (f"<table><tr><th>City / store</th><th class=r>Sale</th></tr>{''.join(rows)}"
            f"<tr class=tot><td>OUTSTATION TOTAL</td><td class=r>{inr(total)}</td></tr></table>")
    tiles = [("Outstation total", inr(total)), ("Kolkata", inr(city_tot.get("KOLKATA"))),
             ("Top city", top.title()), ("Cities", str(len(city_tot)))]
    codes = [c for _, g in L.outstation for c, _ in g]
    return page("East · Outstation", "Outstation — City Wise", d, tiles, body,
                "All East stores outside Siliguri" + _missing_note(d, codes))


def _ranked(d: Day, stores, label) -> tuple[list[str], float, float, float]:
    """Rows of one ranked block, and its (sale, sale where a target exists, target) — a pair over the same rows."""
    stores = [s for s in stores if s[0] not in d.closed]
    order = sorted(stores, key=lambda s: -(d.sale.get(s[0]) or 0))
    out = []
    for i, (c, name, _) in enumerate(order, 1):
        s, t = d.sale.get(c), d.target.get(c)
        w = 0 if s is None or not t else max(0.0, min(1.0, s / t))
        z = " zero" if not s else ""
        out.append(f"<tr class='{z.strip()}'><td class=c><span class='rk{' top' if i <= 3 else ''}'>{i}</span></td>"
                   f"<td>{esc(name)}</td><td class=r>{inr(t)}</td><td class=r><b>{inr(s)}</b></td>"
                   f"<td class=r><span class=bar><i style='width:{w * 100:.0f}%'></i></span></td>"
                   f"<td class=r><b>{pct(s, t) if s is not None else '—'}</b></td></tr>")
    sale = _sum(d.sale.get(c) for c, _, _ in stores)
    paired = [(d.sale.get(c) or 0.0, d.target.get(c)) for c, _, _ in stores if d.target.get(c)]
    ps, pt = sum(a for a, _ in paired), sum(b for _, b in paired)
    out.append(f"<tr class=sub><td></td><td>{esc(label)} TOTAL</td><td class=r>{inr(pt or None)}</td>"
               f"<td class=r>{inr(sale)}</td><td></td><td class=r>{pct(ps, pt)}</td></tr>")
    return out, sale, ps, pt


HEAD6 = ("<tr><th class=c>#</th><th>Store</th><th class=r>Today target</th><th class=r>Afternoon sale</th>"
         "<th></th><th class=r>Achieved</th></tr>")


def _band6(t) -> str:
    return f"<tr class=band><td colspan=6>{esc(t)}</td></tr>"


def img_vfl_region(d: Day, region: str) -> str:
    rows, sale, ps, pt, best = [], 0.0, 0.0, 0.0, (None, -1)
    V = layout(d).vfl
    for fmt, label in (("MANYAVAR & MOHEY", "MANYAVAR & MOHEY"), ("MANYAVAR", "MANYAVAR")):
        stores = V[(region, fmt)]
        r, s, a, b = _ranked(d, stores, label)
        rows += [_band6(f"{label} STORES")] + r
        sale, ps, pt = sale + s, ps + a, pt + b
        for c, _, short in stores:
            if c not in d.closed and (d.sale.get(c) or 0) > best[1]:
                best = (short, d.sale.get(c) or 0)
    rows.append(f"<tr class=grand><td></td><td>GRAND TOTAL</td><td class=r>{inr(pt or None)}</td><td class=r>{inr(sale)}</td>"
                f"<td></td><td class=r>{pct(ps, pt)}</td></tr>")
    tiles = [("Afternoon sale", inr(sale)), ("Day target", inr(pt or None)), ("Achieved", pct(ps, pt, 1)),
             ("No. 1 store", best[0] or "—")]
    codes = [c for f in ("MANYAVAR & MOHEY", "MANYAVAR") for c, _, _ in V[(region, f)]]
    return page(f"{region.title()} VFL stores", f"{region.title()} VFL Stores — Rank Wise", d, tiles,
                f"<table>{HEAD6}{''.join(rows)}</table>",
                "Ranked within each block by afternoon sale · Achieved = afternoon sale vs full-day target, over stores "
                "with a target" + _missing_note(d, codes))


def img_vfl_both(d: Day) -> str:
    rows, sale, ps, pt, live, active = [], 0.0, 0.0, 0.0, 0, 0
    V = layout(d).vfl
    for region, label in (("EAST", "EAST VFL"), ("SOUTH", "SOUTH VFL")):
        stores = V[(region, "MANYAVAR & MOHEY")] + V[(region, "MANYAVAR")]
        r, s, a, b = _ranked(d, stores, label)
        rows += [_band6(f"{label} STORES")] + r
        sale, ps, pt = sale + s, ps + a, pt + b
        op = [c for c, _, _ in stores if c not in d.closed]
        active += len(op)
        live += sum(1 for c in op if (d.sale.get(c) or 0) > 0)
    rows.append(f"<tr class=tot><td></td><td>EAST + SOUTH TOTAL</td><td class=r>{inr(pt or None)}</td><td class=r>{inr(sale)}</td>"
                f"<td></td><td class=r>{pct(ps, pt)}</td></tr>")
    tiles = [("Combined sale", inr(sale)), ("Day target", inr(pt or None)), ("Achieved", pct(ps, pt, 1)),
             ("Live stores", f"{live} / {active}")]
    codes = [c for v in V.values() for c, _, _ in v]
    return page("East + South VFL stores", "East + South VFL — Rank Wise", d, tiles,
                f"<table>{HEAD6}{''.join(rows)}</table>",
                "Ranked within each zone by afternoon sale · Achieved = afternoon sale vs full-day target · "
                "Live = sold something today" + _missing_note(d, codes))


def _place(d: Day, code: int) -> tuple[str, str, str]:
    m = d.master.get(code, {})
    city, loc, brand = (m.get("CITY", "") or "").upper(), (m.get("LOCATION", "") or "").upper(), \
                       (m.get("STORE NAME", "") or "").upper()
    o = STOREWISE_OVERRIDE.get(code, (None, None, None))
    return (o[0] or city).strip(), (o[1] or loc).strip(), (o[2] or brand).strip()


def _city_block(d: Day, codes: list[int], rows: list[str], cities: set, city_totals: bool = True) -> float:
    """Store rows city › location › brand, each city closing with its total. Returns the block's sale."""
    recs = sorted((_place(d, c) + (c,) for c in codes))
    bt = 0.0
    for city in sorted({r[0] for r in recs}):
        cities.add(city)
        last_city = last_loc = None
        ct = 0.0
        for cty, loc, brand, c in [r for r in recs if r[0] == city]:
            v = d.sale.get(c)
            ct += v or 0
            z = " class=zero" if not v else ""
            rows.append(f"<tr{z}><td><b>{esc(cty) if cty != last_city else ''}</b></td>"
                        f"<td>{esc(loc) if (cty, loc) != (last_city, last_loc) else ''}</td>"
                        f"<td>{esc(brand)}</td><td class=r>{inr(v)}</td></tr>")
            last_city, last_loc = cty, loc
        if city_totals:
            rows.append(f"<tr class=sub><td colspan=3>{esc(city)} TOTAL</td><td class=r>{inr(ct)}</td></tr>")
        bt += ct
    return bt


def img_storewise(d: Day) -> str:
    L = layout(d)
    east = [c for _, g in L.siliguri for c, _ in g] + [c for _, g in L.outstation for c, _ in g]
    south = [c for c, _ in L.south]
    nv = non_vfl(d)
    rows, grand, region_tot, cities = [], 0.0, {}, set()
    sub = lambda label, v: rows.append(f"<tr class=sub><td colspan=3>{esc(label)}</td><td class=r>{inr(v)}</td></tr>")
    for region, codes in (("EAST & NE", east), ("SOUTH", south)):
        codes = [c for c in codes if c not in d.closed]
        rows.append(f"<tr class=band><td colspan=4>{esc(region)}</td></tr>")
        if region == "SOUTH" and nv:
            # ★ SOUTH IN TWO SUB-SECTIONS (Manav, 17 Dec): VFL, then NON VFL brand by brand, then SOUTH TOTAL
            rows.append("<tr class=band><td colspan=4>VFL</td></tr>")
            vt = _city_block(d, codes, rows, cities)
            sub("VFL TOTAL", vt)
            rows.append("<tr class=band><td colspan=4>NON VFL</td></tr>")
            nt = 0.0
            for b in sorted({_place(d, c)[2] for c in nv}):
                part = [c for c in nv if _place(d, c)[2] == b]
                bt = _city_block(d, part, rows, cities, city_totals=False)   # brand total only (Manav 12:25)
                sub(f"{b} TOTAL", bt)
                nt += bt
            sub("NON VFL TOTAL", nt)
            rt = vt + nt
        else:
            rt = _city_block(d, codes, rows, cities)
        rows.append(f"<tr class=tot><td colspan=3>{esc(region)} TOTAL</td><td class=r>{inr(rt)}</td></tr>")
        region_tot[region] = rt
        grand += rt
    rows.append(f"<tr class=grand><td colspan=3>GRAND TOTAL</td><td class=r>{inr(grand)}</td></tr>")
    body = ("<table class=grid><tr><th>City</th><th>Location</th><th>Brand</th><th class=r>Sale</th></tr>"
            + "".join(rows) + "</table>")
    tiles = [("Grand total", inr(grand)), ("East & NE", inr(region_tot["EAST & NE"])),
             ("South", inr(region_tot["SOUTH"])), ("Cities", str(len(cities)))]
    return page("All stores · Region › City › Location", "Store Wise Sale — City & Location", d, tiles, body,
                "Every open store in storemaster" + _missing_note(d, east + south + nv))


def img_summary(d: Day) -> str:
    def line(codes):
        op = [c for c in codes if c not in d.closed]
        s = _sum(d.sale.get(c) for c in op)
        live = sum(1 for c in op if (d.sale.get(c) or 0) > 0)
        return s, live, len(op)

    def tr(label, codes, cls=""):
        s, live, act = line(codes)
        return (f"<tr class='{cls}'><td>{esc(label)}</td><td class=r>{inr(s)}</td><td class=r>{live} / {act}</td>"
                f"<td class=r>{inr(s / act) if act else '—'}</td></tr>")
    L = layout(d)
    sil = [c for _, g in L.siliguri for c, _ in g]
    out = [c for _, g in L.outstation for c, _ in g]
    south = [c for c, _ in L.south]
    nv = non_vfl(d)
    # ★ fixed widths, so the zone table and the VFL table line up column for column
    head = ("<colgroup><col style='width:46%'><col style='width:20%'><col style='width:16%'><col style='width:18%'></colgroup>"
            "<tr><th>Block</th><th class=r>Sale</th><th class=r>Live / active</th><th class=r>Avg / store</th></tr>")
    zone = (f"<table>{head}<tr class=band><td colspan=4>ZONE SUMMARY</td></tr>"
            + tr("SILIGURI", sil) + tr("OUTSTATION", out) + tr("EAST ZONE TOTAL", sil + out, "sub")
            + ((tr("SOUTH · VFL", south) + tr("SOUTH · NON VFL", nv) + tr("SOUTH ZONE TOTAL", south + nv, "sub"))
               if nv else tr("SOUTH ZONE", south))
            + tr("GRAND TOTAL", sil + out + south + nv, "tot") + "</table>")
    fmts = [(f"{r} · {f}", [c for c, _, _ in L.vfl[(r, f)]]) for r in ("EAST", "SOUTH") for f in ("MANYAVAR & MOHEY", "MANYAVAR")]
    vfl_all = [c for _, cs in fmts for c in cs]
    vfl = (f"<table style='margin-top:30px'>{head}<tr class=band><td colspan=4>VFL STORES · FORMAT WISE</td></tr>"
           + "".join(tr(l, cs) for l, cs in fmts) + tr("VFL TOTAL", vfl_all, "grand") + "</table>")
    g, live, act = line(sil + out + south + nv)
    v, _, _ = line(vfl_all)
    tiles = [("Grand total", inr(g)), ("Live stores", f"{live} / {act}"), ("Avg / store", inr(g / act) if act else "—"),
             ("VFL total", inr(v))]
    return page("All store total", "Overall Summary — Block Wise", d, tiles, zone + vfl,
                "Live = sold something today · Active = open in storemaster · Avg / store = sale ÷ active · "
                "Siliguri mall brands counted as counters" + _missing_note(d, sil + out + south + nv))


IMAGES = [  # (file stem, the words in the WhatsApp message, builder) — HIS ORDER
    ("1-siliguri", "Siliguri — mall & on road", img_siliguri),
    ("2-outstation", "Outstation — city wise", img_outstation),
    ("3-east-vfl", "East VFL — rank wise", lambda d: img_vfl_region(d, "EAST")),
    ("4-east-south-vfl", "East + South VFL — rank wise", img_vfl_both),
    ("5-store-wise", "Store wise — city & location", img_storewise),
    ("6-south-vfl", "South VFL — rank wise", lambda d: img_vfl_region(d, "SOUTH")),
    ("7-summary", "Overall summary — block wise", img_summary),
]


# ── HTML → PNG ─────────────────────────────────────────────────────────────────────────────────────────────────
def _chrome() -> str:
    for c in (os.environ.get("CHROME", ""), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              shutil.which("google-chrome") or "", shutil.which("google-chrome-stable") or "",
              shutil.which("chromium") or "", shutil.which("chromium-browser") or ""):
        if c and Path(c).exists():
            return c
    raise SystemExit("no Chrome found to draw the images (set CHROME)")


# ★ 17 Dec 2026 — CRISP ON THE PHONE (Manav: "the quality of this is sub par … the clarity should be perfect").
# WhatsApp shrinks a picture until its long side is 1,600 px: the store-wise card was drawn 2160 × 6768 and arrived at
# 510 × 1600 (a quarter), every other card lost 36–62 %. So each picture is now drawn at WhatsApp's own size — 1080 px
# wide at 1:1, never taller than MAX_H — and a longer table goes out in numbered parts, cut only between city blocks,
# its heading row repeated. Nothing is shrunk on the way, so what we draw is what arrives.
MAX_H = 1600          # WhatsApp keeps up to 1,600 px on the long side
WIDTH = 1080          # px that arrive on the phone
CSS_W = 1080          # laid out as designed, drawn 1:1 (a narrower layout ×1.32 made 27 pictures out of 7 — too many)


def _shoot(html_text: str):
    """Chrome draws the page at 1:1, 1080 wide; the empty stone below the card is trimmed off. -> PIL image."""
    from PIL import Image
    with tempfile.TemporaryDirectory() as tmp:
        src, shot = Path(tmp) / "p.html", Path(tmp) / "p.png"
        src.write_text(html_text, encoding="utf-8")
        # ★ its own profile folder: on the Space HOME (/app) is not writable by the app's user, and Chrome
        # silently draws nothing without somewhere to keep a profile
        subprocess.run([_chrome(), "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
                        f"--user-data-dir={tmp}/profile", "--disable-dev-shm-usage",
                        f"--force-device-scale-factor={WIDTH / CSS_W:.4f}", f"--window-size={CSS_W},8000", "--virtual-time-budget=8000",
                        f"--screenshot={shot}", src.as_uri()], check=True, capture_output=True, timeout=120)
        im = Image.open(shot).convert("RGB")
        bg = im.getpixel((5, im.height - 5))
        px = im.load()
        bottom = im.height - 1
        while bottom > 0 and all(px[x, bottom] == bg for x in range(0, im.width, 7)):
            bottom -= 1
        return im.crop((0, 0, im.width, min(im.height, bottom + 36)))


def render(html_text: str, out: Path) -> Path:
    im = _shoot(html_text)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, optimize=True)
    return out


_TR = re.compile(r"<tr\b.*?</tr>", re.S)


def _cuttable(row: str) -> bool:
    """A part may START at this row: a band, or a row that names its city — never mid-city, never on a total (a city's
    total stays on the same picture as its stores)."""
    if re.search(r"class=['\"]?[^>]*\b(sub|tot|grand)\b", row[:80]):
        return False
    if re.search(r"class=['\"]?[^>]*\bband\b", row[:80]):
        return True
    m = re.match(r"<tr[^>]*>\s*<td>(.*?)</td>", row, re.S)
    return bool(m and re.sub(r"<[^>]+>", "", m.group(1)).strip())


def _part(html_text: str, table: str, rows: list[str], head: str, k: int, n: int | None, first: bool, last: bool) -> str:
    body = re.sub(r"<tr\b.*?</tr>", "", table, flags=re.S)
    new = body.replace("</table>", head + "".join(rows) + "</table>", 1) if head else body.replace("</table>", "".join(rows) + "</table>", 1)
    h = html_text.replace(table, new, 1)
    if not first:
        h = re.sub(r"<div class=tiles>.*?</div><div class=body>", "<div class=body>", h, count=1, flags=re.S)
    if not last:
        h = re.sub(r"<div class=n>.*?</div>", "<div class=n>continued on the next picture</div>", h, count=1, flags=re.S)
    if n:                                       # "PART 1 OF 3" rides in the small line above the title, never wraps it
        h = re.sub(r"(<div class=kick>)(.*?)(</div>)", lambda m: f"{m.group(1)}{m.group(2)} · part {k} of {n}" + m.group(3),
                   h, count=1, flags=re.S)
    return h


def paginate(html_text: str) -> list[str]:
    """One page if it fits MAX_H, else parts of the longest table, each cut at a city/band row and fitting MAX_H."""
    if _shoot(html_text).height <= MAX_H:
        return [html_text]
    tables = re.findall(r"<table\b.*?</table>", html_text, re.S)
    table = max(tables, key=lambda t: len(_TR.findall(t)))
    rows = _TR.findall(table)
    head = rows[0] if "<th" in rows[0] else ""
    rows = rows[1:] if head else rows
    band = lambda r: bool(re.search(r"class=['\"]?[^>]*\bband\b", r[:80]))
    # never leave a heading (band) as the last line of a part: cut BEFORE a run of headings, not inside it
    cuts = [i for i, r in enumerate(rows) if i and _cuttable(r) and not band(rows[i - 1])]
    parts, start = [], 0
    while start < len(rows):
        ends = [c for c in cuts if c > start] + [len(rows)]
        best = None
        lo, hi = 0, len(ends) - 1                      # the longest run of whole blocks that still fits
        while lo <= hi:
            mid = (lo + hi) // 2
            h = _part(html_text, table, rows[start:ends[mid]], head, 9, 9, not parts, ends[mid] == len(rows))  # "(9/9)": measure with the part label
            if _shoot(h).height <= MAX_H:
                best, lo = ends[mid], mid + 1
            else:
                hi = mid - 1
        if best is None:                               # one block alone is too tall: take it anyway, never lose rows
            best = ends[0]
        parts.append((start, best))
        start = best
    n = len(parts)
    return [_part(html_text, table, rows[a:b], head, k, n, k == 1, k == n) for k, (a, b) in enumerate(parts, 1)]


def build(d: Day, folder: Path) -> list[tuple[str, str, Path]]:
    """Each picture once; a long one as parts "5-store-wise.1", ".2" … with "(1/3)" in its words."""
    out = []
    for stem, words, fn in IMAGES:
        pages = paginate(fn(d))
        if len(pages) == 1:
            out.append((stem, words, render(pages[0], folder / f"{stem}.png")))
        else:
            for k, h in enumerate(pages, 1):
                out.append((f"{stem}.{k}", f"{words} ({k}/{len(pages)})", render(h, folder / f"{stem}.{k}.png")))
    return out


def zip_bytes(files) -> bytes:
    """The seven PNGs in one zip, named as they arrive on WhatsApp ("AFT 1 · Siliguri — mall & on road · 26-10-2026.png")."""
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, png in files:
            z.writestr(name, png)
    return buf.getvalue()


def shown_name(n: int, words: str, day: dt.date) -> str:
    return f"AFT {n} · {words} · {day:%d-%m-%Y}.png"


def sample() -> Day:
    """25 Oct 2026, from his own images — for looking at the design, never for sending."""
    s = {56: 10046, 45: 6297, 37: 3299, 23: 2739, 81: 1199, 42: 12697, 83: 7333, 95: 0, 98: 3598,
         18: 0, 22: 4598, 47: 1699, 25: 0, 6: 0, 9: 3399, 88: 0, 58: 192747, 35: 0, 10005: 67934, 10: 79000,
         41: 73721, 40: 44413, 61: 4698, 68: 8195, 96: 5596, 90: 5798, 101: 31143, 64: 2999, 69: 0, 89: 8722,
         93: 36496, 54: 0, 62: 57032, 82: 2698, 104: 5297, 74: 0, 91: 9022, 92: 12197, 97: 16297, 105: 6497,
         106: 45366, 107: 458815, 112: 238977, 111: 106079, 110: 86309, 108: 56162, 114: 37111, 109: 25897,
         113: 13120}
    t = {58: 500000, 106: 200000, 101: 600000, 97: 200000, 92: 150000, 91: 250000, 105: 200000, 10005: 150000,
         56: 200000, 89: 200000, 90: 400000, 61: 200000, 107: 2800000, 112: 1200000, 111: 400000, 110: 500000,
         108: 500000, 114: 200000, 109: 300000, 113: 200000}
    master = {}
    for _, g in SILIGURI:
        for c, n in g:
            master[c] = {"CITY": "SILIGURI", "LOCATION": {**{x: "CITY CENTRE" for x in (56, 45, 37, 23, 81, 42, 83, 95, 98)},
                                                          **{x: "COSMOS MALL" for x in (18, 22, 47, 25, 6, 9, 88)},
                                                          35: "HILL CART ROAD", 10: "VEGA CIRCLE MALL"}.get(c, ""),
                         "STORE NAME": n}
    for city, g in OUTSTATION:
        for c, n in g:
            master[c] = {"CITY": city, "LOCATION": city, "STORE NAME": n.split(" ")[0] if n.startswith("CP") else n}
    for c, n in SOUTH:
        master[c] = {"CITY": "BENGALURU", "LOCATION": n, "STORE NAME": "MANYAVAR & MOHEY" if c in (107, 108, 110, 111, 112) else "MANYAVAR"}
    master[115] = {"CITY": "BENGALURU", "LOCATION": "AECS", "STORE NAME": "INDIAN GARAGE", "PRINCIPAL": "SLPL"}   # opened 16 Dec; not in his 25 Oct images
    s.setdefault(115, 0)
    return Day(dt.date(2026, 10, 25), "15:30", {k: float(v) for k, v in s.items()},
               {k: float(v) for k, v in t.items()}, master, set())


if __name__ == "__main__":
    for _, _, p in build(sample(), OUT / "sample"):
        print(p)
