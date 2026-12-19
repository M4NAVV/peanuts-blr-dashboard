"""★ 19 Dec 2026 — OVR 1 (the portfolio pack) did not go out: 21.0 MB against the WhatsApp sender's 20 MB limit.
The pack is now written lossless (Flate, PNG predictors) with a palette fallback and a hard line at 18 MB.
These tests keep it that way: a deck that the old JPEG save puts over 20 MB must come out under 18 MB, pixel-exact."""
import random
import re
import struct
import zlib
import io

import pytest
from PIL import Image, ImageDraw

import portfolio_pdf as P

W, H = 3800, 2700


def _page(seed):
    """A dense GD-sheet-like page: 90 rows x 28 numeric cells, banded rows, red growth cells, grid lines."""
    rnd = random.Random(seed)
    font = P._ft(14)[0]
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    for r in range(90):
        y = 40 + r * 29
        if r % 7 == 0:
            d.rectangle([20, y, W - 20, y + 28], fill=(220, 230, 241))
        for c in range(28):
            x = 30 + c * 134
            if rnd.random() < .15:
                d.rectangle([x, y, x + 130, y + 28], fill=(255, 199, 206))
            d.text((x + 4, y + 4), f"{rnd.randint(-99, 999999):,}", font=font, fill=(30, 30, 30))
            d.line([x, y, x, y + 28], fill=(200, 200, 200))
    return im


@pytest.fixture(scope="module")
def deck():
    return [_page(i) for i in range(14)]


def _well_formed(pdf: bytes, pages: int):
    assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
    xref = int(re.search(rb"startxref\n(\d+)\n", pdf).group(1))
    assert pdf[xref:xref + 4] == b"xref"
    assert len(re.findall(rb"/Type /Page /Parent", pdf)) == pages


def test_a_deck_the_old_save_put_over_20mb_now_fits(deck):
    old = P.save_pages(deck)
    assert len(old) / 1e6 > 20, "test deck should reproduce the 19 Dec failure under the old JPEG save"
    new = P.save_pages_lossless(deck)
    assert len(new) / 1e6 < 18, f"portfolio pack {len(new) / 1e6:.1f} MB — over the 18 MB line"
    _well_formed(new, len(deck))


def test_page_size_matches_save_pages(deck):
    """Same paper size as before: A4-landscape wide, height from the pixels."""
    new = P.save_pages_lossless(deck[:1])
    box = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", new)
    assert float(box.group(1)) == pytest.approx(P.PAGE_PT_W, abs=0.01)
    assert float(box.group(2)) == pytest.approx(H * P.PAGE_PT_W / W, abs=0.01)


def test_pages_are_pixel_exact(deck):
    """Lossless: the image stream re-wrapped as a PNG decodes to the very pixels drawn."""
    pdf = P.save_pages_lossless(deck[:1])
    m = re.search(rb"/Length (\d+) >>\nstream\n", pdf)
    data = pdf[m.end():m.end() + int(m.group(1))]

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", data) + chunk(b"IEND", b""))
    back = Image.open(io.BytesIO(png)).convert("RGB")
    assert back.tobytes() == deck[0].tobytes()


def test_palette_fallback_then_hard_stop(deck, monkeypatch):
    monkeypatch.setattr(P, "SIZE_SOFT_MB", 0.5)          # force the palette route
    small = P.save_pages_lossless(deck[:2])
    assert b"/Indexed /DeviceRGB" in small
    _well_formed(small, 2)
    monkeypatch.setattr(P, "SIZE_HARD_MB", 0.01)
    with pytest.raises(RuntimeError, match="18|MB"):
        P.save_pages_lossless(deck[:2])


def test_build_uses_the_lossless_save():
    import inspect
    src = inspect.getsource(P.build)
    assert "save_pages_lossless(pages)" in src
