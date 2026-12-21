"""Stores · rollout — who is on what (Manav, 21 Dec 2026: "for all the stores that go live on this pos software of ours,
and everything like these things, i want a tab in the dashboard to reflect these, so i know whos on test, who went live
and all that. widen the scope of the stores tab to show all this.").

One row per store, plain words: the store PC (version, pilot/stable, last seen, health), the alterations counter
(off / practice / live, series, last bill, print setting), customer orders (off / on, open, last read), daily data
(last day loaded and how final it is, vfl tab day), cameras, and what the store is waiting for.

Source: rollout_<day>.json in Drive "Data platform checks", written by the data platform (peanuts-data rollout-view)
from the heartbeats / status.json, module settings, core.store_days and the typed "waiting for" notes. This module
only reads that file. NO customer data in it — no names, no mobiles.
"""
from __future__ import annotations

import pandas as pd

import stock_actions_pages as SAP

COLS = ["Store", "Store PC", "Health", "Alterations counter", "Customer orders", "Daily data", "Cameras", "Waiting for"]


def load():
    """The newest rollout_<day>.json, or an Exception saying why (the page says so)."""
    got = SAP.load("rollout_")
    if isinstance(got, Exception):                # the shared loader speaks of "stock actions": say "rollout" here
        return RuntimeError(str(got).replace("stock actions file", "rollout file").replace("the stock actions", "the rollout view"))
    return got


def _day(s):
    try:
        return f"{pd.Timestamp(s):%d %b}"
    except Exception:
        return str(s or "")


def _seen(s):
    try:
        return f"{pd.Timestamp(s):%d %b %H:%M}"
    except Exception:
        return str(s or "—")


def _alt(a):
    a = a or {}
    st = a.get("state") or "Off"
    if st == "Off":
        return "Off"
    bits = [st + (f" since {_day(a['since'])}" if a.get("since") and "since" not in st else "")]
    if a.get("last_bill"):
        bits.append(f"last bill {a['last_bill']}")
    if a.get("refund_series"):
        bits.append(f"refunds: {a['refund_series']}")
    if a.get("print_setting"):
        bits.append(f"print: {a['print_setting']}")
    return " · ".join(bits)


def _ord(o):
    o = o or {}
    if (o.get("state") or "Off") == "Off":
        return "Off"
    return " · ".join(b for b in ["On", f"{o['open']} open" if o.get("open") is not None else "",
                                  f"read {_day(o['last_read'])}" if o.get("last_read") else ""] if b)


def _cam(c):
    """'none' / 'door recording · counting on' — the file gives a dict {recording, counting} (or older: a string)."""
    if not isinstance(c, dict):
        return c or "none"
    rec, cnt = c.get("recording") or "none", c.get("counting") or "none"
    if rec == "none" and cnt == "none":
        return "none"
    return " · ".join(b for b in [rec if rec != "none" else "", f"counting {cnt}" if cnt != "none" else ""] if b)


def _data(d, vfl=True, pos=""):
    d = d or {}
    if not d.get("last_day"):                # 21 Dec: say it, never a bare dash
        if str(pos or "").lower() == "wizapp":   # Ops 21 Dec: 9 Cobb's POS is WizApp; the loader reads Ginesys only (on purpose, 10 Dec)
            return "WizApp POS · files arriving, not loaded yet"
        return "no days loaded yet" + (" · not in vfl tab" if vfl is False else "")
    out = f"{_day(d['last_day'])} {d.get('state') or ''}".strip()
    if d.get("vfl_tab_day"):
        out += f" · vfl tab {_day(d['vfl_tab_day'])}"
    elif vfl is False:
        out += " · not in vfl tab"          # Chief 21 Dec: a non-VFL store is not in the tab by design — never a blank
    else:
        out += " · vfl tab: not yet"
    return out


NOTE_MAX = 160


def _note(t):
    """'Waiting for' notes are typed by the Chief; the link is public, so: no 10-digit runs (a phone), at most
    NOTE_MAX characters. Money / customer / staff names are kept out by the Chief (rule in the tests)."""
    import re
    if isinstance(t, dict):                      # Ops' file: {"note", "by", "at"} — show who and when after the note
        who = " · ".join(x for x in (str(t.get("by") or "").strip(), _seen(t["at"]) if t.get("at") else "") if x)
        t = f"{str(t.get('note') or '').strip()}" + (f" ({who})" if who and t.get("note") else "")
    t = re.sub(r"\d{10,}", "[number removed]", str(t or "").strip())
    return (t[:NOTE_MAX - 1].rstrip() + "…") if len(t) > NOTE_MAX else (t or "—")


def table(rec, names=None) -> tuple[pd.DataFrame, dict, str]:
    """(one row per store, counts for the tiles, as-of text). `names` = {code: the name the morning reports use}
    (store master); a store not in it keeps the file's name, and a name that still repeats gets its city.
    Raises nothing: an unreadable file gives an empty table and the reason in the as-of text."""
    names = {str(k): v for k, v in (names or {}).items()}
    if isinstance(rec, Exception) or not rec:
        return pd.DataFrame(columns=COLS), {}, f"rollout file not read: {rec}"
    rows, n = [], {"stores": 0, "pilot": 0, "alt_practice": 0, "alt_live": 0, "orders_on": 0, "cameras": 0, "needs": 0}
    stores = rec.get("stores") or []
    stores = stores if isinstance(stores, list) else list(stores.values())
    nm = {str(s.get("store")): names.get(str(s.get("store"))) or s.get("name") or "" for s in stores}
    dup = {v for v in nm.values() if list(nm.values()).count(v) > 1}
    for s in stores:
        c = str(s.get("store"))
        if nm[c] in dup and s.get("city"):
            nm[c] = f"{nm[c]}, {str(s['city']).title()}"
    for s in sorted(stores, key=lambda s: (str(s.get("region") or ""), int(s.get("store") or 0))):
        a = s.get("agent") or {}
        health = "ok" if (a.get("health") or "ok") == "ok" else f"{a.get('health')}: {a.get('health_reason') or '?'}"
        alt = s.get("alterations") or {}
        rows.append({"Store": f"{s.get('store')} {nm[str(s.get('store'))]}".strip(),
                     "Store PC": f"{a.get('version') or '—'} · {a.get('channel') or 'stable'} · seen {_seen(a.get('pc_last_seen'))}",
                     "Health": health, "Alterations counter": _alt(alt), "Customer orders": _ord(s.get("orders")),
                     "Daily data": _data(s.get("data"), s.get("vfl"), (s.get("agent") or {}).get("pos") or s.get("pos")), "Cameras": _cam(s.get("cameras")),
                     "Waiting for": _note(s.get("pending")), "_region": s.get("region") or ""})
        n["stores"] += 1
        n["pilot"] += (a.get("channel") == "pilot")
        n["alt_practice"] += str(alt.get("state") or "").startswith("Practice")
        n["alt_live"] += str(alt.get("state") or "").startswith("Live")
        n["orders_on"] += (str((s.get("orders") or {}).get("state")) == "On")
        n["cameras"] += _cam(s.get("cameras")) != "none"
        n["needs"] += health != "ok"
    return pd.DataFrame(rows), n, f"as of {_seen(rec.get('as_of'))}"
