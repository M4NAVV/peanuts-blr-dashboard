"""store_flows_report (11 Dec 2026): the back-office pages add up — made-up files, no Drive."""
import datetime as dt
import pandas as pd

import store_flows_report as SFR
import test_store_flows as T


def test_figures_and_late_value_count_only_unpacked_items():
    f = SFR.order_figs(T.inp(), 112, T.ASOF, "stf")
    assert (f["M"]["n"], f["M"]["pk"], f["M"]["op"], f["M"]["late"]) == (2, 0, 1, 1)
    assert f["M"]["lv"] == 100                      # STFGR/0001: one item at MRP 100, not packed
    b = SFR.order_figs(T.inp(), 112, T.ASOF, "bt")
    assert b["M"]["late"] == 1 and b["M"]["lv"] == 100   # BT2: only its unpacked item counts, not the packed one
    assert SFR.order_figs(T.inp(), 58, T.ASOF, "bt") is None


def test_cards_build_with_region_totals(monkeypatch):
    import grt as GRT
    monkeypatch.setattr(GRT, "stores", lambda: {112: ("Jayanagar, Bengaluru", "South"), 58: ("Siliguri", "East & NE")})
    cards = SFR.build_cards(T.inp(), T.ASOF)            # html only — drawing needs Chrome, the content does not
    assert len(cards) == 10                             # ★ 14 Dec: + "Past due — is the stock still here?", "Returns to VFL"
    # ★ 23 Dec: + Transfer check 7 days, 30 days, last 7 days pendency
    for title in ("Transfer check — last 7 days", "Transfer check — last 30 days", "Last 7 days pendency"):
        assert any(title in c for c in cards), title
    for title in ("Follow-up — what is open", "Past due — is the stock still here?", "Returns to VFL — what is open",
                  "Online orders — overall", "Store transfers — overall", "Where the stock went",
                  "To chase — South"):
        assert any(title in c for c in cards), title
    assert all("OVERALL TOTAL" in c for c in cards[:6]) and "SOUTH TOTAL" in cards[0]      # house words
    assert "class='r red'" in cards[0]                  # a late figure in red ink


def test_follow_up_bands_and_chase_count():
    f = SFR.follow_figs(T.inp(), 112, T.ASOF)
    # BT2 (8 days, not packed) = 8–30 band, BT3 (today) = 0–2; STF1 2 days late, STF2 due in 2 days
    assert (f["bt0"], f["bt30"], f["st7"], f["st2"]) == (1, 1, 1, 1)
    assert f["n"] == 3 and f["oldest"] == dt.date(2026, 12, 1)        # BT3 (open 0–2 days) is not chased yet


def test_chase_list_is_one_line_per_batch():
    import grt as GRT
    lines = SFR.chase_lines(T.inp(), T.ASOF, [(112, "Jayanagar", "South")], "South")
    whats = [r["vals"][1] for r in lines]
    assert whats.count("Online order") == 1 and whats.count("Transfer") == 2
    assert lines[0]["vals"][0] == "Jayanagar" and all(r["vals"][0] == "" for r in lines[1:])
    assert any(r["red"] for r in lines)                     # a late line has its status in red ink


def _over(lines, stock=None):
    import pandas as pd
    cols = ["kind", "code", "order", "date", "due", "why", "barcode", "item", "pcs", "rsp"]
    return {"orders": T.inp()["orders"], "grt": T.inp()["grt"], "lines": pd.DataFrame(lines, columns=cols),
            "stock": stock or {}}


def test_past_due_split_shares_stock_oldest_first():
    """★ 14 Dec 2026: a past-due piece counts as 'still in store — send now' only while the store's stock list holds it,
    shared out oldest due date first — two requests for the same barcode with one piece in stock = 1 send + 1 close."""
    d = dt.date
    inp = _over([("stf", 112, "STFGR/1", d(2026, 11, 1), d(2026, 11, 8), "", "B1", "x", 1, 1000),
                 ("ret", 112, "NONGR/1", d(2026, 10, 1), d(2026, 10, 31), "Non-moving", "B1", "x", 1, 1000),
                 ("ret", 112, "DEFGR/1", d(2026, 12, 1), d(2026, 12, 31), "Defective", "B2", "y", 2, 500)],
                {112: {"B1": 1}})
    f = SFR.due_figs(inp, 112, T.ASOF)
    assert (f["tp"], f["rp"], f["v"]) == (1, 1, 2000)            # DEFGR/1 is not due yet, so not past due
    assert (f["ip"], f["iv"], f["op"], f["ov"]) == (1, 1000, 1, 1000)
    ln = SFR.past_due(inp, 112, T.ASOF)
    assert ln.loc[ln["order"] == "NONGR/1", "in_pcs"].item() == 1  # the older due date gets the one piece
    r = SFR.ret_figs(inp, 112, T.ASOF)
    assert (r["req"], r["pcs"], r["lv"]) == (2, 3, 1000)


def test_no_stock_list_means_dash_not_a_guess():
    d = dt.date
    inp = _over([("stf", 58, "STFGR/9", d(2026, 11, 1), d(2026, 11, 8), "", "B9", "z", 3, 100)])
    f = SFR.due_figs(inp, 58, T.ASOF)
    assert f["has"] == 0 and "ip" not in f and f["tp"] == 3


def test_transfer_check_pct_from_summed_pieces_and_none_raised():
    import datetime as dt
    a = pd.DataFrame([
        {"kind": "bt", "code": 1, "order": "B1", "date": dt.date(2026, 12, 20), "due": dt.date(2027, 1, 19), "asked": 1, "done": 1, "left": 0, "ref": "IN-1", "item": "x"},
        {"kind": "bt", "code": 2, "order": "B2", "date": dt.date(2026, 12, 21), "due": dt.date(2027, 1, 20), "asked": 9, "done": 0, "left": 9, "ref": "IN-2", "item": "y"},
        {"kind": "stf", "code": 2, "order": "S1", "date": dt.date(2026, 12, 18), "due": dt.date(2026, 12, 21), "asked": 2, "done": 0, "left": 2, "ref": "STFGR/EXPIRED-ONE", "item": "z"},
        {"kind": "stf", "code": 2, "order": "S0", "date": dt.date(2026, 11, 1), "due": dt.date(2026, 11, 8), "asked": 5, "done": 5, "left": 0, "ref": "S0", "item": "z"}])
    inp = {"asked": a}
    asof = dt.date(2026, 12, 22)
    f1, f2 = SFR.tc_figs(inp, 1, asof, 7), SFR.tc_figs(inp, 2, asof, 7)
    tot = {k: f1[k] + f2[k] for k in f1}
    assert SFR._tc_pct(tot, "bt", True) == "10.0%"            # 1 of 10 pieces, not the mean of 100% and 0%
    assert SFR._tc_pct(tot, "ret", True) == "none raised"     # nothing raised: words, never 0%
    assert SFR._tc_pct(f1, "ret") == SFR.D
    stores = [(1, "One", "South"), (2, "Two", "South")]
    html = "".join(SFR.cards_pendency(inp, asof, stores, 7))
    assert "IN-2" in html and "STFGR/EXPIRED-ONE" not in html                # S1 is past its due date: expired, not listed
