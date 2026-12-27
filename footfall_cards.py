"""The directors' footfall cards (T14, 16 Dec 2026) — Store Vision door counts with the till's bills, house look.

Input: peanuts-data footfall_report.data(c, store) — customers (door entries, staff left out, × the store's
calibration), bills, conversion = bills ÷ customers; by day, and by hour for the newest day. Directors only.
  card_days   one row per counted day (newest first) + TOTAL: customers · bills · conversion · busiest hour · coverage
  card_hours  the newest day hour by hour: customers · bills · conversion
"""
from __future__ import annotations

import pandas as pd

D, WIDTH = "–", 1080          # ★ 27 Dec 2026: drawn at the WhatsApp width (crisp rule), was 1300


def _n(v):
    return f"{int(round(v)):,}" if v else D


def _pct(v):
    return f"{v:.1f}%" if v is not None else D


def _hr(h):
    return f"{h % 12 or 12} {'am' if h < 12 else 'pm'}"


def _cover(r):
    if not r.get("video_hours"):                 # Kammy's days carry no video hours: say whether the whole day was counted
        if r.get("counter", "").startswith("Kammy"):
            return "Full day" if r.get("complete") else "Not final yet"
        return D
    s = f"{float(r['video_hours']):.1f} h"
    return s + ("" if r.get("complete") else " · part day")


def card_days(d, store_name):
    import house_card as HC
    days = d["days"]
    if not days:
        return None
    rows, tc, tb = [], 0, 0
    for r in days:
        both = r["customers"] and r.get("bills")
        rows.append({"kind": "store", "red": set(),
                     "vals": [f"{pd.Timestamp(r['day']):%a %d %b}", _n(r["customers"]), _n(r.get("bills")),
                              _pct(r["conversion"]), _cover(r)]})
        if both:
            tc += r["customers"]
            tb += r["bills"]
    rows.append({"kind": "grand", "vals": ["OVERALL TOTAL", _n(tc), _n(tb), _pct(100 * tb / tc if tc else None), ""]})
    cols = [("Day", "l"), ("Customers", "r"), ("Bills", "r"), ("Conversion", "r"), ("Counted" if d.get("source") == "Kammy" else "Video counted", "r")]
    top = days[0]
    busiest = max(d["hours"], key=lambda h: h["customers"], default=None) if d["hours"] else None
    tiles = [("Customers", _n(top["customers"])), ("Bills", _n(top.get("bills"))), ("Conversion", _pct(top["conversion"])),
             ("Busiest hour", f"{_hr(busiest['hour'])} · {busiest['customers']}" if busiest else D)]
    kam = d.get("source") == "Kammy"
    note = (f"Camera counts (Kammy): people walking in at the entrance camera, staff and anyone back within 5 min left "
            f"out · not yet checked against a hand count · bills from the till · conversion = bills ÷ customers, so a "
            f"family of four buying once is one bill in four · totals over the days with both · not final yet = Kammy "
            f"may still correct that day · directors only") if kam else (
            f"Customers = people counted walking in at the entrance camera, staff left out, × {d['scale']:g} (the "
            f"calibration from the hand counts) · bills from the till · conversion = bills ÷ customers, so a family of "
            f"four buying once is one bill in four · totals over the days with both counts and bills · part day = "
            f"some video was missing · directors only")
    return HC.card("Store Vision · camera counts" if kam else "Store Vision · footfall", f"{store_name} — who walked in, who bought",
                   ("Newest day", f"{pd.Timestamp(top['day']):%d.%m.%Y}"), tiles, HC.grid(cols, rows), note, WIDTH)


def card_hours(d, store_name):
    import house_card as HC
    if not d["hours"] or not d["days"]:
        return None
    day = d["days"][0]["day"]
    rows = [{"kind": "store", "red": set(),
             "vals": [f"{_hr(h['hour'])}–{_hr(h['hour'] + 1)}", _n(h["customers"]), _n(h["bills"]), _pct(h["conversion"])]}
            for h in d["hours"]]
    tc, tb = sum(h["customers"] for h in d["hours"]), sum(h["bills"] for h in d["hours"])
    rows.append({"kind": "grand", "vals": ["OVERALL TOTAL", _n(tc), _n(tb), _pct(100 * tb / tc if tc else None)]})
    cols = [("Hour", "l"), ("Customers", "r"), ("Bills", "r"), ("Conversion", "r")]
    return HC.card("Store Vision · camera counts" if d.get("source") == "Kammy" else "Store Vision · footfall",
                   f"{store_name} — hour by hour", ("Day", f"{pd.Timestamp(day):%d.%m.%Y}"), [],
                   HC.grid(cols, rows), "Customers by the hour they walked in · bills by the hour on the bill · a bill can "
                   "fall in the hour after the customer walked in, so one hour's conversion can read high", WIDTH)


def pack_images(asof, rec=None):
    """★ 27 Dec 2026 (#220): the directors' pack pictures from the newest footfall_<day>.json (peanuts-data nightly
    export of footfall_report.data per store; the pack has no database). → [(file name, PNG bytes, variant)].
    [] when no file exists yet; a file older than two days before the pack's as-of raises (never yesterday's card
    passed off as today's)."""
    import datetime as dt
    import house_card as HC
    import stock_actions_pages as SA
    rec = SA.load("footfall_") if rec is None else rec
    if isinstance(rec, Exception):
        if "no stock actions file yet" in str(rec):
            return []
        raise RuntimeError(f"footfall file not read: {rec}")
    day = pd.Timestamp(rec.get("day")).normalize()
    if day < pd.Timestamp(asof).normalize() - pd.Timedelta(days=2):
        raise RuntimeError(f"newest footfall file is for {day:%d %b}, too old for the {pd.Timestamp(asof):%d %b} pack")
    out = []
    for code, d in sorted((rec.get("stores") or {}).items()):
        for r in d.get("days") or []:
            r["day"] = dt.date.fromisoformat(str(r["day"])[:10])
        name = d.get("store_name") or {"112": "Jayanagar"}.get(str(code), str(code))
        for kind, fn in (("days", card_days), ("hours", card_hours)):
            html = fn(d, name)
            if not html:
                continue
            for im in HC.images([html], WIDTH):
                import io
                from PIL import Image
                if im.width > WIDTH:                   # drawn at 2x; sent at the WhatsApp width (Vision, 27 Dec)
                    im = im.convert("RGB").resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
                b = io.BytesIO()
                im.save(b, "PNG")
                out.append((f"{pd.Timestamp(asof):%Y-%m-%d}_footfall_{code}_{kind}.png", b.getvalue(), f"{code}-{kind}"))
    return out
