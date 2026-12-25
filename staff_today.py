"""STAFF TODAY: head office's attendance counts from Peanuts HR, on the Whole-Portfolio page (25 Dec 2026, Manav: "fine").

Counts and store names only. Anything else in the feed is dropped in `clean`, so a staff name can never be drawn.
★ THE SPACE IS PUBLIC. Counts by store say which shop is short-staffed right now, so the card sits behind a passcode and
  nothing is fetched before it is entered. No passcode set = the card stays shut.
Both are Space Secrets, typed by Manav, never in this repo (it is public too):
  PEANUTSHR_SUMMARY_SECRET   signs the call; without it the section is not on the page at all
  STAFF_CARD_PASSCODE        what the directors type (8 characters or more)
★ A feed that is down says why on screen. Never a blank, never yesterday's figures as today's.
"""
import datetime as dt
import hashlib
import hmac
import html as H
import os
import time

LABEL = "🙋 Staff today"
URL = "https://hr.peanutsretail.com/v1/summary"
CONSOLE = "https://hr.peanutsretail.com/console/today"
CACHE_S, STALE_MIN, TIMEOUT_S = 300, 20, 8
TRIES, LOCK_S, MIN_CODE = 10, 600, 8
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
COUNTS = ("in", "rostered", "late", "not_in", "week_off", "needs_you")
_wrong: list[float] = []                       # times of wrong passcodes, every visitor together


class FeedDown(Exception):
    """Why the card has no figures, in words for the screen."""


def _secret(name: str) -> str:
    if os.environ.get(name):
        return os.environ[name].strip()
    try:
        import streamlit as st
        return str(st.secrets.get(name) or "").strip()
    except Exception:
        return ""


def on() -> bool:
    return bool(_secret("PEANUTSHR_SUMMARY_SECRET"))


def sign(ts: str, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), ts.encode(), hashlib.sha256).hexdigest()


# ── the feed ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _count(d: dict, k: str, where: str) -> int:
    v = d.get(k)
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise FeedDown(f"Peanuts HR sent something this card can't read ({where}: {k}).")
    return v


def clean(d) -> dict:
    """Only the agreed fields, checked. A half-right answer is refused, not half drawn."""
    if not isinstance(d, dict) or not isinstance(d.get("stores"), list):
        raise FeedDown("Peanuts HR sent something this card can't read.")
    try:
        at = dt.datetime.fromisoformat(str(d.get("as_of")).replace("Z", "+00:00"))
    except ValueError:
        raise FeedDown("Peanuts HR didn't say what time its counts are from.") from None
    out = {k: _count(d, k, "overall") for k in COUNTS}
    out["as_of"] = (at if at.tzinfo else at.replace(tzinfo=IST)).astimezone(IST)
    out["stores"] = []
    for s in d["stores"]:
        if not isinstance(s, dict) or not str(s.get("name") or "").strip():
            raise FeedDown("Peanuts HR sent a store without a name.")
        name, look = str(s["name"]).strip()[:40], s.get("look")
        if not isinstance(look, str):            # "late" | "not_in" | "" (agreed 25 Dec). A flag only: its words are never drawn
            raise FeedDown(f"Peanuts HR sent something this card can't read ({name}: look).")
        out["stores"].append({"name": name, **{k: _count(s, k, name) for k in ("in", "rostered", "late", "not_in")},
                              "look": bool(look)})
    return out


def fetch() -> dict:
    import requests
    ts = str(int(time.time()))
    try:
        r = requests.get(_secret("PEANUTSHR_SUMMARY_URL") or URL, timeout=TIMEOUT_S, allow_redirects=False, headers={
            "X-Peanutshr-Ts": ts, "X-Peanutshr-Signature": sign(ts, _secret("PEANUTSHR_SUMMARY_SECRET"))})
    except requests.Timeout:
        raise FeedDown(f"Peanuts HR didn't answer within {TIMEOUT_S} seconds.") from None
    except requests.RequestException:
        raise FeedDown("Peanuts HR can't be reached right now.") from None
    if r.status_code != 200:
        raise FeedDown({401: "Peanuts HR refused the dashboard's key. The two secrets don't match.",
                        503: "The staff counts are switched off on Peanuts HR's side."}.get(
            r.status_code, f"Peanuts HR answered with an error ({r.status_code})."))
    try:
        return clean(r.json())
    except ValueError:
        raise FeedDown("Peanuts HR sent something this card can't read.") from None


