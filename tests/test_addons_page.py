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


# ---------------------------------------------------------------------------------------------------------------- #
# The tracker (#49, 19 Dec 2026): LAST 4 WEEKS · WHEN WE STARTED · TARGET, the store line, 13-week hold, snapshots
# ---------------------------------------------------------------------------------------------------------------- #
class FL:
    COL_STORE_LABEL, COL_DIVISION, COL_SECTION = "store", "div", "sec"
    COL_QTY, COL_AMOUNT, COL_BILL_UID = "qty", "amt", "bill"


def _feed(rows):
    return pd.DataFrame(rows, columns=["store", "date", "bill", "div", "sec", "qty", "amt"]).assign(
        date=lambda d: pd.to_datetime(d.date))


def test_pair_counts_use_the_studys_rule(monkeypatch):
    monkeypatch.setattr(AP, "frozen", lambda: (None, {('Sherwani', 'Footwear'): .5, ('Kurta set', 'Footwear'): .2}))
    d = _feed([
        ("S", "2026-12-10", "b1", "SHERWANI SET", "X", 1, 100), ("S", "2026-12-10", "b1", "X", "JOOTI", 1, 10),
        ("S", "2026-12-10", "b2", "SHERWANI SET", "X", 1, 100),                                   # no add-on
        ("S", "2026-12-10", "b3", "SHERWANI SET", "X", 1, 100), ("S", "2026-12-10", "b3", "KURTA SET", "X", 1, 50),
        ("S", "2026-12-10", "b3", "X", "JOOTI", 1, 10),                       # one jooti, two outfits -> sherwani's
        ("S", "2026-12-10", "b4", "SHERWANI SET", "X", 1, 100), ("S", "2026-12-10", "b4", "SHERWANI SET", "X", -1, -100),
        ("S", "2026-12-10", "b4", "X", "JOOTI", 1, 10),                       # exchange: the sherwani is swapped out
    ])
    c = AP.pair_counts(FL, d, [('Sherwani', 'Footwear'), ('Kurta set', 'Footwear')])
    assert c[('Sherwani', 'Footwear')] == (3, 2)
    assert c[('Kurta set', 'Footwear')] == (1, 0)


def test_the_store_line_waits_eight_weeks(monkeypatch):
    monkeypatch.setattr(AP, "launch", lambda: pd.Timestamp("2026-12-21"))
    assert AP.store_line(None, None, "2027-02-14", "S", 107) == "Too early to tell — first read on 15 Feb 2027"


def test_a_line_held_at_target_for_13_weeks_leaves(monkeypatch):
    wk = pd.date_range("2027-01-03", periods=13, freq="W-SUN")
    snaps = pd.DataFrame({"week_end": wk, "code": 107, "anchor": "Sherwani", "addon": "Inside kurta",
                          "rate4": .52, "bills4": 40, "start_rate": .29, "target": .513})
    assert AP.held_at_target(107, snaps) == {("Sherwani", "Inside kurta")}
    assert AP.held_at_target(107, snaps.iloc[1:]) == set()                       # 12 weeks: not yet
    dip = snaps.copy(); dip.loc[5, "rate4"] = .40
    assert AP.held_at_target(107, dip) == set()                                  # one week under: stays


@needs_data
def test_a_held_line_is_replaced_by_the_next_gap():
    before = AP.lines(107)[0]
    after = AP.lines(107, {(before.anchor.iloc[0], before.addon.iloc[0])})[0]
    assert len(after) == len(before) == 5
    assert (before.anchor.iloc[0], before.addon.iloc[0]) not in set(zip(after.anchor, after.addon))
    assert list(zip(after.anchor, after.addon))[:4] == list(zip(before.anchor, before.addon))[1:]


