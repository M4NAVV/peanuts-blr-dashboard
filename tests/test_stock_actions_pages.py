"""★ 21 Dec 2026 (Merch + Comms): Monday's VFL order page is decided from the stock FILE's own day, never a store's
stock date. On 21 Dec every store's stock date was 19 Dec (Sunday closes settle later), so the order page went missing."""
import stock_actions_pages as SA


def _ref():
    return [{"design": "D1", "colour": "01-RED", "size": "40", "qty": 2, "sold30": 3, "coming": 0, "design_onhand": 1}]


def _heads(monkeypatch, rec):
    import snapshots_a4 as A4
    seen = []
    real = A4._caption
    monkeypatch.setattr(A4, "_caption", lambda W, a, *k, **kw: seen.append(a) or real(W, a, *k, **kw))
    monkeypatch.delenv("STOCK_MONDAY", raising=False)
    assert SA.pages(rec, 112, "Jayanagar", {})
    return " | ".join(seen)


def test_monday_from_the_file_day_not_the_store_date(monkeypatch):
    rec = {"day": "2026-12-20", "stores": {"112": {"as_of": "2026-12-19", "queue": [], "today_n": 0, "coming": [],
                                                    "refill": _ref()}}}
    assert "Order these from VFL this week" in _heads(monkeypatch, rec)


def test_not_monday_no_order_page(monkeypatch):
    rec = {"day": "2026-12-21", "stores": {"112": {"as_of": "2026-12-20", "queue": [], "today_n": 0, "coming": [],
                                                    "refill": _ref()}}}
    assert "Order these from VFL this week" not in _heads(monkeypatch, rec)


def test_file_flag_wins(monkeypatch):
    rec = {"day": "2026-12-21", "monday_order": True,
           "stores": {"112": {"as_of": "2026-12-20", "queue": [], "today_n": 0, "coming": [], "refill": _ref()}}}
    assert "Order these from VFL this week" in _heads(monkeypatch, rec)
