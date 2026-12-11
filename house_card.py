"""The house CARD page — the afternoon-sale picture look (green header card, headline tiles, one clean table, region bands,
logo footer), for reports that go out as PDFs. Manav, 11 Dec 2026, choosing between three drawings of the same loyalty
page: "B · WhatsApp card". Uses afternoon_sale's own CSS, inr(), logo and Chrome drawing, so every card in the business
looks the same.

    card(kicker, title, (date label, date value), tiles, table_html, note, width=1080) → html
    grid(cols, rows) → table html; rows = {"kind": band|store|sub|grand, "vals": [...], "red": {column positions}}
    pdf([html, ...]) → PDF bytes, one card per page, every page the same width

RULES (feedback: reuse the house report style, vocabulary, match structure not formatting): numbers in a table; region
band → stores → "<REGION> TOTAL" (sub) → "OVERALL TOTAL" (grand, green); red INK only on the figure that breaches;
"–" for nothing; every store shown; the explanation is the footer note, never a crowded heading.
"""
from __future__ import annotations

import html
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

import afternoon_sale as A

RED = "#b42318"
EXTRA_CSS = f"""
.page{{width:var(--w)}}
.tiles.t3{{grid-template-columns:repeat(3,1fr)}} .tiles.t5{{grid-template-columns:repeat(5,1fr)}}
td.red{{color:{RED};font-weight:800}} .tile .v.red{{color:{RED}}}
table.dense{{font-size:18px}} table.dense td{{padding:9px 10px}} table.dense th{{padding:9px 10px;font-size:12px}}
td.mute{{color:#a7aea9}}
td{{white-space:normal}} td.r,td.c,td.nw{{white-space:nowrap}} tr.sub td,tr.grand td{{white-space:nowrap}}
th{{vertical-align:bottom}}
.trows .trow{{display:grid;grid-template-columns:170px repeat(4,1fr);border-bottom:1px solid #e2e3de}}
.trow .lab{{display:flex;align-items:center;padding:16px 26px;color:#a8771c;font-weight:800;font-size:15px;letter-spacing:.16em;
  text-transform:uppercase;background:#f6f1e7;border-right:1px solid #e2e3de}}
.trow .tile{{padding:16px 26px}} .trow .tile .v{{font-size:28px}}
.trow.first .tile .v{{font-size:32px}}
"""


def esc(s) -> str:
    return html.escape(str(s))


class LawBroken(ValueError):
    """A report broke one of the REPORT LAWS (../CLAUDE.md, memory feedback_report_design_laws)."""


def check_laws(rows):
    """★ 11 Dec 2026 (Manav: "set these as rules and laws"): the checkable laws, on every table drawn — house words
    (OVERALL, never All), the grand row is the OVERALL TOTAL, a region total says TOTAL."""
    for r in rows:
        first = str(r["vals"][0]) if r.get("vals") else ""
        if r["kind"] in ("band", "sub", "grand") and (first.upper().startswith("ALL ") or first.upper() == "ALL"):
            raise LawBroken(f"law 3: '{first}' — the house word is OVERALL, never All")
        if r["kind"] == "grand" and not first.upper().startswith("OVERALL"):
            raise LawBroken(f"law 3: the grand row must be 'OVERALL TOTAL', got '{first}'")
        if r["kind"] == "sub" and "TOTAL" not in first.upper():
            raise LawBroken(f"law 3: a region total row must say '<REGION> TOTAL', got '{first}'")


def grid(cols, rows, dense=False) -> str:
    """cols: [(header, align l|r|c|L)] → <table>. Refuses rows that break the report laws."""
    check_laws(rows)
    # align "L" = left and kept on one line (short text: a store, a status) — the overflow check still guards the edge
    cols = [(h, "l nw" if a == "L" else a) for h, a in cols]
    head = "".join(f"<th class='{a}'>{esc(h)}</th>" for h, a in cols)
    body = []
    n = len(cols)
    for r in rows:
        k = r["kind"]
        if k == "band":
            body.append(f"<tr class=band><td colspan={n}>{esc(r['vals'][0])}</td></tr>")
            continue
        cls = {"sub": "sub", "grand": "grand"}.get(k, "")
        red = r.get("red") or set()
        cells = []
        for i, (v, (_, a)) in enumerate(zip(r["vals"], cols)):
            c = a.split() + (["red"] if i in red and k == "store" else []) + (["mute"] if v in ("–", "") and k == "store" else [])
            cells.append(f"<td class='{' '.join(c)}'>{esc(v)}</td>")
        body.append(f"<tr class='{cls}'>{''.join(cells)}</tr>")
    return f"<table class='{'dense' if dense else ''}'><tr>{head}</tr>{''.join(body)}</table>"


def _tile(k, v, red=False, hi=False) -> str:
    return f"<div class=tile><div class=k>{esc(k)}</div><div class='v{' hi' if hi else ''}{' red' if red else ''}'>{esc(v)}</div></div>"


