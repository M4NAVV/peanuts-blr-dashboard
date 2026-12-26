"""26 Dec 2026 (T130 step 3): the Sabhyata / Binge / Success one-page stock list."""
import json

import pytest
from PIL import Image, ImageDraw

import brand_list_page as B
import snapshots_a4 as A4


def _rec(names, waiting=100.0, day="2026-12-25"):
    return {"day": day, "format": 1, "stores": {"42": {"store": "City Centre (42)", "group": "SABHYATA", "as_of": "2026-12-24",
            "waiting_pcs": waiting, "today_pcs": float(len(names)), "today": [
                {"barcode": "8909591028894", "item_name": n, "design": "D", "qty": 1.0, "rsp": 125000.0, "arrived": "2024-10-18",
                 "days": 1797} for n in names]}}}


def test_twenty_of_the_longest_names_fit_one_page():
    long = "2412NKCK2404 Synthetic(Muslin) # ZSMA-2404 MUSTRAD XL/112CM SUMMER KURTI 2412 EXTRA"
    p = B.pages(_rec([long] * 20), 42)
    assert len(p) == 1 and p[0].size == (A4.PAGE_W, A4.PAGE_H)


def test_a_name_is_never_cut_and_every_line_fits():
    d, f = ImageDraw.Draw(Image.new("RGB", (8, 8))), A4._ft(B.ROW_PX)[0]
    for name in ("251GIK24135 Synthetic(Muslin) #ZGI-24135 PINK S/97CM SUMMER KURTI 251", "X" * 90, "A"):
        ls = B._wrap(d, name, f, 500)
        assert "".join(ls).replace(" ", "") == name.replace(" ", "")
        assert all(d.textlength(x, font=f) <= 500 for x in ls)


def test_no_file_no_page_and_an_old_file_is_not_reused(monkeypatch, tmp_path):
    import stock_actions_pages as SA
    monkeypatch.delenv("BRAND_LISTS_FILE", raising=False)
    monkeypatch.setattr(SA, "load", lambda prefix: RuntimeError("no stock actions file yet"))
    assert B.load("2026-12-25") is None and B.pages(None, 42) == []
    monkeypatch.setattr(SA, "load", lambda prefix: _rec(["A"], day="2026-12-20"))
    assert B.load("2026-12-25") is None                          # the brand was switched off since
    assert B.load("2026-12-20")["stores"]
    assert B.pages(_rec(["A"]), 112) == []                       # a store with no list


def test_a_drive_that_cannot_be_read_is_said(monkeypatch):
    import stock_actions_pages as SA
    monkeypatch.delenv("BRAND_LISTS_FILE", raising=False)
    monkeypatch.setattr(SA, "load", lambda prefix: TimeoutError("x"))
    assert len(B.pages(B.load("2026-12-25"), 42)) == 1


def test_an_unknown_format_is_refused(monkeypatch, tmp_path):
    f = tmp_path / "b.json"
    f.write_text(json.dumps({**_rec(["A"]), "format": 2}))
    monkeypatch.setenv("BRAND_LISTS_FILE", str(f))
    assert isinstance(B.load("2026-12-25"), ValueError)


@pytest.mark.parametrize("v,s", [(999, "999"), (14745, "14,745"), (125000, "1,25,000")])
def test_rupees_in_indian_commas(v, s):
    assert B.inr(v) == s
