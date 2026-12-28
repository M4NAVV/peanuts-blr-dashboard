"""26 Dec 2026 (T131): the weekly page of two short order lists."""
import pytest
from PIL import Image, ImageDraw

import order_picks_page as P
import snapshots_a4 as A4


def _best(i, **k):
    return {"design": f"D{i}", "name": f"D{i} Black", "type": "Kurta Set", "sizes": ["10 NO.", "8 NO.", "9 NO."], "qty": 3,
            "vfl_sent": None, "why": "4 of our South stores sold 11 in 28 days. You have none.", **k}


def _again(i, **k):
    return {"design": f"D{i}", "name": f"D{i} Red", "type": "Jacket", "size": "XL", "bar": "8905955535022", "qty": 4,
            "last_sold_on": "2026-12-23", "vfl_sent": "2026-12-21", "why": "Sold 4 here in 30 days. None left.", **k}


def _rec(best, again):
    return {"day": "2026-12-25", "as_of": "2026-12-25", "next_refresh": "2026-12-28", "window_text": "w", "orderable_note": "o",
            "stores": {"112": {"store": "Jayanagar", "as_of": "2026-12-25", "best": best, "reorder": again}}}


def test_five_of_each_at_most_on_one_a4():
    a = P.pages(_rec([_best(i) for i in range(9)], [_again(i) for i in range(9)]), 112)
    b = P.pages(_rec([_best(i) for i in range(5)], [_again(i) for i in range(5)]), 112)
    assert len(a) == 1 and a[0].size == (A4.PAGE_W, A4.PAGE_H) and a[0].tobytes() == b[0].tobytes()


def test_the_longest_lines_still_fit():
    long = dict(name="IWDSET0899V-LONG Light Mid Green-Dark Turquoise Blue", why="Sold 14 here in 30 days, in 12 different weeks. " * 3)
    assert P.pages(_rec([_best(i, **long) for i in range(5)], [_again(i, **long) for i in range(5)]), 112)


@pytest.mark.parametrize("best, again", [([], []), (None, None), ([_best(1)], []), ([], [_again(1, size=None, bar=None, vfl_sent=None)])])
def test_an_empty_list_says_nothing_this_week(monkeypatch, best, again):
    said, real = [], A4._text_block
    monkeypatch.setattr(A4, "_text_block", lambda w, runs, gap=10: said.extend(r[0] for r in runs) or real(w, runs, gap))
    assert P.pages(_rec(best, again), 112)
    assert said.count("Nothing this week.") == (not best) + (not again)


def test_a_size_is_never_split_and_a_store_not_in_the_file_has_no_page():
    d, f = ImageDraw.Draw(Image.new("RGB", (8, 8))), A4._ft(P.PX)[0]
    cell = P._rows([_best(1, bars={"10 NO.": "8905955535022", "8 NO.": "8905955535023"})], True)[0]["size"]
    assert [t for t, _ in cell] == ["10\u00a0NO. · 8905955535022", "8\u00a0NO. · 8905955535023", "9\u00a0NO."]
    assert all(len(P._wrap(d, t, f, 520 - 2 * P.PAD)) == 1 for t, _ in cell)          # each size and its barcode on one line
    assert P._rows([_best(1, sizes=[], bar="8905100326642")], True)[0]["size"] == [("One piece", True), ("8905100326642", False)]
    assert P.pages(_rec([], []), 107) == []


def test_one_size_and_its_barcode_stay_on_one_line():
    d, f = ImageDraw.Draw(Image.new("RGB", (8, 8))), A4._ft(P.PX)[0]
    width = dict((k, w) for k, _, w, _ in P.BEST)["size"] - 2 * P.PAD
    for t, _ in P._rows([_best(1, sizes=["ONE SIZE", "XXXL"], bars={"ONE SIZE": "8905100698466", "XXXL": "8903035117755"})], True)[0]["size"]:
        assert len(P._wrap(d, t, f, width)) == 1


def test_pack_pages_monday_only_from_4_jan(monkeypatch):
    import order_picks_page as O
    monkeypatch.delenv("ORDER_PICKS_FORCE", raising=False)
    monkeypatch.delenv("STOCK_MONDAY", raising=False)
    calls = []
    monkeypatch.setattr(O, "pages", lambda rec, code: calls.append(code) or ["page"])
    rec = {"as_of": "2027-01-03", "stores": {"112": {}}}
    assert O.pack_pages(rec, 112, "2027-01-02") == []                 # Saturday close -> Sunday pack: no page
    assert O.pack_pages({"as_of": "2026-12-27"}, 112, "2026-12-27") == []   # Mon 28 Dec: before the first pack
    assert O.pack_pages(rec, 112, "2027-01-03") == ["page"]          # Mon 4 Jan
    with pytest.raises(RuntimeError):
        O.pack_pages({"as_of": "2026-12-27"}, 112, "2027-01-03")      # last week's file: named, not drawn
    with pytest.raises(RuntimeError):
        O.pack_pages(RuntimeError("no file"), 112, "2027-01-03")
    monkeypatch.setenv("ORDER_PICKS_FORCE", "1")
    assert O.pack_pages({"as_of": "2026-12-27"}, 112, "2026-12-27") == ["page"]


def test_two_facts_and_monday_mark():
    # ★ 28 Dec 2026 (Chief): weeks wording as two facts; rows on the Monday order carry a mark, no "order once" line
    import order_picks_page as o
    assert o._two_facts("Sold 4 here in 30 days, in 7 different weeks of the last 13. None left.") == \
        "Sold 4 in the last 30 days. Sold in 7 of the last 13 weeks. None left."
    assert o._two_facts("4 of our South stores sold 12 in 28 days.") == "4 of our South stores sold 12 in 28 days."
    t = dict(design="X1", qty=2, why="Sold 4 here in 30 days, in 7 different weeks of the last 13. None left.")
    assert o._rows([t], best=False)[0]["why"][0][0].startswith("Sold 4 in the last 30 days.")


def test_row_says_why_fewer_pieces():
    # ★ 28 Dec 2026 (Chief): qty < sold -> a grey reason in fixed words; no parts in the file -> nothing
    import order_picks_page as o
    assert o._why_fewer(dict(sold_recent=7, qty=2, base=4, cap=4, coming=2, coming_from="Commercial Street")) == \
        "Capped at 4, 2 coming from Commercial Street"
    assert o._why_fewer(dict(sold_recent=2, qty=1, base=1, sold2_rule=True)) == "Sold 2 orders 1"
    assert o._why_fewer(dict(sold_recent=4, qty=3)) == ""
    assert o._why_fewer(dict(sold_recent=3, qty=3, base=3)) == ""


def test_assorted_colour_never_prints_asterisks():
    import order_picks_page as o
    r = o._rows([dict(design="ASCE100", name="ASCE100 ***** (assorted)", colour="*****", qty=4, why="x")], best=False)[0]
    assert r["piece"][0] == ("ASCE100", True) and ("Assorted colours", False) in r["piece"]
    assert not any("*" in t for t, _ in r["piece"])
