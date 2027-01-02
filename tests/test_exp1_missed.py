"""★ 2 Jan 2027 (Merch): order lines missed on 1 Jan get their own heading; a page without them is unchanged."""
import numpy as np
import pytest

pytest.importorskip("PIL")
import exp1_pages as X
import stock_actions_pages as SA

LINE = {"design": "SHOS355", "colour": "Ivory", "size": "40", "qty": 2, "sold_90d": 3}


def _pages(monkeypatch, lines):
    seen, real = [], SA.band
    monkeypatch.setattr(SA, "band", lambda w, c, t, *a, **k: (seen.append(t), real(w, c, t, *a, **k))[1])
    monkeypatch.setattr(X, "order_rows", lambda ls: (seen.append(len(ls)), _ROWS(ls))[1])
    rec = {"as_of": "2027-01-02", "stores": {"107": {"store": "Grand", "order": {"raise_on": "2027-01-03", "day_n": 3, "days": 15, "lines": lines}}}}
    return X.pages(rec, "107"), seen


_ROWS = X.order_rows


def test_own_heading_and_right_pieces(monkeypatch):
    pages, seen = _pages(monkeypatch, [LINE, dict(LINE, missed=True), dict(LINE, missed=True)])
    assert pages and seen[0] == "Raise these POS orders today (URGENT) — 2 pcs · day 3 of 15"
    assert "Also raise today: missed from the 1 Jan list — 4 pcs" in seen and [x for x in seen if isinstance(x, int)] == [1, 2]


def test_no_missed_lines_no_heading(monkeypatch):
    _p, seen = _pages(monkeypatch, [LINE])
    assert not any("missed" in str(x) for x in seen)


def test_only_missed_lines_no_empty_list(monkeypatch):
    pages, seen = _pages(monkeypatch, [dict(LINE, missed=True)])
    assert pages and seen[0].startswith("Also raise today") and not any("0 pcs" in str(x) for x in seen)
