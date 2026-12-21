"""Stores · rollout view (Manav 21 Dec 2026): plain rows from rollout_<day>.json; no customer data; a bad file says why."""
import re

import rollout_view as RV

REC = {"as_of": "2026-12-21T09:13:00+05:30", "stores": [
    {"store": 107, "name": "Grand Kamraj Road", "region": "South",
     "agent": {"version": "0.6.14", "channel": "pilot", "pc_last_seen": "2026-12-21 10:02", "health": "ok"},
     "alterations": {"state": "Practice (TEST)", "since": "2026-12-20", "last_bill": "TEST-PRGK/26-27/0001",
                     "refund_series": "credit notes on", "print_setting": "per PC"},
     "orders": {"state": "On", "open": 71, "last_read": "2026-12-20"}, "data": {"last_day": "2026-12-20", "state": "provisional",
                                                                         "vfl_tab_day": "2026-12-20"},
     "cameras": "none", "pending": "Manav's go-live word + the last paper bill no."},
    {"store": 92, "name": "Malda", "region": "East & NE", "agent": {"version": "0.5.8", "channel": "stable",
     "pc_last_seen": "2026-12-20 21:57", "health": "error", "health_reason": "no close file"},
     "alterations": {"state": "Off"}, "orders": {"state": "Off"}, "data": {"last_day": "2026-12-20", "state": "Rs 0 day"}}]}


def test_rows_and_counts():
    df, n, asof = RV.table(REC)
    assert list(df.columns[:8]) == RV.COLS and len(df) == 2
    g = df[df["Store"] == "107 Grand Kamraj Road"].iloc[0]
    assert g["Store PC"] == "0.6.14 · pilot · seen 21 Dec 10:02"
    assert g["Alterations counter"].startswith("Practice (TEST) since 20 Dec · last bill TEST-PRGK/26-27/0001")
    assert g["Customer orders"] == "On · 71 open · read 20 Dec"
    assert g["Daily data"] == "20 Dec provisional · vfl tab 20 Dec"
    m = df[df["Store"] == "92 Malda"].iloc[0]
    assert m["Health"] == "error: no close file" and m["Waiting for"] == "—"
    assert n == {"stores": 2, "pilot": 1, "alt_practice": 1, "alt_live": 0, "orders_on": 1, "cameras": 0, "needs": 1}
    assert asof == "as of 21 Dec 09:13"


def test_no_customer_data_and_bad_file():
    df, _, _ = RV.table(REC)
    assert not re.search(r"\d{10}", df.to_string())
    df, n, why = RV.table(RuntimeError("no rollout file yet"))
    assert df.empty and "no rollout file yet" in why


def test_cameras_dict():
    assert RV._cam({"recording": "none", "counting": "none"}) == "none"
    assert RV._cam({"recording": "door recording", "counting": "unknown"}) == "door recording · counting unknown"
    assert RV._cam("none") == "none" and RV._cam(None) == "none"


def test_names_vfl_tab_and_notes():
    """Chief 21 Dec: report names, repeats get the city; non-VFL says 'not in vfl tab'; notes capped, no phone digits."""
    rec = {"as_of": "2026-12-21T09:00", "stores": [
        {"store": 6, "name": "Cosmos Mall", "city": "SILIGURI", "region": "East & NE", "vfl": False,
         "data": {"last_day": "2026-12-20", "state": "final", "vfl_tab_day": ""}, "pending": "call 9876543210 " + "x" * 300},
        {"store": 25, "name": "Cosmos Mall", "city": "ROURKELA", "region": "East & NE", "vfl": False, "data": {}},
        {"store": 56, "name": "City Centre", "region": "East & NE", "vfl": True, "data": {"last_day": "2026-12-20", "state": "final"}}]}
    df, n, _ = RV.table(rec, {56: "City Centre SIL"})
    st = list(df["Store"])
    assert st == ["6 Cosmos Mall, Siliguri", "25 Cosmos Mall, Rourkela", "56 City Centre SIL"]
    assert df.iloc[0]["Daily data"] == "20 Dec final · not in vfl tab"
    assert df.iloc[2]["Daily data"] == "20 Dec final · vfl tab: not yet"
    w = df.iloc[0]["Waiting for"]
    assert len(w) <= RV.NOTE_MAX and not re.search(r"\d{10}", w)


def test_pending_from_ops_file_shows_who_and_when_and_stays_safe():
    import rollout_view as RV
    got = RV._note({"note": "Manav to give the last paper bill 9876543210", "by": "Manav", "at": "2026-12-21 09:18"})
    assert "Manav" in got and "21 Dec 09:18" in got and "9876543210" not in got and len(got) <= RV.NOTE_MAX
    assert RV._note(None) == "—" and RV._note({"note": "", "by": "Ops"}) == "—"


def test_morning_report_names_split_the_repeats():
    import json, os, rollout_view as RV
    p = os.path.expanduser("~/peanuts-team/agents/ops/rollout_2026-12-21_sample.json")
    if not os.path.exists(p):
        import pytest; pytest.skip("Ops' sample not on this machine")
    df, n, _ = RV.table(json.load(open(p)), {"56": "City Centre SIL", "58": "Siliguri", "89": "City Centre GHY",
                                             "10005": "Siliguri 2"})
    names = [s.split(" ", 1)[1] for s in df["Store"]]
    vfl = [s for s in df["Store"] if s.split(" ")[0] in ("56", "58", "89", "10005")]
    assert len(set(vfl)) == 4 and "Siliguri 2" in " ".join(vfl)


def test_no_days_loaded_says_so():
    import rollout_view as RV
    assert RV._data({"last_day": ""}, False) == "no days loaded yet · not in vfl tab"


def test_wizapp_store_says_files_arrive_not_loaded():
    import rollout_view as RV
    assert RV._data({"last_day": ""}, False, "wizapp") == "WizApp POS · files arriving, not loaded yet"
    df, _, _ = RV.table({"as_of": "2026-12-21T09:40", "stores": [{"store": 9, "name": "Cobb Cosmos Mall", "vfl": False,
                         "agent": {"pos": "wizapp"}, "data": {"last_day": ""}}]})
    assert df["Daily data"].iloc[0].startswith("WizApp POS")


def test_missing_file_says_rollout_not_stock(monkeypatch):
    import rollout_view as RV, stock_actions_pages as SAP
    monkeypatch.setattr(SAP, "load", lambda prefix="": RuntimeError("no stock actions file yet"))
    assert str(RV.load()) == "no rollout file yet"