def test_the_weekly_snapshot_is_kept_once(monkeypatch, tmp_path):
    f = tmp_path / "addons_weekly.csv"
    monkeypatch.setenv("ADDONS_SNAPSHOTS", str(f))
    rows = pd.DataFrame([dict(week_end="2026-12-20", code=107, anchor="Sherwani", addon="Safa", rate4=.2, bills4=30,
                              start_rate=.18, target=.29)])
    monkeypatch.setattr(AP, "snapshot_rows", lambda L, df, asof: rows)
    assert AP.write_snapshot(None, None, "2026-12-20").startswith("kept week to 20 Dec")
    assert AP.write_snapshot(None, None, "2026-12-22").startswith("week to 20 Dec already kept")
    t = AP.snapshots()
    assert len(t) == 1 and list(t.columns) == ["week_end", "code", "anchor", "addon", "rate4", "bills4", "start_rate",
                                               "target"]


def test_at_start_is_the_same_28_days_before_launch(monkeypatch):
    monkeypatch.setattr(AP, "launch", lambda: pd.Timestamp("2026-12-21"))
    assert AP.start_window("2026-12-18") == (pd.Timestamp("2026-11-21"), pd.Timestamp("2026-12-18"))   # sample
    assert AP.start_window("2027-01-30") == (pd.Timestamp("2026-11-23"), pd.Timestamp("2026-12-20"))   # after launch


@needs_data
def test_at_start_is_frozen_once_and_then_read(monkeypatch, tmp_path):
    f = tmp_path / "addons_start.csv"
    monkeypatch.setenv("ADDONS_START", str(f))
    monkeypatch.setattr(AP, "launch", lambda: pd.Timestamp("2026-12-21"))
    rows = pd.DataFrame([dict(code=107, anchor="Sherwani", addon="Safa", start_rate=.25, start_bills=40,
                              window_from="2026-11-23", window_to="2026-12-20")])
    monkeypatch.setattr(AP, "start_rows", lambda L, df, asof: rows)
    assert AP.freeze_start(None, None, "2026-12-18").startswith("before launch")
    assert AP.freeze_start(None, None, "2026-12-20").startswith("AT START frozen on 2026-11-23")
    assert AP.freeze_start(None, None, "2026-12-27") == "AT START already frozen"
    got = AP.at_start(None, None, "2027-01-30", "Grand Kamraj Road", 107, [("Sherwani", "Safa")])
    assert got[("Sherwani", "Safa")] == (40, 10)


@needs_data
def test_a_line_already_at_target_at_start_is_swapped(monkeypatch):
    """#50: at launch a line already at/above target on the AT START window leaves; the next gap takes its place."""
    lag = AP.lines(112)[0]
    a, x, tg = lag.anchor.iloc[3], lag.addon.iloc[3], lag.tg2.iloc[3]
    monkeypatch.setattr(AP, "held_at_target", lambda code, snaps=None: set())
    monkeypatch.setattr(AP, "at_start", lambda L, df, asof, store, code, pairs:
                        {p: ((40, round(40 * tg) + 1) if p == (a, x) else (40, 0)) for p in pairs})
    gone = AP.skip(None, None, "2026-12-18", "Jayanagar", 112)
    assert gone == {(a, x)}
    after = AP.lines(112, gone)[0]
    assert (a, x) not in set(zip(after.anchor, after.addon)) and len(after) == 5
    monkeypatch.setattr(AP, "at_start", lambda L, df, asof, store, code, pairs: {p: (5, 5) for p in pairs})
    assert AP.skip(None, None, "2026-12-18", "Jayanagar", 112) == set()     # under 10 bills: no judgement


@needs_data
def test_the_launch_lines_stay_put_until_one_is_held_13_weeks():
    """After launch the page keeps the 5 lines frozen on 21 Dec, in that order; only the 13-week rule changes them."""
    base = list(zip(*[AP.lines(107)[0][c] for c in ("anchor", "addon")]))
    fixed = [base[2], base[0], base[4], base[1], base[3]]
    assert list(zip(*[AP.lines(107, set(), fixed)[0][c] for c in ("anchor", "addon")])) == fixed
    held = {fixed[0]}
    after = list(zip(*[AP.lines(107, held, fixed)[0][c] for c in ("anchor", "addon")]))
    assert after[:4] == fixed[1:] and after[4] not in fixed and len(after) == 5
