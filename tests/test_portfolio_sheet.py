"""portfolio_sheet (8 Dec 2026): the swaps that feed a whole region to the store-sheet generator are ALWAYS undone —
the morning sender builds twenty other reports in the same process after it. No feed needed."""
import types

import pandas as pd
import pytest

import portfolio_sheet as PS


def _mods():
    master = pd.DataFrame({"tableau_name": ["A", "B"], "code": [1, 2], "region": ["South", "South"]})
    L = types.SimpleNamespace(load_store_master=lambda: master.copy())
    SL = types.SimpleNamespace(for_store=lambda code, a: {"B": 10.0, "A": 11.0}, SLABS=["SUPER A", "A", "B", "C"])

    class Sheet:
        def _new(self):
            return "orig new"

        def put(self, img, gap=26):
            return "orig put"

    A4 = types.SimpleNamespace(reviews_inputs=lambda Lm, d: None, _reading=lambda s, a: (4.5, 100), _Sheet=Sheet,
                               PAGE_W=10, MARGIN=1, CONTENT_W=8, _heading=lambda *a: None)
    SP = types.SimpleNamespace(_fit_table=lambda *a, **k: "orig fit")
    return L, SL, A4, SP


def test_every_swap_is_undone_even_when_the_build_fails():
    L, SL, A4, SP = _mods()
    orig = (L.load_store_master, SL.for_store, A4.reviews_inputs, A4._reading, SP._fit_table, A4._Sheet._new,
            A4._Sheet.put)
    row = pd.Series({"tableau_name": "South", "code": PS.CODE, "region": "South"})
    targets = {1: {"mtd": 5.0}, 2: {"mtd": 7.0}, PS.CODE: {"mtd": 12.0}}
    with pytest.raises(RuntimeError):
        with PS._patched(L, None, SL, A4, SP, row, [1, 2], {1: "A", 2: "B"}, "South", targets):
            assert PS.CODE in set(L.load_store_master()["code"])          # the combined store is visible inside
            assert SL.for_store(PS.CODE, None) == {"A": 22.0, "B": 20.0}  # slabs summed over the stores
            assert SL.for_store(1, None) == {"B": 10.0, "A": 11.0}        # a real store is untouched
            raise RuntimeError("a page failed")
    assert (L.load_store_master, SL.for_store, A4.reviews_inputs, A4._reading, SP._fit_table, A4._Sheet._new,
            A4._Sheet.put) == orig
    assert PS.CODE not in set(L.load_store_master()["code"])


def test_a_slab_missing_at_one_store_is_left_out_of_the_sum():
    L, SL, A4, SP = _mods()
    per = {1: {"A": 1.0, "B": 2.0}, 2: {"B": 3.0}}
    SL.for_store = lambda code, a: per.get(code, {})
    row = pd.Series({"tableau_name": "South", "code": PS.CODE, "region": "South"})
    with PS._patched(L, None, SL, A4, SP, row, [1, 2], {1: "A", 2: "B"}, "South", {1: {"mtd": 1}, 2: {"mtd": 1}}):
        assert SL.for_store(PS.CODE, None) == {"B": 5.0}                 # A only at one store: absent, not partial


def test_the_change_in_brackets_is_on_the_sm_sheets_only_and_undone_after():
    """9 Dec 2026 (Manav): "if ABS degrows from 2.2 to 2, then it shows that and a small percentage of degrowth"."""
    L, SL, A4, SP = _mods()
    SN = types.SimpleNamespace(_fmt_kpi=lambda w, t, l: ("2.00", "was 2.20"))
    orig = SN._fmt_kpi
    row = pd.Series({"tableau_name": "South", "code": PS.CODE, "region": "South"})
    t, l = {"abs": 2.0}, {"abs": 2.2}
    with PS._patched(L, SN, SL, A4, SP, row, [1], {1: "A"}, "South", {}):
        assert SN._fmt_kpi("abs", t, l) == ("2.00", "was 2.20 (-9.1%)")
    assert SN._fmt_kpi is orig and SN._fmt_kpi("abs", t, l)[1] == "was 2.20"   # the managers' sheets: untouched


def test_a_share_moves_in_points_and_bills_carry_both_changes():
    t = {"bills": 157, "units": 297, "single": 88}
    l = {"bills": 128, "units": 333, "single": 50}
    assert PS.with_change("single", t, l, "was 39%") == "was 39% (+17 pts)"
    assert PS.with_change("bills", t, l, "was 128 bills\n297 pieces, was 333") == \
        "was 128 bills (+22.7%)\n297 pieces, was 333 (-10.8%)"
    assert PS.with_change("abs", {"abs": 2.0}, {"abs": 0}, "was 0.00") == "was 0.00"        # no last year: no bracket
