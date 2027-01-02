"""★ 19 Dec 2026 — the add-on sample (#47 v1) lost every stock block: built where Google's Drive library was not
installed, so 'Online orders and stock out' and 'your stock actions' both said "could not be read (ModuleNotFoundError)".
A manager pack must never carry a "could not be read" stock block when the stock file is there."""
import importlib
import json

import pytest

import snapshots_a4 as A4
import stock_actions_pages as SA


@pytest.mark.parametrize("mod", ["googleapiclient.discovery", "google.oauth2.service_account", "store_flows"])
def test_the_modules_the_stock_blocks_read_with_are_installed(mod):
    """Only where the packs are BUILT (the sender's CI sets PACKS_BUILT_HERE=1); the Dashboard's own CI never reads
    Drive, so the libraries are not installed there."""
    import os
    if not os.environ.get("PACKS_BUILT_HERE"):
        pytest.skip("packs are not built here (sender CI sets PACKS_BUILT_HERE=1)")
    importlib.import_module(mod)


def _captions(monkeypatch):
    seen = []
    real = A4._caption

    def spy(width, title, sub="", *a, **k):
        seen.append(f"{title} {sub}")
        return real(width, title, sub, *a, **k)
    monkeypatch.setattr(A4, "_caption", spy)
    return seen


def test_stock_actions_from_a_file_that_exists_never_say_could_not_be_read(monkeypatch, tmp_path):
    rec = {"day": "2026-12-18", "stores": {"112": {"as_of": "2026-12-18", "open": {}, "batch": []}}}
    f = tmp_path / "stock_tasks_2026-12-18.json"
    f.write_text(json.dumps(rec))
    monkeypatch.setenv("STOCK_TASKS_FILE", str(f))
    got = SA.load()
    assert isinstance(got, dict), f"stock file exists but load() gave {got!r}"
    seen = _captions(monkeypatch)
    SA.pages(got, 112, "Jayanagar")
    assert not [c for c in seen if "could not be read" in c]


def test_a_missing_file_still_says_so(monkeypatch, tmp_path):
    monkeypatch.setenv("STOCK_TASKS_FILE", str(tmp_path / "nope.json"))
    seen = _captions(monkeypatch)
    SA.pages(SA.load(), 112, "Jayanagar")
    assert [c for c in seen if "could not be read" in c]      # never a silent blank


def _t(kind, n=1, to="Jayanagar"):
    return {"kind": kind, "pcs": n, "barcode": f"89{kind}{n:04d}", "to_name": to, "request_no": "R1",
            "facts": {"design": "D1", "colour": "01-RED", "size": "40", "days": 150, "why": "Non-moving", "late": 3,
                      "b_sold": 2}}


def test_stock_actions_are_one_block_per_action(monkeypatch):
    """★ 19 Dec 2026 — Manav: each action in its own block (1 Pack for our stores — GRT raised · 2 Send back to VFL ·
    3 VFL transfers · 4 Coming to you · 5 Push on the floor), headings carry the pieces, an empty block says so."""
    seen = []
    real = SA.band
    monkeypatch.setattr(SA, "band", lambda W, c, title, what="": seen.append(title) or real(W, c, title, what))
    q = [_t(1, 2), _t(1, 1), _t(2, 1, "VFL store - Owner Pvt Ltd - Patna")]
    rec = {"day": "2026-12-18", "stores": {"112": {"as_of": "2026-12-18", "queue": q, "today_n": 3, "coming": [],
                                                    "push": [dict(_t(4), list_rank=1)]}}}
    pages = SA.pages(rec, 112, "Jayanagar", {})
    assert pages
    heads = [h for h in seen if "(continued)" not in h]
    assert heads[:4] == ["Pack for our stores — GRT raised — 0 pcs", "Send back to VFL — 3 pcs", "VFL transfers — 1 pcs",
                         "Coming to you — 0 pcs"]
    assert heads[-1] == "Push on the floor — 1 pcs"


