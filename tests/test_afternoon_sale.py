"""The afternoon sale pictures (afternoon_sale.py): the arithmetic behind the seven — no network, no Chrome."""
import datetime as dt
import re

import afternoon_sale as A


def _strip(h):
    return re.sub(r"<[^>]+>", " ", h)


def test_sample_ties_to_his_25_oct_images():
    # every total on his own hand-made sheets for 25 Oct 2026
    d = A.sample()
    assert "₹3,96,585" in A.img_siliguri(d)
    assert "₹3,76,187" in A.img_outstation(d)
    east = _strip(A.img_vfl_region(d, "EAST"))
    assert "₹4,10,467" in east and "₹32,50,000" in east and "12.6%" in east
    south = _strip(A.img_vfl_region(d, "SOUTH"))
    assert "₹10,22,470" in south and "₹61,00,000" in south and "16.8%" in south
    both = _strip(A.img_vfl_both(d))
    assert "₹14,32,937" in both and "20 / 20" in both
    s = _strip(A.img_summary(d))
    assert "₹17,95,242" in s and "14 / 20" in s and "₹19,829" in s and "₹71,647" in s


def test_indian_grouping():
    assert A.inr(1795242) == "₹17,95,242"
    assert A.inr(999) == "₹999"
    assert A.inr(100000) == "₹1,00,000"
    assert A.inr(None) == "—"


def test_blank_is_not_zero():
    d = A.sample()
    d.sale[69] = None                                     # Turtle City Centre Guwahati: figure never arrived
    s = _strip(A.img_summary(d))
    assert "18 / 21" in s                                 # still active, not live, not added
    assert "Not received" in A.img_outstation(d) and "69" in _strip(A.img_outstation(d))


def test_storemaster_closure_removes_a_store_everywhere():
    d = A.sample()
    d.closed = {54}                                       # Colorplus Jamshedpur closed
    s = _strip(A.img_summary(d))
    assert "18 / 20" in s and "40 / 49" in s       # 49 = 48 + Indian Garage 115 (17 Dec)
    assert "JAMSHEDPUR" not in A.img_outstation(d)


def test_achieved_is_paired_over_stores_with_a_target():
    d = A.sample()
    d.target[58] = None                                   # Planet Mall's target not typed
    east = _strip(A.img_vfl_region(d, "EAST"))
    # 2,17,720 sold where a target exists, against 27,50,000 → 7.9 %, never 4,10,467 / 27,50,000
    assert "₹27,50,000" in east and "7.9%" in east


def test_wrong_date_refuses():
    d = A.sample()
    why = A.check(d, dt.date(2026, 10, 26))
    assert why and "not today" in why[0]
    assert A.check(d, dt.date(2026, 10, 25)) == []


def test_every_listed_store_is_on_a_layout_once():
    sil = [c for _, g in A.SILIGURI for c, _ in g]
    out = [c for _, g in A.OUTSTATION for c, _ in g]
    south = [c for c, _ in A.SOUTH]
    nv = [c for c, _ in A.NON_VFL]
    every = sil + out + south + nv
    assert len(every) == len(set(every)) == 50   # + 115 Indian Garage (17 Dec), South's NON VFL sub-section
    assert 115 not in south and 115 in nv
    vfl = [c for v in A.VFL.values() for c, _, _ in v]
    assert len(vfl) == len(set(vfl)) == 20 and set(vfl) <= set(every)


def test_zip_holds_the_seven_with_whatsapp_names():
    import io
    import zipfile
    names = [A.shown_name(n, w, dt.date(2026, 10, 26)) for n, (_, w, _) in enumerate(A.IMAGES, 1)]
    z = zipfile.ZipFile(io.BytesIO(A.zip_bytes([(n, b"png") for n in names])))
    assert z.namelist() == names and names[0] == "AFT 1 · Siliguri — mall & on road · 26-10-2026.png"


def test_south_splits_into_vfl_and_non_vfl_by_brand():
    d = A.sample()
    d.sale[115] = 59030.0
    s = _strip(A.img_summary(d))
    assert "SOUTH · VFL" in s and "SOUTH · NON VFL" in s and "SOUTH ZONE TOTAL" in s
    sw = _strip(A.img_storewise(d))
    order = [sw.index(x) for x in ("VFL TOTAL", "INDIAN GARAGE TOTAL", "NON VFL TOTAL", "SOUTH TOTAL", "GRAND TOTAL")]
    assert order == sorted(order)
    vfl = _strip(A.img_vfl_both(d)) + _strip(A.img_vfl_region(d, "SOUTH"))
    assert "INDIAN GARAGE" not in vfl and "59,030" not in vfl


def test_a_new_non_vfl_store_lands_in_the_band_from_storemaster():
    d = A.sample()
    d.master[116] = {"STORE NAME": "NEW BRAND", "PRINCIPAL": "XYZ", "FIRST BILL DATE": "20-10-2026", "CITY": "X",
                     "LOCATION": "Y", "STATE": "KARNATAKA"}
    d.master[117] = {"STORE NAME": "MANYAVAR", "PRINCIPAL": "VFL", "FIRST BILL DATE": "20-10-2026"}
    d.master[2] = {"STORE NAME": "OLD", "PRINCIPAL": "ABFRL", "FIRST BILL DATE": "01-01-2017"}
    assert A.non_vfl(d) == [115]                       # 20 Oct is before the band's 1 Dec start; VFL and old rows never
    d.master[116]["FIRST BILL DATE"] = "20-12-2026"
    d.date = A.dt.date(2026, 12, 21)
    assert A.non_vfl(d) == [115, 116]