def tile_rows(rows) -> str:
    """★ 11 Dec 2026 (Manav: "can we have this for Overall, South, East & NE"): the headline tiles as labelled rows —
    rows = [(label, [(name, value[, red]), …]), …]; the first row (OVERALL) set a little larger."""
    out = []
    for i, (label, tiles) in enumerate(rows):
        cells = "".join(_tile(*(t + (False,))[:3], hi=(j == 0)) for j, t in enumerate(tiles))
        out.append(f"<div class='trow{' first' if i == 0 else ''}'><div class=lab>{esc(label)}</div>{cells}</div>")
    return f"<div class=trows>{''.join(out)}</div>"


def card(kicker, title, when, tiles, table_html, note, width=1080, tile_html=None) -> str:
    """when = (small label, big value), e.g. ("17 Oct to", "10.12.2026"). tile_html (tile_rows()) replaces the one strip."""
    nt = len(tiles)
    tl = "".join(f"<div class=tile><div class=k>{esc(k)}</div><div class='v{' hi' if i == 0 else ''}"
                 f"{' red' if red else ''}'>{esc(v)}</div></div>" for i, (k, v, red) in enumerate(
                     [(t + (False,))[:3] for t in tiles]))
    return f"""<!doctype html><html><head><meta charset=utf-8><style>{A.CSS}{EXTRA_CSS}</style></head>
<body style="--w:{width}px"><div class=page><div class=card>
<div class=hd><div><div class=kick>{esc(kicker)}</div><div class=ttl>{esc(title)}</div></div>
<div class=dt><div class=l>{esc(when[0])}</div><div class=v>{esc(when[1])}</div></div></div>
{tile_html or (f"<div class='tiles t{nt}'>{tl}</div>" if tiles else "")}<div class=body>{table_html}</div>
<div class=ft><div class=n>{note}</div><img src="{A._logo()}"></div></div></div></body></html>"""


def render(html_text: str, width: int = 1080):
    """Chrome draws the card (as afternoon_sale.render, at this width, tall enough for a long list); → PIL image."""
    from PIL import Image
    with tempfile.TemporaryDirectory() as tmp:
        src, shot = Path(tmp) / "p.html", Path(tmp) / "p.png"
        src.write_text(html_text, encoding="utf-8")
        subprocess.run([A._chrome(), "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
                        f"--user-data-dir={tmp}/profile", "--disable-dev-shm-usage", "--force-device-scale-factor=2",
                        f"--window-size={width},7000", "--virtual-time-budget=8000", f"--screenshot={shot}",
                        src.as_uri()], check=True, capture_output=True, timeout=180)
        im = Image.open(shot).convert("RGB")
        bg = im.getpixel((5, im.height - 5))
        px = im.load()
        bottom = im.height - 1
        while bottom > 0 and all(px[x, bottom] == bg for x in range(0, im.width, 7)):
            bottom -= 1
        return im.crop((0, 0, im.width, min(im.height, bottom + 72)))


CHECK_JS = """<script>addEventListener('load',()=>{const c=document.querySelector('.card');let bad=[];
document.querySelectorAll('.card *').forEach(e=>{const r=e.getBoundingClientRect(),b=c.getBoundingClientRect();
if(r.width&&(r.right>b.right+1||e.scrollWidth>e.clientWidth+1&&getComputedStyle(e).overflow!=='visible'))bad.push((e.innerText||e.tagName).slice(0,40));});
document.title=bad.length?'OVERFLOW: '+bad.slice(0,3).join(' | '):'OK';});</script>"""


def overflow(html_text: str, width: int = 1080) -> str:
    """'' when everything sits inside the card, else what spills past its edge. ★ 11 Dec 2026: a nowrap rule pushed the
    long text columns off the card and the clipped page went out as a sample — Chrome's screenshot cuts silently."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "c.html"
        src.write_text(html_text.replace("</body>", CHECK_JS + "</body>"), encoding="utf-8")
        out = subprocess.run([A._chrome(), "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-data-dir={tmp}/profile",
                              f"--window-size={width},7000", "--virtual-time-budget=8000", "--dump-dom", src.as_uri()],
                             capture_output=True, text=True, timeout=180).stdout
    import re
    m = re.search(r"<title>(.*?)</title>", out, re.S)
    t = html.unescape(m.group(1)) if m else "no check result"
    return "" if t == "OK" else t


def images(pages_html, width: int = 1080):
    """Every card drawn (PIL images), after the edge check — refuses (raises) when anything on a card spills past its
    edge, so a cut page is never drawn, shown or sent."""
    for i, h in enumerate(pages_html, 1):
        bad = overflow(h, width)
        if bad:
            raise RuntimeError(f"card {i} does not fit: {bad}")
    return [render(h, width) for h in pages_html]


def pdf(pages_html, width: int = 1080) -> bytes:
    """One card per page, all drawn at the same width, each page as tall as its card (images() checks every card)."""
    return images_pdf(images(pages_html, width))


def images_pdf(ims) -> bytes:
    buf = io.BytesIO()
    # 2× pixels across a 595pt-wide page: sharp on a phone and in print
    ims[0].save(buf, "PDF", save_all=True, append_images=ims[1:], resolution=ims[0].width * 72.0 / 595.0)
    return buf.getvalue()
