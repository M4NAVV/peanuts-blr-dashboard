"""footfall_cards (16 Dec 2026): the cards build from the footfall data, with house words and no spill — real numbers
are checked on the first real days; these are only shapes."""
import datetime as dt

import footfall_cards as F
import house_card as HC

D = {"store": 112, "scale": 0.9,
     "days": [{"day": dt.date(2026, 12, 15), "customers": 180, "bills": 27, "conversion": 15.0, "video_hours": 12.8, "complete": True},
              {"day": dt.date(2026, 12, 14), "customers": 240, "bills": 31, "conversion": 12.9, "video_hours": 11.2, "complete": False}],
     "hours": [{"hour": 11, "customers": 12, "bills": 1, "conversion": 8.3}, {"hour": 18, "customers": 30, "bills": 6, "conversion": 20.0}]}


def test_days_card_has_overall_total_and_the_calibration_in_the_note():
    html = F.card_days(D, "Jayanagar")
    assert "OVERALL TOTAL" in html and "× 0.9" in html and "part day" in html
    assert "13.8%" in html                                   # (27+31) / (180+240), never an average of the two rates


def test_hours_card_and_no_data_says_nothing():
    assert "6 pm–7 pm" in F.card_hours(D, "Jayanagar")
    assert F.card_days({"days": [], "hours": [], "scale": 1}, "x") is None


def test_kammy_days_are_labelled_camera_counts_without_a_scale():
    k = dict(D, scale=1.0, source="Kammy", days=[dict(r, video_hours=None, counter="Kammy dino · counted x · team -")
                                                  for r in D["days"]])
    html = F.card_days(k, "Jayanagar")
    assert "camera counts" in html and "Camera counts (Kammy)" in html and "×" not in html.split("Camera counts")[1][:60]
    assert "Full day" in html and "Not final yet" in html and "not yet checked against a hand count" in html
    assert "camera counts" in F.card_hours(k, "Jayanagar")


def test_pack_images_from_the_drive_file():
    import json
    rec = {"day": "2026-12-15", "stores": {"112": json.loads(json.dumps(D, default=str))}}
    imgs = F.pack_images("2026-12-15", rec)
    assert [v for _, _, v in imgs] == ["112-days", "112-hours"] and all(b[:4] == b"\x89PNG" for _, b, _ in imgs)
    from PIL import Image; import io
    assert all(Image.open(io.BytesIO(b)).width == 1080 for _, b, _ in imgs)
    assert F.pack_images("2026-12-15", RuntimeError("no stock actions file yet")) == []
    import pytest
    with pytest.raises(RuntimeError):
        F.pack_images("2026-12-27", rec)
