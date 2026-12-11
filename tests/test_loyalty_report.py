"""loyalty_report (11 Dec 2026): redemptions against sales and the four checks — made-up rows, no Drive, no staff file."""
import datetime as dt

import pandas as pd

import loader as L
import loyalty_report as LR

D = dt.date(2026, 11, 20)


def _feed():
    rows = [  # store, bill, salesperson, division, section, amount
        ("Jayanagar", "B1", "ASHA", "KURTA SET", "KURTA SET-14", 3000), ("Jayanagar", "B1", "ASHA", "FOOTWEAR", "MOJARI", 1000),
        ("Jayanagar", "B2", "ASHA", "KURTA SET", "KURTA SET-14", 0),          # paid entirely with points
        ("Jayanagar", "B3", "RAVI", "KURTA SET", "KURTA SET-14", 2000), ("Jayanagar", "B3", "RAVI", "FOOTWEAR", "MOJARI", -500),
    ]
    df = pd.DataFrame(rows, columns=[L.COL_STORE_LABEL, L.COL_BILL, L.COL_SALESPERSON, L.COL_DIVISION, L.COL_SECTION, L.COL_AMOUNT])
    df["date"] = pd.Timestamp(D)
    df[L.COL_REGION] = "South"
    df[L.COL_BILL_UID] = df[L.COL_BILL]
    return df


def _cust():
    return pd.DataFrame([
        {"code": 112, "date": D, "bill": "B1", "cust": "9876543210", "red": "9876543210", "cname": "A", "net": 4000, "lp": 400},
        {"code": 112, "date": D, "bill": "B2", "cust": "9876543211", "red": "9876543299", "cname": "", "net": 0, "lp": 399},
        {"code": 112, "date": D, "bill": "B3", "cust": "9876543212", "red": "", "cname": "C", "net": 1500, "lp": -100},
    ])


class _M:
    @staticmethod
    def load_store_master():
        return pd.DataFrame({"tableau_name": ["Jayanagar"], "code": [112]})


def _frames():
    class LL:                    # the real loader's column names, our store master
        def __getattr__(self, k):
            return getattr(L, k)
    ll = LL()
    ll.load_store_master = _M.load_store_master
    return ll, *LR.frames(ll, _feed(), _cust(), D)


def test_category_total_equals_points_used_and_reversals_are_left_out():
    ll, d, c = _frames()
    g = LR.category_rows(ll, d, c)
    assert round(g["rv"].sum(), 6) == 799                       # 400 + 399; the −100 reversal is not a redemption
    by = dict(zip(g["_cat"], g["rv"]))
    assert by["Kurta set"] == 300 + 399 and by["Other"] == 100   # B1 3000:1000 → 300 / 100; B2 (₹0, all points) whole
    assert all(v >= 0 for v in g["rv"])


def test_points_from_another_number_is_flagged():
    ll, d, c = _frames()
    ch = LR.checks(c, {}, "South")
    assert [o["bill"] for o in ch["odd"]] == ["B2"] and ch["odd"][0]["from"] == "••••3299"


def test_staff_list_says_where_it_came_from(tmp_path, monkeypatch):
    """11 Dec 2026: the list lives in the staff Google Sheet; when that can't be read the card names the fallback."""
    import loyalty_report as LR
    monkeypatch.setattr(LR, "_sheet_csv", lambda: (None, "no Drive key"))
    monkeypatch.setenv("STAFF_CSV_CONTENT", "Employee-Id,First Name Last Name,Country Code,Mobile,Department\n"
                                            "7,TEST PERSON,91,9000000001,112.MOHEY MANYAVAR JAYANAGAR\n")
    got = LR.staff_list()
    assert list(got.values())[0]["store"] == 112 and "Sheet unreadable: no Drive key" in LR.STAFF_SOURCE
    monkeypatch.setattr(LR, "_sheet_csv", lambda: ("Employee-Id,First Name Last Name,Country Code,Mobile,Department\n"
                                                    "8,X Y,91,9000000002,108.MANYAVAR X\n", "the staff Sheet as edited 11 Dec 2026"))
    assert len(LR.staff_list()) == 1 and LR.STAFF_SOURCE == "the staff Sheet as edited 11 Dec 2026"
