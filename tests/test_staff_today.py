"""STAFF TODAY (25 Dec 2026): counts only, behind a passcode, and a feed that is down says why."""
import copy
import datetime as dt
import hashlib
import hmac
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

import staff_today as S

NOW = dt.datetime(2026, 12, 25, 16, 12, tzinfo=S.IST)
FEED = {"as_of": "2026-12-25T16:10:00+05:30", "in": 142, "rostered": 151, "late": 6, "not_in": 9, "week_off": 21, "needs_you": 3,
        "stores": [{"name": "Grand", "in": 14, "rostered": 18, "late": 2, "not_in": 4, "look": "late"},
                   {"name": "Sevok Road <b>", "in": 3, "rostered": 5, "late": 0, "not_in": 2, "look": "not_in"},
                   {"name": "Jayanagar", "in": 12, "rostered": 12, "late": 0, "not_in": 0, "look": ""}]}
SECRET, CODE = "stub-secret", "correct horse"


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("PEANUTSHR_SUMMARY_SECRET", SECRET)
    monkeypatch.setenv("STAFF_CARD_PASSCODE", CODE)
    S._wrong.clear()
    S._cache = None


@pytest.fixture()
def hr(monkeypatch):
    """A stand-in Peanuts HR that checks the key as the real one will."""
    box = {"status": 200, "body": copy.deepcopy(FEED), "wait": 0, "calls": 0}

    class Hd(BaseHTTPRequestHandler):
        def do_GET(self):
            box["calls"] += 1
            time.sleep(box["wait"])
            ts = self.headers.get("X-Peanutshr-Ts", "0")
            want = "sha256=" + hmac.new(SECRET.encode(), ts.encode(), hashlib.sha256).hexdigest()
            ok = self.headers.get("X-Peanutshr-Signature") == want and abs(time.time() - int(ts)) < 300
            out = box["body"] if isinstance(box["body"], bytes) else json.dumps(box["body"]).encode()
            self.send_response(box["status"] if ok else 401)
            self.end_headers()
            try:
                self.wfile.write(out)
            except OSError:
                pass

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), Hd)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("PEANUTSHR_SUMMARY_URL", f"http://127.0.0.1:{srv.server_port}/v1/summary")
    yield box
    srv.shutdown()


def test_the_signed_call_and_the_card(hr):
    page = S.card(S.fetch(), NOW)
    for words in ("OVERALL · As of 16:10 today", ">142<", "of 151 due today", ">21<", "Stores that need a look · 2 of 3",
                  "14 of 18", "week off, leave or holiday", "3 HR decisions to make", S.CONSOLE):
        assert words in page, words
    assert "Jayanagar" not in page and "<b>" not in page and "not_in" not in page          # fine stores aren't listed; names are escaped


def test_nothing_but_the_agreed_fields_is_ever_drawn(hr):
    hr["body"]["staff"] = [{"name": "Ravi Kumar"}]
    hr["body"]["stores"][0]["people"] = ["Ravi Kumar"]
    assert "Ravi" not in S.card(S.fetch(), NOW)


@pytest.mark.parametrize("change,says", [
    ({"status": 503}, "switched off"), ({"status": 500}, "error (500)"), ({"status": 302}, "error (302)"), ({"body": b"<html>"}, "can't read"),
    ({"body": {**FEED, "late": "6"}}, "can't read"), ({"body": {**FEED, "in": -1}}, "can't read"),
    ({"body": {**FEED, "as_of": None}}, "what time"), ({"body": {**FEED, "stores": None}}, "can't read"), ({"wait": 1}, "didn't answer")])
def test_a_bad_feed_says_why_and_shows_no_figure(hr, monkeypatch, change, says):
    monkeypatch.setattr(S, "TIMEOUT_S", 0.3)
    hr.update(change)
    with pytest.raises(S.FeedDown) as e:
        S.fetch()
    page = S.down(str(e.value))
    assert says in str(e.value) and "142" not in page and S.CONSOLE in page


def test_a_wrong_key_and_an_unreachable_feed(hr, monkeypatch):
    monkeypatch.setenv("PEANUTSHR_SUMMARY_SECRET", "other")
    with pytest.raises(S.FeedDown, match="don't match"):
        S.fetch()
    monkeypatch.setenv("PEANUTSHR_SUMMARY_URL", "http://127.0.0.1:1/")
    with pytest.raises(S.FeedDown, match="can't be reached"):
        S.fetch()


def test_old_counts_say_so_and_quiet_days_read_well():
    d = S.clean(FEED)
    assert "Old counts" not in S.card(d, NOW) and "0 h 50 min old" in S.card(d, NOW + dt.timedelta(minutes=48))
    assert "As of 25 Dec 2026, 16:10" in S.card(d, NOW + dt.timedelta(days=1))
    calm = S.card({**d, "needs_you": 0, "stores": [d["stores"][2]]}, NOW)
    assert "Jayanagar doesn't need a look" in calm and "No HR decisions waiting" in calm
    assert "No store has sent a count yet" in S.card({**d, "stores": []}, NOW)


def test_the_pilot_shows_one_store_and_never_calls_it_overall():
    one = {"name": "Head Office", "in": 9, "rostered": 12, "late": 2, "not_in": 3, "look": "late"}
    page = S.card(S.clean({**FEED, "in": 9, "rostered": 12, "late": 2, "not_in": 3, "week_off": 2, "stores": [one]}), NOW)
    assert "Head Office only so far · As of 16:10 today" in page and "OVERALL" not in page and "1 of 1" in page
    assert "OVERALL" in S.card(S.clean(FEED), NOW)


@pytest.mark.parametrize("look", [True, None, 1])
def test_a_look_of_the_wrong_kind_is_refused(look):
    with pytest.raises(S.FeedDown, match="look"):
        S.clean({**FEED, "stores": [{**FEED["stores"][0], "look": look}]})


def test_the_passcode(monkeypatch):
    assert S.check_code(CODE, 0) == ""
    for i in range(S.TRIES):
        assert "isn't right" in S.check_code("guess", i)
    assert "Too many" in S.check_code(CODE, 20)                    # locked for everyone, even with the right one
    assert S.check_code(CODE, S.LOCK_S + 20) == ""
    for weak in ("", "1234"):
        monkeypatch.setenv("STAFF_CARD_PASSCODE", weak)
        assert "stays shut" in S.check_code(weak, 9999)


def test_off_until_the_secret_exists(monkeypatch):
    assert S.on()
    monkeypatch.delenv("PEANUTSHR_SUMMARY_SECRET")
    assert not S.on()


def test_on_screen_nothing_is_fetched_before_the_passcode(hr):
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    at = AppTest.from_string("import staff_today; staff_today.render()", default_timeout=20).run()
    assert not at.exception and hr["calls"] == 0 and not at.markdown
    at.text_input[0].input("wrong")
    at.button[0].click().run()
    assert hr["calls"] == 0 and "isn't right" in at.error[0].value
    at.text_input[0].input(CODE)
    at.button[0].click().run()
    assert hr["calls"] == 1 and "Stores that need a look" in at.markdown[0].value
    again = AppTest.from_string("import staff_today; staff_today.render()", default_timeout=20)
    again.session_state["staff_ok"] = True
    again.run()
    assert hr["calls"] == 1                                       # kept for five minutes


def test_no_secret_is_written_in_the_repo():
    src = (Path(S.__file__)).read_text()
    assert "environ" in src and SECRET not in src
