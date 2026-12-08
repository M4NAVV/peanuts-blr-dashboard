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
