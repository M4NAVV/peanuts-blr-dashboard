"""W3 (17 Dec 2026): the public app may show a customer's number as its last 4 digits only."""
import pandas as pd

import loader as L


def test_last4_shapes():
    assert L.mobile_last4("9876543210") == "••••••3210"
    assert L.mobile_last4(9876543210.0) == "••••••3210"
    assert L.mobile_last4("+91 98765-43210") == "••••••3210"
    assert L.mobile_last4("") == "••••"
    assert L.mobile_last4(None) == "••••"


def test_customer_stats_never_returns_a_full_number():
    df = pd.DataFrame({
        L.COL_MOBILE: ["9876543210", "9876543210", "9000000001"],
        L.COL_BILL_UID: ["b1", "b2", "b3"],
        L.COL_AMOUNT: [1000.0, 500.0, 200.0],
        "date": pd.to_datetime(["2026-12-01", "2026-12-05", "2026-12-02"]),
    })
    top = L.customer_stats(df)["top"]
    shown = set(top[L.COL_MOBILE])
    assert shown == {"••••••3210", "••••••0001"}
    assert not any(ch.isdigit() and len(v.strip("•")) > 4 for v in shown for ch in v)
