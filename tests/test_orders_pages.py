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


def test_no_mobiles_anywhere():
    import re
    txt = json.dumps([s[4] for s in OP.sections(REC["stores"]["107"], "2026-12-20")])
    assert not re.search(r"(?<!\d)(\+?\d{10,15})(?!\d)", txt) and "mobile" not in txt


def test_pages_and_failures():
    assert len(OP.pages(REC, 107, "Grand Kamraj Road")) == 1
    assert OP.pages(REC, 112, "Jayanagar") == []                              # not on the pilot: no page
    assert len(OP.pages(RuntimeError("drive"), 107, "Grand Kamraj Road")) == 1  # says it could not be read
    empty = {"day": "2026-12-20", "stores": {"107": {"orders": [], "yesterday": {}, "mtd": []}}}
    keys = [s[0] for s in OP.sections(empty["stores"]["107"], "2026-12-20")]
    assert keys == ["arrived", "yday"]                                        # call-today always shows


def test_director_lines():
    assert OP.director_lines(REC, {"107": "Grand"}) == ["Grand: 10 open (3 to call) · collected ₹52,497 · lost ₹8,999"]


def test_director_card():
    import datetime as dt
    assert OP.director_card(RuntimeError("no orders file yet"), dt.date(2026, 12, 20)) is None     # before the pilot
    assert "Could not be read" in OP.director_card(RuntimeError("drive down"), dt.date(2026, 12, 20))
    html = OP.director_card(REC, dt.date(2026, 12, 20), {"107": "Grand"})
    assert "Grand" in html and "₹52,497" in html and "OVERALL" not in html                     # one store: no total row


def test_pos_read_but_none_open_is_never_all_clear():
    """20 Dec 2026 (Grand's blank list): pos_orders > 0 with no open order says 'status being checked', never 0 open."""
    import orders_pages as OP
    rec = {"day": "2026-12-20", "stores": {"107": {"as_of": "2026-12-20", "orders": [], "pos_orders": 33, "pos_lines": 41}}}
    lines = OP.director_lines(rec, {"107": "Grand"})
    assert lines == ["Grand: POS read 33 orders — status being checked"]
    assert len(OP.pages(rec, "107", "Grand")) == 1
    assert OP._checking({"orders": [], "pos_orders": 0}) is None
    assert OP._checking({"orders": [{"state": "waiting"}], "pos_orders": 5}) is None
