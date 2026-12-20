"""T80 head office refunds PDF (20 Dec 2026): made-up record, no customer details."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import refunds_report as RR

REC = json.load(open(os.path.join(os.path.dirname(__file__), "refunds_sample.json")))


def test_rows_and_totals():
    rs = RR.rows(REC, {"107": "Grand"})
    assert [r["CN"] for r in rs] == ["PRGKR/26-27/0001", "PRGKR/26-27/0002", "PRGKR/26-27/0003"]   # by time
    assert sum(r["BACK"] for r in rs) == 2350 and sum(r["VALUE"] for r in rs) == 4149
    assert [r["KIND"] for r in rs] == ["Part refund", "Cancelled", "Cancelled"]
    assert rs[0]["AT"] == "18:15"                                                                   # IST
    assert set(rs[0]) == {"STORE", "CN", "INV", "KIND", "BACK", "VALUE", "WHY", "APPR", "BY", "AT"}   # no customer fields


def test_pdf_every_case():
    for rec in (REC, {"day": "2026-12-20", "stores": {}}, RuntimeError("drive")):
        name, data = RR.build_pdf(rec, {"107": "Grand"})
        assert name.endswith(".PDF") and data[:4] == b"%PDF"
