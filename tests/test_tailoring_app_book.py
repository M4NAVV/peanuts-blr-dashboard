"""T109: a store's typed Excel and its counter app's book are ONE book. Made-up bills only."""
import datetime as dt

import openpyxl
import pandas as pd
import pytest

import tailoring as T
import tailoring_ledger as L

HDR = ["Date", "Month", "Bill No", "Billed Amount", "Due Amount", "Due Paid", "Total", "Cash", "Card/Upi"]
APP = ["Date", "Bill No", "Kind", "Billed Amount", "Due Amount", "Due Paid", "Total", "Cash", "Card/Upi"]


def old(day, no, billed, due=0, paid=0, month=12):
    t = billed - due + paid
    return [dt.datetime(2026, month, day), month, no, billed, due, paid, t, t, 0]


def app(day, no, billed, due=0, paid=0, kind="new bill"):
    t = billed - due + paid
    return [dt.datetime(2026, 12, day), f"PRJN/26-27/{no}", kind, billed, due, paid, t, 0, t]


def save(path, header, rows, title):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title
    ws.append(header)
    for r in rows:
        ws.append(r)
    wb.save(path)


def load(tmp_path, monkeypatch, files):
    """files: [(name, header, rows)] all in store 112's folder."""
    key = tmp_path / "key.json"
    key.write_text("{}")
    cache = tmp_path / "c"
    cache.mkdir()
    src = []
    for i, (name, header, rows) in enumerate(files):
        fid = f"file{i:04d}"
        save(cache / f"112_alter_{fid}.xlsx", header, rows, "Collections" if header is APP else "PRJN")
        src.append({"region": "South", "store_code": 112, "pr": "PRJN", "folder": "112_PRJN_Jayanagar_Blr",
                    "name": name, "id": fid, "kind": "alter", "modified": "x"})
    monkeypatch.setattr(T, "creds_path", lambda: str(key))
    monkeypatch.setattr(T, "drive", lambda k: None)
    monkeypatch.setattr(T, "current_modified", lambda svc, s: "x")
    monkeypatch.setattr(T, "fetch", lambda svc, fid, dest, modified="": dest)
    f, notes, _fo, _s = T.load(cache_dir=str(cache), reg=(src, [], []))
    return f, notes, src


OLD = ("ALTER_PRJN JN.xlsx", HDR, [old(5, 50, 2000, month=7), old(20, 55, 4000), old(21, 56, 2000, due=1500)])
BOOK = "PRJN Alterations 26-27.xlsx"


def test_the_year_before_the_switch_is_kept(tmp_path, monkeypatch):
    f, notes, _ = load(tmp_path, monkeypatch, [OLD, (BOOK, APP, [app(28, 57, 2500, due=1500), app(29, 58, 4500)])])
    assert f["total"].sum() == 2000 + 4000 + 500 + 1000 + 4500
    assert len(f) == 5 and any("books combined by bill number" in n for n in notes)


def test_a_bill_in_both_books_counts_once(tmp_path, monkeypatch):
    """The first week runs both side by side."""
    o = (OLD[0], HDR, OLD[2] + [old(28, 57, 2500, due=1500), old(29, 58, 4500)])
    f, notes, _ = load(tmp_path, monkeypatch, [o, (BOOK, APP, [app(28, 57, 2500, due=1500), app(29, 58, 4500)])])
    assert f["total"].sum() == 12000 and len(f) == 5


def test_an_older_bills_balance_typed_after_the_switch_is_kept(tmp_path, monkeypatch):
    o = (OLD[0], HDR, OLD[2] + [old(30, 56, 0, paid=1500)])
    f, _n, _ = load(tmp_path, monkeypatch, [o, (BOOK, APP, [app(28, 57, 2500)])])
    assert f["total"].sum() == 6500 + 1500 + 2500


