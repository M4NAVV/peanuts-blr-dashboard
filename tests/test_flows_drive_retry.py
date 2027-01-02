"""★ 1 Jan 2027: a busy Drive is tried again; a real refusal is not."""
import pytest
import store_flows as F


class _E(Exception):
    def __init__(self, status, msg):
        super().__init__(msg); self.resp = type("R", (), {"status": status})()


class _Req:
    def __init__(self, fails): self.fails, self.n = list(fails), 0
    def execute(self):
        self.n += 1
        if self.fails:
            raise self.fails.pop(0)
        return {"files": []}


def test_busy_drive_is_tried_again(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    r = _Req([_E(403, "User rate limit exceeded. userRateLimitExceeded"), _E(503, "x")])
    assert F._drive_call(r) == {"files": []} and r.n == 3


def test_a_real_refusal_is_not_retried(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    r = _Req([_E(403, "The user does not have sufficient permissions")])
    with pytest.raises(_E):
        F._drive_call(r)
    assert r.n == 1


def test_gives_up_after_the_last_try(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    r = _Req([_E(429, "x")] * 6)
    with pytest.raises(_E):
        F._drive_call(r, tries=6)
    assert r.n == 6