# ★ T36 step 2 (17 Dec 2026): a store the team adds ONLY to storemaster places itself on every page.
def _with_fake_stores():
    import afternoon_sale as A
    import dataclasses, datetime
    d = dataclasses.replace(A.sample(), date=datetime.date(2026, 12, 17))   # after A.NEW_FROM
    day = d.date
    first = day.strftime("%d-%m-%Y")
    fake = {999: {"STORE CODE": "999", "STORE NAME": "MANYAVAR & MOHEY", "LOCATION": "Test Mall", "CITY": "KOLKATA",
                  "STATE": "WEST BENGAL", "PRINCIPAL": "VFL", "FIRST BILL DATE": first, "CLOSURE DATE": ""},
            998: {"STORE CODE": "998", "STORE NAME": "TEST BRAND", "LOCATION": "Test Road", "CITY": "BENGALURU",
                  "STATE": "KARNATAKA", "PRINCIPAL": "TST", "FIRST BILL DATE": first, "CLOSURE DATE": ""},
            997: {"STORE CODE": "997", "STORE NAME": "MANYAVAR", "LOCATION": "TEST ROAD", "CITY": "BENGALURU",
                  "STATE": "KARNATAKA", "PRINCIPAL": "VFL", "FIRST BILL DATE": first, "CLOSURE DATE": ""}}
    d.master.update(fake)
    d.sale.update({999: 99_999.0, 998: 9_998.0, 997: 99_700.0})
    d.target.update({999: 150_000.0, 997: 120_000.0})
    return A, d


def test_fake_storemaster_rows_place_themselves():
    A, d = _with_fake_stores()
    L = A.layout(d)
    assert (999, "MANYAVAR & MOHEY TEST MALL") in dict(L.outstation)["KOLKATA"]
    assert any(c == 999 for c, _, _ in L.vfl[("EAST", "MANYAVAR & MOHEY")])
    assert any(c == 997 for c, _, _ in L.vfl[("SOUTH", "MANYAVAR")]) and (997, "TEST ROAD") in L.south
    assert 998 in A.non_vfl(d) and all(c != 998 for c, _ in L.south)
    assert A.check(d, d.date) == []
    html = A.img_storewise(d) + A.img_summary(d) + A.img_vfl_both(d) + A.img_outstation(d)
    for v in ("99,999", "9,998", "99,700"):
        assert v in html


def test_a_code_storemaster_does_not_know_still_stops_the_send():
    A, d = _with_fake_stores()
    d.sale[996] = 1.0
    assert any("not in storemaster" in w for w in A.check(d, d.date))


def test_a_legacy_open_row_is_never_swept_up():
    A, d = _with_fake_stores()
    d.master[999]["FIRST BILL DATE"] = "01-04-2019"
    assert all(c != 999 for _, g in A.layout(d).outstation for c, _ in g)


def test_store_registry_fills_only_missing_new_open_codes():
    import pandas as pd
    import store_registry as SR
    m = pd.DataFrame([
        {"STORE CODE": "999", "STORE NAME": "MANYAVAR & MOHEY", "LOCATION": "TEST MALL", "CITY": "KOLKATA",
         "STATE": "WEST BENGAL", "PRINCIPAL": "VFL", "CARPET": "3000", "FIRST BILL DATE": "16-12-2026", "CLOSURE DATE": ""},
        {"STORE CODE": "998", "STORE NAME": "TEST BRAND", "LOCATION": "TEST ROAD", "CITY": "BENGALURU",
         "STATE": "KARNATAKA", "PRINCIPAL": "TST", "CARPET": "900", "FIRST BILL DATE": "16-12-2026", "CLOSURE DATE": ""},
        {"STORE CODE": "997", "STORE NAME": "MANYAVAR", "LOCATION": "TEST ROAD", "CITY": "BENGALURU",
         "STATE": "KARNATAKA", "PRINCIPAL": "VFL", "CARPET": "1200", "FIRST BILL DATE": "16-12-2026", "CLOSURE DATE": ""},
        {"STORE CODE": "35", "STORE NAME": "CASUALS", "LOCATION": "Hill Cart Road", "CITY": "SILIGURI",
         "STATE": "WEST BENGAL", "PRINCIPAL": "ORP", "CARPET": "150", "FIRST BILL DATE": "01-04-2008", "CLOSURE DATE": ""},
        {"STORE CODE": "996", "STORE NAME": "SHUT", "LOCATION": "X", "CITY": "KOLKATA", "STATE": "WEST BENGAL",
         "PRINCIPAL": "VFL", "CARPET": "1", "FIRST BILL DATE": "10-12-2026", "CLOSURE DATE": "15-12-2026"},
        {"STORE CODE": "1001", "STORE NAME": "HO", "LOCATION": "Sevok Road", "CITY": "SILIGURI", "STATE": "WEST BENGAL",
         "PRINCIPAL": "PRPL", "CARPET": "2600", "FIRST BILL DATE": "X", "CLOSURE DATE": ""}])
    n = SR.new_stores(m, today="2026-12-17")
    assert sorted(n["code"]) == [997, 998, 999]
    r = n.set_index("code")
    assert r.loc[999, "region"] == "East & NE" and r.loc[999, "is_vfl"]
    assert r.loc[998, "region"] == "South" and not r.loc[998, "is_vfl"]
    p = SR.portfolio_rows([999], n)
    assert sorted(p["code"]) == [997, 998]                                  # the CSV's own row wins
    g = SR.gd_rows([], n).set_index("code")
    assert g.loc[998, "location_tl"] == "Non VFL" and g.loc[997, "location_tl"] == "Bengaluru"
    assert g.loc[999, "doo"] == "2026-12-16" and g.loc[999, "ca"] == 3000.0
