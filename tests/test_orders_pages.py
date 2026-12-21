"""T81 customer orders page (20 Dec 2026): made-up record, no mobiles."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import orders_pages as OP

REC = json.load(open(os.path.join(os.path.dirname(__file__), "orders_sample.json")))


def test_sections_follow_the_states():
    secs = OP.sections(REC["stores"]["107"], "2026-12-20")
    keys = [s[0] for s in secs]
    assert keys == ["arrived", "coming", "holding", "waiting", "flags", "yday", "mtd"]
    arrived = secs[0][4]
    assert [r["ORDER"] for r in arrived][0] == "PSO/001141/Dec-26"           # longest here first
    assert any("check it is theirs" in r["ITEM"] for r in arrived)
    waiting = secs[3][4]
    assert [r["ORDER"] for r in waiting] == ["PSO/001119/Dec-26"]            # past due only
    coming = secs[1][4]
    assert coming[0]["COMING"].endswith("MISSED")                            # missed date first
    mtd = secs[-1][4]
    assert mtd[-1] == {"WHO": "OVERALL", "T": 33, "C": 20, "R": "61%"}      # ratio from the totals


def test_no_mobiles_anywhere():          # the sample has no `mobile`: the manager page's MOBILE cell stays blank
    import re
    txt = json.dumps([s[4] for s in OP.sections(REC["stores"]["107"], "2026-12-20")])
    assert not re.search(r"(?<!\d)(\+?\d{10,15})(?!\d)", txt) and "mobile" not in txt


def test_pages_and_failures():
    assert len(OP.pages(REC, 107, "Grand Kamraj Road")) == 1
    assert OP.pages(REC, 110, "M.G. Road") == []                              # not on the pilot: no page
    assert OP.pages(REC, 112, "Jayanagar") == []                              # pilot store missing: a line, not a page
    assert "status being checked" in OP.note(REC, 112, "Jayanagar")
    assert OP.pages(RuntimeError("drive"), 107, "Grand Kamraj Road") == []     # v4: one line via note/stamp
    assert "status being checked" in OP.note(RuntimeError("drive"), 107, "Grand Kamraj Road")
    empty = {"day": "2026-12-20", "stores": {"107": {"orders": [], "yesterday": {}, "mtd": []}}}
    keys = [s[0] for s in OP.sections(empty["stores"]["107"], "2026-12-20")]
    assert keys == ["arrived", "yday"]                                        # call-today always shows


def test_director_lines():
    assert OP.director_lines(REC, {"107": "Grand"}) == ["Grand: 10 open (3 to call) · collected ₹52,497 · lost ₹8,999"]


def test_director_card():
    import datetime as dt
    assert OP.director_card(RuntimeError("no orders file yet"), dt.date(2026, 12, 20)) is None     # before the pilot
    assert "Status being checked" in OP.director_card(RuntimeError("drive down"), dt.date(2026, 12, 20))
    html = OP.director_card(REC, dt.date(2026, 12, 20), {"107": "Grand"})
    assert "Grand" in html and "₹52,497" in html and "OVERALL" not in html                     # one store: no total row


def test_no_open_orders_wording():
    """21 Dec 2026 (Chief, #102 folded in): POS read N, none open → 'POS read N orders, none open'; nothing read or no
    file → 'status being checked'; never a bare '0 open'."""
    import datetime as dt
    import orders_pages as OP
    rec = {"day": "2026-12-20", "stores": {"107": {"as_of": "2026-12-20", "orders": [], "pos_orders": 33, "pos_lines": 41},
                                           "112": {"as_of": "2026-12-20", "orders": [], "pos_orders": 0}}}
    assert OP.director_lines(rec, {"107": "Grand", "112": "Jayanagar"}) == [
        "Grand: POS read 33 orders, none open", "Jayanagar: status being checked"]
    assert OP.pages(rec, "107", "Grand") == [] and OP.pages(rec, "112", "Jayanagar") == []     # v4: no near-empty page
    assert OP.note(rec, "107", "Grand").startswith("Customer orders: POS read 33 orders, none open")
    assert "status being checked" in OP.note(rec, "112", "Jayanagar")
    assert OP._status({"orders": [{"state": "waiting"}], "pos_orders": 5}) is None
    html = OP.director_card(rec, dt.date(2026, 12, 20), {"107": "Grand", "112": "Jayanagar"})
    assert "status being checked" in html and "none open" not in html.split("Grand")[0]
    gone = RuntimeError("orders file not readable")
    assert OP.director_lines(gone) == ["Customer orders: status being checked."]
    assert OP.pages(gone, "107", "Grand") == [] and "status being checked" in OP.note(gone, "107", "Grand")
    assert OP.pages(gone, "110", "M.G. Road") == [] and OP.note(gone, "110", "M.G. Road") is None
    assert OP.pages(RuntimeError("no orders file yet"), "107", "Grand") == []      # before the pilot


# ★ 21 Dec 2026 (Manav #106 + Chief): the full mobile is on the MANAGER pack's orders page only. These fail if a
# mobile (any run of 10+ digits) reaches the directors' card or lines, or if the manager page drops the number.
import re as _re

_MREC = {"day": "2026-12-20", "stores": {"107": {"as_of": "2026-12-20", "pos_orders": 3, "pos_lines": 4, "yesterday": {}, "mtd": [],
         "orders": [
             {"order_no": "PSO/9/Dec-26", "customer_name": "Test One", "mobile": "9000000001", "salesperson": "A",
              "state": "arrived", "days_held": 3, "flags": [], "item": "CTSD1440V327-Teal Green  M; CTSD1440V327-Teal Green L x2",
              "lines_in": 2, "lines_open": 2},
             {"order_no": "PSO/10/Dec-26", "customer_name": "Test Two", "mobile": "919000000002", "salesperson": "B",
              "state": "waiting", "due_date": "2026-12-01", "flags": ["past_due", "part_arrived"], "item": "A1-Red M; B2-Blue L",
              "lines_in": 1, "lines_open": 2}]}}}


def test_no_mobile_on_directors_card_or_lines():
    import datetime as dt
    html = OP.director_card(_MREC, dt.date(2026, 12, 20), {"107": "Grand"})
    lines = " ".join(OP.director_lines(_MREC, {"107": "Grand"}))
    for text in (html, lines):
        assert not _re.search(r"\d{10}", _re.sub(r"\s", "", _re.sub(r"<[^>]+>", " ", text))), "a mobile reached the directors"
        assert "9000000001" not in text and "90000 00001" not in text


def test_manager_page_shows_mobile_and_part_arrived():
    secs = OP.sections(_MREC["stores"]["107"], "2026-12-20")
    call = [s for s in secs if s[0] == "arrived"][0]
    assert call[4][0]["MOBILE"] == "90000 00001"
    assert call[4][0]["ITEM"] == "CTSD1440V327 Teal Green: M, L ×2"
    part = [s for s in secs if s[0] == "part"][0]
    assert part[4][0]["IN"] == "1 of 2 in" and "MOBILE" not in part[4][0]
    assert not [s for s in secs if s[0] == "waiting"]          # a part-arrived order is not also 'waiting past due'
    assert len(OP.pages(_MREC, "107", "Grand")) == 1


def test_wrapped_cells_never_overlap():
    rows = [{"ITEM": "X" * 400, "DAYS": 3}]
    img = OP._wrap_table(rows, [("ITEM", "text", "ITEM"), ("DAYS", "int", "DAYS")], 1200, 30)
    assert img.width <= 1200 and img.height > 120                 # the long word broke into lines inside its column


def test_stamp_and_names():
    """v4 (Chief 21 Dec): the note goes under the last thing on the pack's last page; POS name padding dropped."""
    from PIL import Image
    pg = Image.new("RGB", (2480, 3508), "white")
    rec = {"day": "2026-12-20", "stores": {"107": {"as_of": "2026-12-20", "orders": [], "pos_orders": 9}}}
    out = OP.stamp([pg], rec, "107", "Grand")
    assert len(out) == 1 and out[0].getbbox() != pg.getbbox() or out[0].tobytes() != pg.tobytes()
    full = Image.new("RGB", (2480, 3508), "black")
    assert len(OP.stamp([full], rec, "107", "Grand")) == 2          # no room: a short page, never lost
    assert OP.stamp([pg], REC, "107", "Grand") == [pg]               # a real orders page: unchanged
    assert OP._nm("MADHU . .") == "MADHU" and OP._nm("Sridhar .") == "Sridhar" and OP._nm("Asif . Sharif") == "Asif . Sharif"
