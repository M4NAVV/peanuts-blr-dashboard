"""4 Dec 2026: the manager pack's slab table with a slab cleared, and the gender bar when a group nets negative."""
import pandas as pd

import snapshots_a4 as A4


class _L:
    COL_AMOUNT = "Bill Amount"


def test_slab_table_prints_only_the_slabs_in_the_tab():
    img = A4.slab_strip(1600, 500_000.0, {"C": 900_000.0, "B": 1_000_000.0, "A": 1_100_000.0}, "2026-12-03")
    assert img.size[0] == 1600


def test_gender_bar_survives_a_group_that_nets_negative():
    # CMH Road, Dec 2026: ₹2,299 of kids sales, then a ₹2,624 kids return -> kids MTD = -₹325
    f = pd.DataFrame({"Men/Women/Child": ["MEN", "CHILD", "CHILD"], "Bill Amount": [116_817.0, 2_299.0, -2_624.0]})
    img = A4._contribution(_L, {"MTD": (f, f, f), "YTD": (f, f, f)}, 1600, 30)
    assert img.size[0] == 1600
