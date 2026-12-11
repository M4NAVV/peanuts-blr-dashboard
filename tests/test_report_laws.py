"""THE REPORT LAWS (../CLAUDE.md · Manav, 11 Dec 2026: "we need to set these as rules and laws, so u can abide by them in
the future too") — the ones a machine can check. A failure here means a report would break a law."""
import inspect
import pathlib
import re

import pytest

import house_card as HC

HERE = pathlib.Path(__file__).resolve().parent.parent
REPORTS = ["store_flows_report.py", "loyalty_report.py", "store_flows.py", "house_card.py"]


def test_law3_overall_never_all():
    with pytest.raises(HC.LawBroken):
        HC.grid([("Store", "l")], [{"kind": "grand", "vals": ["ALL STORES"]}])
    with pytest.raises(HC.LawBroken):
        HC.grid([("Store", "l")], [{"kind": "grand", "vals": ["TOTAL"]}])
    with pytest.raises(HC.LawBroken):
        HC.grid([("Store", "l")], [{"kind": "sub", "vals": ["SOUTH"]}])
    HC.grid([("Store", "l")], [{"kind": "sub", "vals": ["SOUTH TOTAL"]}, {"kind": "grand", "vals": ["OVERALL TOTAL"]}])


def test_law3_no_all_stores_wording_in_report_code():
    for f in REPORTS:
        text = (HERE / f).read_text()
        assert not re.search(r'["\']ALL STORES["\']', text), f"{f}: 'ALL STORES' — the house word is OVERALL"


def test_law4_red_is_ink_never_a_fill():
    css = HC.EXTRA_CSS
    for rule in re.findall(r"\.red\{([^}]*)\}", css):
        assert "background" not in rule, "law 4: red must be ink, never a fill"
    html = HC.grid([("Store", "l"), ("Late", "r")], [{"kind": "store", "vals": ["Jayanagar", "6"], "red": {1}}])
    assert "class='r red'" in html and "<td class='l'>Jayanagar</td>" in html   # only the breaching figure


def test_law6_nothing_cut_pdf_always_checks_every_card():
    # both ways out — the PDF and the dashboard's on-screen cards — go through images(), which checks every card
    assert "images(" in inspect.getsource(HC.pdf), "law 6: house_card.pdf must draw through the checked images()"
    src = inspect.getsource(HC.images)
    assert "overflow(" in src and "raise" in src, "law 6: house_card.images must refuse a card that spills past its edge"
    assert "td.r,td.c,td.nw{white-space:nowrap}" in HC.EXTRA_CSS and "td{white-space:normal}" in HC.EXTRA_CSS


def test_law11_no_private_files_in_the_repo():
    for p in HERE.rglob("*.csv"):
        if "staff" in p.name.lower():
            raise AssertionError(f"law 11: {p.name} looks like a staff list inside the public repo")