def test_a_store_that_goes_back_to_excel_keeps_both(tmp_path, monkeypatch):
    """The undo: the counter is switched off and the store types again. No bill from either book is lost."""
    o = (OLD[0], HDR, OLD[2] + [old(30, 59, 900)])
    f, _n, _ = load(tmp_path, monkeypatch, [o, (BOOK, APP, [app(28, 57, 2500), app(29, 58, 4500)])])
    assert f["total"].sum() == 6500 + 2500 + 4500 + 900


def test_numbers_restart_in_april_and_last_years_bill_1_stays(tmp_path, monkeypatch):
    o = (OLD[0], HDR, [old(5, 1, 700, month=7)] + OLD[2])
    y2 = [[dt.datetime(2027, 4, 2), "PRJN/27-28/1", "new bill", 3000, 0, 0, 3000, 3000, 0]]
    f, _n, _ = load(tmp_path, monkeypatch, [o, ("PRJN Alterations 27-28.xlsx", APP, y2)])
    assert f["total"].sum() == 700 + 6500 + 3000


def test_a_balance_or_refund_row_is_money_not_another_bill(tmp_path, monkeypatch):
    rows = [app(28, 57, 2500, due=1500), app(29, 57, 0, paid=1500, kind="balance"), app(29, 57, 0, paid=-500, kind="refund")]
    f, _n, src = load(tmp_path, monkeypatch, [OLD, (BOOK, APP, rows)])
    w = L.window(f, pd.Timestamp(2026, 12, 1), pd.Timestamp(2026, 12, 31))
    assert w["bills"] == 3 and w["total"] == 4500 + 1000 + 1500 - 500
    assert len(L.books(src, f)) == 1
    assert int(T.freshness(f, "2026-12-31")["rows"].iloc[0]) == 4      # 3 typed + 1 app bill
    assert not any("repeated" in p for p in T.check(f))
    import pivotx as PX
    assert int(PX._aggregate(PX._tl_prepare(f), [], "tailoring", {"jobs", "total"})["jobs"].iloc[0]) == 4


def test_the_next_years_app_book_adds_to_this_years(tmp_path, monkeypatch):
    y2 = [[dt.datetime(2027, 4, 2), "PRJN/27-28/1", "new bill", 3000, 0, 0, 3000, 3000, 0]]
    f, _n, _ = load(tmp_path, monkeypatch, [OLD, (BOOK, APP, [app(28, 57, 2500)]), ("PRJN Alterations 27-28.xlsx", APP, y2)])
    assert f["total"].sum() == 6500 + 2500 + 3000


def test_an_empty_app_book_changes_nothing(tmp_path, monkeypatch):
    f, notes, _ = load(tmp_path, monkeypatch, [OLD, (BOOK, APP, [])])
    assert f["total"].sum() == 6500


def test_a_store_with_only_the_app(tmp_path, monkeypatch):
    f, _n, _ = load(tmp_path, monkeypatch, [(BOOK, APP, [app(28, 1, 2500)])])
    assert f["total"].sum() == 2500 and f["is_bill"].all()


@pytest.mark.parametrize("name,yes", [(BOOK, True), ("PRGK Alterations 26-27.xlsx", True), ("ALTER_PRJN JN.xlsx", False),
                                      ("Alter_PRMD.xlsx", False), ("2 PRMG Alter & Tailoring -2026.xlsx", False),
                                      ("PARKING-PRGK.xlsx", False), ("Copy of PRGK Alterations 26-27.xlsx", False)])
def test_only_the_apps_own_file_name_is_the_apps_book(name, yes):
    assert T.is_app_book(name) is yes


@pytest.mark.parametrize("no,day,key", [("PRJN/26-27/0057", None, "26-27/57"), ("57", "2026-12-28", "26-27/57"),
                                        ("57.0", "2027-03-31", "26-27/57"), ("1", "2027-04-01", "27-28/1"),
                                        ("None", "2026-12-28", ""), ("", None, "")])
def test_bill_key(no, day, key):
    assert T.bill_key(no, pd.Timestamp(day) if day else None) == key
