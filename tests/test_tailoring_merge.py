"""T109 (24 Dec 2026): an Excel book and the counter's app book are combined by bill number."""
import tempfile

import pandas as pd
import pytest
import tailoring as T


def fr(rows, src):
    return pd.DataFrame([{"store_code": 107, "kind": "alteration", "date": pd.Timestamp(d), "bill_no": b, "billed": a,
                          "due": 0.0, "due_paid": 0.0, "total": a, "cash": a, "card_upi": 0.0, "done_by": "",
                          "source_id": src} for d, b, a in rows])


def run(books):
    srcs = [{"store_code": 107, "kind": "alteration", "id": f"{i:08d}", "name": n} for i, (n, _) in enumerate(books)]
    by = {f"{i:08d}": f for i, (_, f) in enumerate(books)}
    with pytest.MonkeyPatch.context() as m, tempfile.TemporaryDirectory() as tmp:        # real readers come back after
        m.setattr(T, "creds_path", lambda: "/etc/hosts")
        m.setattr(T, "drive", lambda k: None)
        m.setattr(T, "fetch", lambda *a, **k: None)
        m.setattr(T, "current_modified", lambda *a: "")
        m.setattr(T, "read_workbook", lambda local, c, k, sid: (by[sid], []))
        d, notes, _, _ = T.load(tmp, reg=(srcs, [], []))
    return d, notes


APP = "PRGK Alterations 26-27.xlsx"


def test_switch_day_keeps_the_mornings_excel_bills():
    excel = fr([("2026-12-25", "1004", 100), ("2026-12-28", "1005", 200)], "x")          # morning, Excel
    app = fr([("2026-12-28", "PRGK/26-27/1006", 300)], "a")                              # afternoon, app
    d, _ = run([("Grand book.xlsx", excel), (APP, app)])
    assert sorted(d["bill_no"]) == ["1004", "1005", "PRGK/26-27/1006"] and d["billed"].sum() == 600


def test_two_old_copies_never_count_twice():
    old = fr([("2026-12-01", "900", 100), ("2026-12-10", "901", 50)], "x")
    copy = fr([("2026-12-01", "900", 100)], "y")
    app = fr([("2026-12-28", "PRGK/26-27/1006", 300)], "a")
    d, _ = run([("book.xlsx", old), ("book (1).xlsx", copy), (APP, app)])
    assert d["billed"].sum() == 450 and len(d) == 3


def test_going_back_to_excel_keeps_the_app_bills():
    app = fr([("2026-12-28", "PRGK/26-27/1006", 300)], "a")
    excel = fr([("2026-12-01", "900", 100), ("2026-12-30", "1007", 70)], "x")             # Excel newest again
    d, _ = run([(APP, app), ("book.xlsx", excel)])
    assert d["billed"].sum() == 470


def test_same_bill_in_both_books_counts_once_the_apps_version():
    excel = fr([("2026-12-28", "1006", 299)], "x")                                         # the week kept alongside
    app = fr([("2026-12-28", "PRGK/26-27/1006", 300)], "a")
    d, _ = run([("book.xlsx", excel), (APP, app)])
    assert len(d) == 1 and d["billed"].sum() == 300


def test_a_bill_with_no_number_is_kept_and_named():
    excel = fr([("2026-12-20", "", 40), ("2026-12-21", "950", 60)], "x")
    app = fr([("2026-12-28", "PRGK/26-27/1006", 300)], "a")
    d, notes = run([("book.xlsx", excel), (APP, app)])
    assert d["billed"].sum() == 400 and any("no bill number" in n for n in notes)


def test_without_an_app_book_nothing_changes():
    a = fr([("2026-12-01", "900", 100)], "x")
    b = fr([("2026-12-01", "900", 100), ("2026-12-02", "901", 20)], "y")
    d, _ = run([("book.xlsx", a), ("book (1).xlsx", b)])
    assert d["billed"].sum() == 120                                                        # latest data wins, as before


def test_mg_road_reaching_101_keeps_the_old_bills_101_to_149():
    old = fr([("2026-08-%02d" % (i % 28 + 1), str(100 + i), 5000) for i in range(1, 50)], "x")   # 49 old bills 101-149
    app = fr([("2027-01-%02d" % (i % 28 + 1), f"PRMG/26-27/{100 + i}", 300) for i in range(1, 10)], "a")
    d, _ = run([("MG book.xlsx", old), ("PRMG Alterations 26-27.xlsx", app)])
    assert d["billed"].sum() == 49 * 5000 + 9 * 300


def test_t1_is_not_bill_1():
    excel = fr([("2026-12-29", "T1", 700)], "x")
    app = fr([("2026-12-28", "PRJN/26-27/1", 300)], "a")
    d, _ = run([("book.xlsx", excel), ("PRJN Alterations 26-27.xlsx", app)])
    assert d["billed"].sum() == 1000


def test_1_april_restart_never_removes_last_years_bills():
    excel = fr([("2026-05-02", "1", 111), ("2027-03-30", "1006", 222)], "x")
    app26 = fr([("2026-12-28", "PRGK/26-27/1006", 300)], "a")      # Excel 1006 is 30 Mar 27, after the app's first: same FY -> app's
    app27 = fr([("2027-04-01", "PRGK/27-28/1", 400), ("2027-04-02", "PRGK/27-28/1006", 50)], "b")
    d, _ = run([("book.xlsx", excel), ("PRGK Alterations 26-27.xlsx", app26), ("PRGK Alterations 27-28.xlsx", app27)])
    assert d["billed"].sum() == 111 + 300 + 400 + 50


def test_late_balance_on_an_old_excel_bill_is_kept():
    excel = fr([("2026-12-20", "56", 8000), ("2026-12-30", "56", 2500)], "x")   # balance typed in Excel after the switch
    app = fr([("2026-12-28", "PRGK/26-27/57", 500)], "a")
    d, _ = run([("book.xlsx", excel), (APP, app)])
    assert d["billed"].sum() == 11000


@pytest.mark.parametrize("typed", ["PRGK/26-27/1006", "26-27/1006", "PRGK / 26-27 / 1006"])
def test_a_number_copied_off_the_app_receipt_counts_once(typed):
    excel = fr([("2026-12-28", typed, 300)], "x")
    app = fr([("2026-12-28", "PRGK/26-27/1006", 300)], "a")
    d, _ = run([("book.xlsx", excel), (APP, app)])
    assert d["billed"].sum() == 300


def test_a_copied_number_of_another_year_is_not_the_apps_bill():
    excel = fr([("2026-12-28", "25-26/1006", 300)], "x")
    app = fr([("2026-12-28", "PRGK/26-27/1006", 300)], "a")
    d, _ = run([("book.xlsx", excel), (APP, app)])
    assert d["billed"].sum() == 600
