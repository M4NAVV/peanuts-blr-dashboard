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