# ── the passcode ─────────────────────────────────────────────────────────────────────────────────────────────────────
def check_code(typed: str, now: float | None = None) -> str:
    """'' when right, else what to say. Wrong tries are counted for everyone together: a new browser gets no new tries."""
    now = time.time() if now is None else now
    want = _secret("STAFF_CARD_PASSCODE")
    if len(want) < MIN_CODE:
        return "This card has no passcode yet, so it stays shut."
    _wrong[:] = [t for t in _wrong if now - t < LOCK_S]
    if len(_wrong) >= TRIES:
        return "Too many wrong tries. Please try again in 10 minutes."
    if hmac.compare_digest(str(typed).strip().encode(), want.encode()):
        return ""
    _wrong.append(now)
    return "That passcode isn't right."


# ── the look: Brand's guide for apps and dashboards, 25 Dec 2026 ─────────────────────────────────────────────────────
CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;500;600&family=Newsreader:opsz,wght@6..72,300&display=swap');
.stf{background:#F6F1E7;border:1px solid #E4DCCB;border-radius:14px;padding:24px;color:#16130E;font:400 16px/1.45 'Hanken Grotesk',system-ui,sans-serif;font-variant-numeric:tabular-nums;max-width:1080px}
.stf *{box-sizing:border-box}
.stf .top{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:4px 16px;margin-bottom:16px}
.stf .t{font:300 36px/1.1 Newsreader,Georgia,serif;color:#14532D}
.stf .soft{color:#6B655B;font-size:15px}
.stf .g{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.stf .k,.stf .box{background:#fff;border:1px solid #E4DCCB;border-radius:12px;padding:14px 16px}
.stf .l{font-weight:600;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#6B655B}
.stf .n{font:300 44px/1.15 Newsreader,Georgia,serif;font-variant-numeric:tabular-nums lining-nums}
.stf .bad{color:#B3261E}.stf .box{margin-top:12px}
.stf .h{font:300 22px/1.2 Newsreader,Georgia,serif}
.stf table{width:100%;border-collapse:collapse;margin:8px 0 0;font-size:15px}
.stf th{font-weight:600;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#6B655B;text-align:right;padding:6px 8px;border:0;border-bottom:1px solid #E4DCCB}
.stf td{text-align:right;padding:9px 8px;border:0;border-bottom:1px solid #F0EADD}.stf tr:last-child td{border-bottom:0}
.stf th:first-child,.stf td:first-child{text-align:left;padding-left:0}
.stf .chip{display:inline-block;border-radius:999px;padding:3px 11px;font-weight:600;font-size:14px;color:#8A5A12;background:#FBF0DC}
.stf .chip.ok{color:#14532D;background:#E6F0E9}
.stf .row{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px}
.stf a.go,.stf a.go:visited{display:inline-flex;align-items:center;min-height:44px;padding:0 20px;border-radius:12px;background:#14532D;color:#fff;font-weight:600;text-decoration:none}
@media(max-width:640px){.stf{padding:16px}.stf .t{font-size:28px}.stf .g{grid-template-columns:repeat(2,1fr)}.stf .n{font-size:40px}.stf a.go{width:100%;justify-content:center}}
</style>"""

BUTTON = f'<a class="go" href="{CONSOLE}" target="_blank" rel="noopener noreferrer">Open Peanuts HR</a>'


def _when(at: dt.datetime, now: dt.datetime) -> str:
    return f"As of {at:%H:%M} today" if at.date() == now.date() else f"As of {at.day} {at:%b %Y, %H:%M}"


def card(d: dict, now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now(IST)
    age = int((now - d["as_of"]).total_seconds() // 60)
    e = H.escape
    gap = ' style="margin-top:12px"' if age > STALE_MIN else ""
    old = (f'<div class="box"><span class="chip">Old counts</span> These are {age // 60} h {age % 60} min old. Peanuts HR hasn\'t sent newer ones.</div>'
           if age > STALE_MIN else "")
    kp = "".join(f'<div class="k"><div class="l">{l}</div><div class="n{c}">{v}</div><div class="soft">{s}</div></div>' for l, v, s, c in (
        ("In", d["in"], f"of {d['rostered']} due today", ""),
        ("Late", d["late"], "came in after their start time", " bad" if d["late"] else ""),
        ("Not yet in", d["not_in"], "due today, no punch yet", " bad" if d["not_in"] else ""),
        ("Off today", d["week_off"], "week off, leave or holiday", "")))
    look = [s for s in d["stores"] if s["look"]]
    one = e(d["stores"][0]["name"]) if len(d["stores"]) == 1 else ""       # the pilot: never call one store OVERALL
    who = f"{one} doesn't need a look." if one else f'None of the {len(d["stores"])} stores needs a look.'
    if not d["stores"]:
        body = '<div class="soft">No store has sent a count yet today. The first punches usually land around 10:00.</div>'
    elif not look:
        body = f'<div style="margin-top:8px"><span class="chip ok">All fine</span> {who}</div>'
    else:
        body = ("<table><tr><th>Store</th><th>In</th><th>Late</th><th>Not yet in</th></tr>" + "".join(
            f'<tr><td>{e(s["name"])}</td><td style="white-space:nowrap">{s["in"]} of {s["rostered"]}</td><td>{s["late"]}</td><td>{s["not_in"]}</td></tr>' for s in look) + "</table>")
    n, some = d["needs_you"], f' · {len(look)} of {len(d["stores"])}' if look else ""
    hr = (f'<span class="chip">Waiting</span> {n} HR decision{"" if n == 1 else "s"} to make' if n
          else '<span class="chip ok">Clear</span> No HR decisions waiting')
    return (CSS + f'<div class="stf"><div class="top"><div class="t">Staff today</div><div class="soft">{one + " only so far" if one else "OVERALL"} · {_when(d["as_of"], now)}</div></div>'
            f'{old}<div class="g"{gap}>{kp}</div>'
            f'<div class="box"><div class="h">Stores that need a look{some}</div>{body}</div>'
            f'<div class="box row"><div>{hr}</div>{BUTTON}</div></div>')


def down(why: str) -> str:
    return (CSS + '<div class="stf"><div class="top"><div class="t">Staff today</div></div><div class="box" style="margin-top:0">'
            f'<span class="chip">No counts right now</span> {H.escape(why)}<div class="soft" style="margin:6px 0 14px">'
            f'Nothing is shown in place of today\'s figures. Try again in a minute, or look in Peanuts HR.</div>{BUTTON}</div></div>')


def render() -> None:
    import streamlit as st
    if not st.session_state.get("staff_ok"):
        st.subheader("Staff today")
        with st.form("staff_gate", border=False):
            typed = st.text_input("Passcode", type="password", key="staff_code", max_chars=80)
            go = st.form_submit_button("Open")
        st.caption("Attendance counts are for Peanuts head office and directors. Ask Manav for the passcode.")
        if go:
            say = check_code(typed)
            if say:
                st.error(say)
            else:
                st.session_state["staff_ok"] = True
                st.rerun()
        return
    try:
        st.markdown(card(_cached()), unsafe_allow_html=True)
    except FeedDown as e:                       # never cached: the next look asks again
        st.markdown(down(str(e)), unsafe_allow_html=True)


def _cached() -> dict:
    import streamlit as st
    global _cache
    if _cache is None:
        _cache = st.cache_data(ttl=CACHE_S, show_spinner="Asking Peanuts HR…", max_entries=1)(fetch)
    return _cache()


_cache = None