def test_grt_moves_come_first_with_their_grt(monkeypatch):
    """A GRT-raised move is block 1, with its GRT number and the day it was raised."""
    seen = []
    real = SA.band
    monkeypatch.setattr(SA, "band", lambda W, c, title, what="": seen.append(title) or real(W, c, title, what))
    mv = _t(3, 2, "Grand Kamraj Road")
    mv["facts"].update(grt_no="GRT/0042", grt_on="2026-12-19")
    rec = {"day": "2026-12-19", "stores": {"112": {"as_of": "2026-12-19", "queue": [mv, _t(1)], "today_n": 2, "coming": []}}}
    assert SA.pages(rec, 112, "Jayanagar", {})
    seen = [h for h in seen if "(continued)" not in h]
    assert seen[0] == "Pack for our stores — GRT raised — 2 pcs" and seen[1] == "Send back to VFL — 1 pcs"


def _bands(monkeypatch, st):
    seen = []
    real = SA.band
    monkeypatch.setattr(SA, "band", lambda W, c, title, what="": seen.append((title, what)) or real(W, c, title, what))
    base = {"as_of": "2026-12-23", "queue": [_t(1, 2), _t(2, 1, "VFL store - Owner Pvt Ltd - Patna")], "today_n": 2,
            "coming": [], "push": []}
    got = SA.pages({"day": "2026-12-23", "stores": {"112": {**base, **st}}}, 112, "Jayanagar", {})
    return got, [s for s in seen if "(continued)" not in s[0]]


def _gr(n):
    return [{"piece": f"D{i} · Red · 40", "bar": f"89{i:06d}", "days": "248+", "n": 1, "why": "VFL's GR lapsed, raise again"}
            for i in range(n)]


def test_the_sansar_blocks_replace_send_back_to_vfl(monkeypatch):
    """★ 24 Dec 2026 (#192 + #193)."""
    got, seen = _bands(monkeypatch, {"sansar": _gr(50), "sansar_wait": 2510, "sansar_pack": _gr(3)})
    heads = [h for h, _ in seen]
    assert "Raise a GR in SANSAR — 50 pcs" in heads and "Pack for VFL — accepted — 3 pcs" in heads
    assert not [h for h in heads if h.startswith("Send back to VFL")]
    assert "2,510 pcs" in dict(seen)["Raise a GR in SANSAR — 50 pcs"] and len(got) == 2


def test_an_empty_sansar_list_still_says_nothing_today(monkeypatch):
    got, seen = _bands(monkeypatch, {"sansar": [], "sansar_wait": 0, "sansar_pack": []})
    assert "Raise a GR in SANSAR — 0 pcs" in [h for h, _ in seen] and got


def test_a_file_without_the_sansar_list_keeps_send_back_to_vfl(monkeypatch):
    """The returns must never drop off the page because the engine has not switched over."""
    _, seen = _bands(monkeypatch, {})
    heads = [h for h, _ in seen]
    assert "Send back to VFL — 2 pcs" in heads and not [h for h in heads if "SANSAR" in h or "accepted" in h]


def _lines(monkeypatch, st):
    said = []
    real = SA._line
    monkeypatch.setattr(SA, "_line", lambda W, t: said.append(t) or real(W, t))
    got, _ = _bands(monkeypatch, st)
    return got, [t for t in said if t.startswith("Listed earlier")]


def test_pieces_listed_earlier_are_said_in_one_line(monkeypatch):
    """★ 26 Dec 2026 (Merch): with today's list and with none; never worded as if the store had raised them all."""
    want = ["Listed earlier, not yet accepted by VFL: 1,150 pcs. They stay off this list; after 21 days the back office follows up."]
    for rows in (_gr(50), []):
        got, said = _lines(monkeypatch, {"sansar": rows, "sansar_wait": 10, "sansar_pack": [], "track": {"raised_wait": 1150.0}})
        assert got and said == want


def test_no_line_and_the_same_page_when_nothing_is_resting(monkeypatch):
    base = {"sansar": _gr(5), "sansar_wait": 10, "sansar_pack": []}
    plain, _ = _bands(monkeypatch, base)
    for track in ({"raised_wait": 0}, {"raised_wait": None}, {}, None):
        got, said = _lines(monkeypatch, {**base, "track": track})
        assert not said and [p.tobytes() for p in got] == [p.tobytes() for p in plain]
