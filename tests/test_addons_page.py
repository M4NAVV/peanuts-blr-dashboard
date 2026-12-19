"""Add-on page in every manager pack (#46, 19 Dec 2026). The pairings are frozen from the study (v8 sample); these
tests pin them, keep rupees out of the public repo, and keep the page where Manav put it: after the team pages, before
reviews / orders / stock-out and the stock actions pages."""
import pandas as pd
import pytest
from PIL import Image

import addons_page as AP

# The frozen CSVs live in the PRIVATE sender repo (see addons_page.py). Point ADDONS_DIR at them to run the data tests.
needs_data = pytest.mark.skipif(not AP.available(), reason="add-on CSVs are private (ADDONS_DIR not set)")


@needs_data
def test_frozen_files_carry_no_rupees():
    P, R = AP.frozen()
    assert list(P.columns) == ['code', 'region', 'anchor', 'addon', 'bills', 'r2', 'tg2', 'stable', 'is_best', 'prio']
    assert P.code.nunique() == 20
    assert all(0 <= v <= 1 for v in R.values())


@needs_data
def test_grand_top_five_match_the_approved_v8_sample():
    lag = AP.lines(107)[0]
    assert list(zip(lag.anchor, lag.addon)) == [
        ('Jodhpuri / suit', 'Footwear'), ('Indo-western', 'Stole'), ('Sherwani', 'Inside kurta'),
        ('Kurta set', 'Stole'), ('Indo-western', 'Footwear')]
    assert [round(100 * x, 1) for x in lag.r2] == [17.3, 9.3, 29.0, 8.6, 25.5]
    assert [round(100 * x, 1) for x in lag.tg2] == [23.6, 16.0, 51.3, 12.4, 30.2]


@needs_data
def test_every_line_is_a_real_gap_and_never_the_family_kids_line():
    P, _ = AP.frozen()
    for code in P.code.unique():
        lag = AP.lines(code)[0]
        assert len(lag) <= 5
        assert ((lag.tg2 - lag.r2) >= AP.GAP_MIN - 1e-9).all()
        assert (lag.addon != 'Kids outfit (family)').all()


def test_a_store_outside_the_study_gets_no_page():
    assert AP.lines(999999) is None
    assert AP.page(None, None, "2026-12-18", "New store", 999999) == []
    assert AP.page(None, None, "2026-12-18", "New store", None) == []


@pytest.mark.parametrize("day, sunday", [("2026-12-19", "2026-12-13"), ("2026-12-20", "2026-12-20"),
                                         ("2026-12-21", "2026-12-20"), ("2026-12-14", "2026-12-13")])
def test_practise_names_hold_for_the_week(day, sunday):
    assert AP.week_end(day) == pd.Timestamp(sunday)


def test_one_add_on_is_credited_to_one_outfit_of_its_own_gender():
    rate = {('Sherwani', 'Footwear'): 0.5, ('Kurta set', 'Footwear'): 0.2}
    assert AP.credited({'Sherwani', 'Kurta set'}, 'Footwear', 'Sherwani', 1, rate)
    assert not AP.credited({'Sherwani', 'Kurta set'}, 'Footwear', 'Kurta set', 1, rate)
    assert AP.credited({'Sherwani', 'Kurta set'}, 'Footwear', 'Kurta set', 2, rate)     # two pairs: both outfits
    assert not AP.fits('Saree', 'Footwear') and AP.fits('Saree', 'Footwear (women)')
    assert AP.fits('Saree', 'Perfume') and not AP.fits('Kids outfit', 'Perfume')


def test_maps_are_the_studys():
    assert AP.anchor('SHERWANI SET', 'X') == 'Sherwani'
    assert AP.anchor('X', 'WOMENS-KURTI') == "Women's suit / gown"
    assert AP.addon('LOWERS', 'PYJAMA') == 'Bottom (dhoti/pyjama/patiala/trouser)'
    assert AP.addon('LOWERS', 'CHILD DHOTI') is None
    assert AP.short('Bottom (dhoti/pyjama/patiala/trouser)') == 'Bottom (dhoti / pyjama)'


class _L:
    @staticmethod
    def load_store_master():
        return pd.DataFrame({"tableau_name": ["Grand Kamraj Road"], "code": ["107"]})


def test_the_page_goes_after_the_team_and_before_reviews(monkeypatch):
    import snapshots_a4 as A4
    marker = Image.new("RGB", (A4.PAGE_W, A4.PAGE_H), (1, 2, 3))
    seen = {}

    def fake_page(L, df, asof, store, code):
        seen["code"] = code
        return [marker]
    monkeypatch.setattr(AP, "page", fake_page)
    monkeypatch.setattr(A4, "reviews_line", lambda *a, **k: None)
    team = Image.new("RGB", (A4.PAGE_W, A4.PAGE_H), "white")
    out = A4.with_reviews([team], _L, None, "2026-12-18", "Grand Kamraj Road")
    assert seen["code"] == 107
    assert out[0] is team and out[1].getpixel((5, 5)) == (1, 2, 3)


def test_a_broken_add_on_page_says_so_instead_of_vanishing(monkeypatch):
    import snapshots_a4 as A4

    def boom(*a, **k):
        raise ValueError("no data")
    monkeypatch.setattr(AP, "page", boom)
    pages = A4._addon_pages(_L, None, "2026-12-18", "Grand Kamraj Road")
    assert len(pages) == 1 and pages[0].size == (A4.PAGE_W, A4.PAGE_H)


def test_without_the_private_csvs_there_is_simply_no_page(monkeypatch, tmp_path):
    monkeypatch.setenv("ADDONS_DIR", str(tmp_path))
    assert not AP.available() and AP.lines(107) is None
