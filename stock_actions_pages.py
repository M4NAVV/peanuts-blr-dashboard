"""The manager's "Your stock actions" pages at the end of the morning pack (16 Dec 2026; peanuts-data
docs/STOCK_ACTIONS_DESIGN.md, Manav: "yes").

The tasks come ready-made from the data platform's stock actions engine (peanuts-data stock_actions.py), which writes
stock_tasks_<day>.json to Drive "Data platform checks" after each night's stock lists load. This module only reads that
file and draws the store's pages — so the manager's list, the back office's figures and the bot always agree.

Sections (pieces only — no rupees on a manager's page, Manav 11 Dec):
  A  Send back to VFL     VFL's non-moving / defective return requests, pieces still in the store
  B  VFL transfers        VFL's requests to send pieces to another store
  C  Move to our stores   our own transfers, grouped by the store to send to (one bundle each)
  D  Coming to you        what our other stores are sending this store — check it in
  E  Push on the floor    the store's oldest unsold pieces with no better home
Every piece listed, headings on every page, nothing shrunk or cut (report law 6).
"""
from __future__ import annotations

import collections
import json
import re
import os

import pandas as pd

PIECE_HEAD = "PIECE (DESIGN · COLOUR · SIZE)"


def is_day_file(name, prefix):
    """<prefix><YYYY-MM-DD>… only (never exp1_split_… for 'exp1_')."""
    return name.startswith(prefix) and bool(re.match(r"\d{4}-\d{2}-\d{2}", name[len(prefix):]))


def load(prefix="stock_tasks_"):
    """The newest <prefix><day>.json (default stock_tasks_; VFL 15 reads vfl15_stock_), or an Exception saying why it could not be read (the page says so)."""
    local = os.environ.get("STOCK_TASKS_FILE", "").strip()   # a local record (samples / dry runs) instead of Drive
    if local:
        try:
            with open(local) as fh:
                return json.load(fh)
        except Exception as e:
            return e
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        raw = os.environ.get("TAILORING_CREDS_JSON", "").strip()
        root = os.environ.get("ACCOUNTS_FOLDER", "").strip()
        scopes = ["https://www.googleapis.com/auth/drive.readonly"]
        if raw:
            cred = service_account.Credentials.from_service_account_info(json.loads(raw), scopes=scopes)
        else:
            # ★ 21 Dec 2026 (#120): on the Space the key comes the way the Alterations tab gets it (st.secrets / the
            # read-only key file) — the packs read Drive from GitHub Actions, the Space never had these env vars.
            import tailoring as _T
            key = _T.creds_path()
            if not os.path.exists(key):
                return RuntimeError("no Drive access set for the stock actions")
            cred = service_account.Credentials.from_service_account_file(key, scopes=scopes)
        s = build("drive", "v3", credentials=cred, cache_discovery=False)
        kw = dict(supportsAllDrives=True, includeItemsFromAllDrives=True)
        inside = f"'{root}' in parents and " if root else ""      # no folder set: the one folder of that name it can see
        f = s.files().list(q=f"{inside}name='Data platform checks' and mimeType='application/vnd.google-apps.folder' "
                             "and trashed=false", fields="files(id)", **kw,
                           **({} if root else {"corpora": "allDrives"})).execute()["files"]
        if not f:
            return RuntimeError("the 'Data platform checks' folder was not found")
        # ★ 1 Jan 2027: only <prefix><YYYY-MM-DD>… counts. 'exp1_' also matched exp1_split_ / exp1_inputs_, which sort above
        # exp1_2026-12-31.json, so the 1 Jan packs read the split file and named the page missing (as_of None).
        g, tok = [], None
        while True:
            r = s.files().list(q=f"'{f[0]['id']}' in parents and name contains '{prefix}' and trashed=false",
                               fields="nextPageToken, files(id,name)", pageSize=1000, pageToken=tok, **kw).execute()
            g += [x for x in r["files"] if is_day_file(x["name"], prefix)]
            tok = r.get("nextPageToken")
            if not tok:
                break
        g.sort(key=lambda x: x["name"], reverse=True)
        if not g:
            return RuntimeError("no stock actions file yet")
        return json.loads(s.files().get_media(fileId=g[0]["id"], supportsAllDrives=True).execute())
    except Exception as e:                                   # never a silent blank: the page says it could not be read
        return e


def _colour(facts):
    c = str(facts.get("colour") or "").strip()
    if c:
        return c.split("-", 1)[-1].strip().title()
    item = str(facts.get("item") or "")
    rest = item.split("-", 1)[1] if "-" in item else ""
    size = str(facts.get("size") or "").strip()
    rest = rest.strip()
    if size and rest.upper().endswith(size.upper()):
        rest = rest[: -len(size)].strip()
    return rest.title()


def _piece(facts):
    return " · ".join(x for x in (str(facts.get("design") or "").strip(), _colour(facts), str(facts.get("size") or "").strip()) if x)


def _when(late):
    late = int(late or 0)
    return f"{late} days late" if late > 0 else ("due today" if late == 0 else f"due in {-late} days")


def _short(name):
    n = str(name or "").strip()
    for p in ("Peanuts Retail Pvt. Ltd. - ", "Peanuts Retail Pvt Ltd - "):
        if n.startswith(p):
            n = n[len(p):]
    return n or "not given"


def sections(st, names):
    """[(title, note, spec, rows)] for one store's record (st = rec['stores'][code]); names: {code: short store name}."""
    batch = st.get("batch") or []
    k = collections.defaultdict(list)
    for t in batch:
        k[t["kind"]].append(t)
    out = []
    if k[1]:
        rows = [{"when": _when(t["facts"].get("late")), "piece": _piece(t["facts"]), "bar": t.get("barcode") or "",
                 "req": t.get("request_no") or "", "why": t["facts"].get("why") or "", "n": float(t["pcs"])} for t in k[1]]
        out.append(("A · Send back to VFL", "VFL's return requests (non-moving and defective) — the pieces are still in the "
                    "store · pack them, then mark them packed in the POS",
                    [("when", "text", "WHEN"), ("piece", "text", PIECE_HEAD), ("bar", "text", "BARCODE"),
                     ("req", "text", "REQUEST"), ("why", "text", "WHY"), ("n", "int", "PCS")], rows))
    if k[3]:
        k3 = sorted(k[3], key=lambda t: (str(t.get("to_name") or ""), -float(t["facts"].get("b_sold") or 0)))
        rows = [{"to": t.get("to_name") or names.get(str(t.get("to_store")), t.get("to_store")), "piece": _piece(t["facts"]),
                 "bar": t.get("barcode") or "", "days": int(t["facts"].get("days") or 0),
                 "sold": float(t["facts"].get("b_sold") or 0), "n": float(t["pcs"])} for t in k3]
        out.append(("C · Move to our stores", "not sold here since it arrived, and our store named sold this design "
                    "(in other sizes) in the last 30 days and has none in this size · one bundle per store · raise the "
                    "transfer in the POS and send",
                    [("to", "text", "SEND TO"), ("piece", "text", PIECE_HEAD), ("bar", "text", "BARCODE"),
                     ("days", "int", "DAYS UNSOLD HERE"), ("sold", "int", "DESIGN SOLD THERE (30 DAYS)"), ("n", "int", "PCS")], rows))
    if k[2]:
        rows = [{"when": _when(t["facts"].get("late")), "piece": _piece(t["facts"]), "bar": t.get("barcode") or "",
                 "req": t.get("request_no") or "", "to": _short(t.get("to_name")), "n": float(t["pcs"])} for t in k[2]]
        out.append(("B · VFL transfers", "VFL's requests to send these pieces to another store — still in the store",
                    [("when", "text", "WHEN"), ("piece", "text", PIECE_HEAD), ("bar", "text", "BARCODE"),
                     ("req", "text", "REQUEST"), ("to", "text", "SEND TO"), ("n", "int", "PCS")], rows))
    inc = st.get("incoming") or []
    if inc:
        rows = [{"from": names.get(str(t["from"]), str(t["from"])), "piece": _piece(t["facts"]), "n": float(t["pcs"])}
                for t in sorted(inc, key=lambda t: str(t["from"]))]
        out.append(("D · Coming to you", "our other stores have been asked to send you these (your customers bought "
                    "this design) — check them in when they arrive",
                    [("from", "text", "FROM"), ("piece", "text", PIECE_HEAD), ("n", "int", "PCS")], rows))
    # E · push on the floor: drawn by the version-3 pages (_v3_pages) after the 50 (Manav 18 Dec, approval #27)
    return out


def pages(rec, code, store, names=None, font_px: int = 30):
    """[PIL A4 pages] the store's stock actions, or [] when it has none; one short page saying why when the file is missing."""
    from PIL import Image
    import festive_admin as FADM
    import snapshots_a4 as A4
    W, M = A4.PAGE_W - 2 * A4.PRINT_MARGIN, A4.PRINT_MARGIN
    names = names or {}

    def page(n, of, blocks, sub):
        pg = Image.new("RGB", (A4.PAGE_W, A4.PAGE_H), "white")
        head = A4._heading(W, f"{store} — your stock actions" + (f" ({n}/{of})" if of > 1 else ""), sub)
        pg.paste(head, (M, M))
        y = M + head.height + 26
        for b in blocks:
            pg.paste(b, (M, y))
            y += b.height + 30
        return pg

    if isinstance(rec, Exception) or not rec:
        return [page(1, 1, [A4._caption(W, "Stock actions", f"could not be read today ({type(rec).__name__ if rec else 'empty'})")], "")]
    st = (rec.get("stores") or {}).get(str(code))
    if not st:
        return []
    if "queue" in st:                                      # ★ 17 Dec 15:10 record: one daily page (+ Monday order)
        return _v3_pages(rec, st, store, names, page, W, font_px)
    asof = pd.Timestamp(st.get("as_of") or rec.get("day"))
    open_ = st.get("open") or {}
    today = sum(float(t["pcs"]) for t in st.get("batch") or [])
    sub = (f"stock as of the {asof:%d %b} close · today's list {int(today):,} pcs · open: "
           + " · ".join(f"{k} {int(open_.get(k, 0)):,}" for k in ("return to VFL", "our transfer", "VFL transfer")))
    secs = sections(st, names)
    if not secs:
        return []
    room = A4.PAGE_H - 2 * M - 260
    blocks, pages_ = [], []
    used = 0

    def flush():
        nonlocal blocks, used
        if blocks:
            pages_.append(blocks)
        blocks, used = [], 0

    for title, note, spec, rows in secs:
        cap = A4._caption(W, title, note)
        one = FADM.table_image(rows[:1], spec, W, font_px=font_px, spread_numbers=True)
        two = FADM.table_image(rows[:2], spec, W, font_px=font_px, spread_numbers=True) if len(rows) > 1 else one
        row_h = max(two.height - one.height, 1)
        head_h = one.height - (row_h if len(rows) > 1 else one.height // 2)
        i = 0
        while i < len(rows):
            need_cap = i == 0
            avail = room - used - (cap.height + 8 if need_cap else 0) - head_h - 30
            n = int(avail // row_h) - 1
            if n < 3 and used:                             # not worth starting here: a new page
                flush()
                continue
            n = max(n, 1)
            t = FADM.table_image(rows[i:i + n], spec, W, font_px=font_px, spread_numbers=True)
            b = A4._stack([cap, t], gap=8) if need_cap else t
            if used + b.height > room and used:
                flush()
                continue
            blocks.append(b)
            used += b.height + 30
            i += n
    flush()
    # ★ 17 Dec 2026 (Manav 09:12): the 50 fills in his order, and the page says so
    bt = collections.Counter()
    for t in st.get("batch") or []:
        bt[t["kind"]] += float(t["pcs"])
    parts = " · ".join(f"{lab} {int(bt[k]):,}" for k, lab in ((1, "A returns to VFL"), (3, "C to our stores"), (2, "B VFL transfers")) if bt[k])
    waiting = int(sum(v for k, v in open_.items() if k != "push on the floor") - sum(bt.values()))
    how = A4._caption(W, "Your 50 a day, in this order: 1 VFL returns · 2 moves to our stores · 3 VFL transfers",
                      f"Today {int(sum(bt.values())):,} pcs: {parts or 'nothing'}. When your VFL returns are all sent, the rest of the 50 "
                      "goes to moves to our stores, then VFL transfers. Each night's stock list closes every piece that has left the "
                      f"store, with no ticking; a piece not sent stays on your list. Waiting after today: {max(waiting, 0):,} pcs. "
                      "The push-on-the-floor list is off for now.")
    if pages_:
        pages_[0] = [how] + pages_[0]
    return [page(k + 1, len(pages_), bl, sub) for k, bl in enumerate(pages_)]


# ★ 17 Dec 2026 (Manav 15:10): "we only give them the best, and limited work that they can follow and complete everyday".
# The record carries the store's FULL queue in order (1 VFL returns late-first → 3 dead pieces to our stores → 5 fast
# sellers to our stores, by expected gain → 2 VFL transfers); the manager gets ONE page a day (the top ~30 lines, never a
# second page) and, in the Monday pack, ONE "order these from VFL" page (top 20 by expected gain). The rest waits and rolls
# in as pieces leave; each page says how many are left. Full lists stay in the back office (VFL 15).
DAILY_LINES, ORDER_LINES, COMING_TOP = 50, 20, 5   # his 50 max a day (17 Dec 09:12)
# ★ 19 Dec 2026 — one highlighter band per action, the same family as the pack's yellow "Important Daily" band
# (#FFD84D): light highlighter tints, ink words — each prints as a light grey in black and white, the words full contrast.
BAND = {"ret": (255, 226, 130), "ours": (200, 234, 196), "vfl": (198, 222, 244), "coming": (250, 214, 190),
        "push": (226, 214, 240), "pack": (255, 205, 150)}


def band(W, colour, title, what=""):
    """A block heading: a highlighter band with the action and its pieces, the one line of what to do under it."""
    from PIL import Image, ImageDraw
    import snapshots_a4 as A4
    _, b = A4._ft(32)
    a, d = b.getmetrics()
    bar = Image.new("RGB", (W, a + d + 24), colour)
    ImageDraw.Draw(bar).text((20, 12), title, font=b, fill=A4.INK)
    return A4._stack([bar, _line(W, what)], gap=6) if what else bar


def _line(W, text):
    import snapshots_a4 as A4
    f, _ = A4._ft(25)
    return A4._text_block(W, [(text, f, A4.INK)], gap=4)


SHARES = (20, 20, 10)                                  # version B: returns · moves to our stores · VFL transfers


def _do(t):
    k, f = t["kind"], t["facts"]
    if k in (3, 5) and f.get("grt_no"):   # ★ 19 Dec 2026 (#51): our-store moves reach the store only once the GRT is raised
        return "Pack for our store", t.get("to_name"), f"GRT raised {pd.Timestamp(f.get('grt_on')):%d %b} ({f['grt_no']}) · pickup coming"
    if k == 1:
        return "Send back to VFL", "VFL", f"{f.get('why') or 'Non-moving'} · {t.get('request_no')} · {_when(f.get('late'))}"
    if k == 3:
        return "Send to our store", t.get("to_name"), f"unsold here {int(f.get('days') or 0)} days · design sells there"
    if k == 4:   # OPTION only (his 09:12: push list off) — shown when the engine's push_fill is on
        return "Push on the floor", "–", f"unsold here {int(f.get('days') or 0)} days · front rail / mannequin / tell the team"
    if k == 5:
        return "Send to our store", t.get("to_name"), f"sells there: {int(float(f.get('b_sold') or 0))} sold in 30 days, none left"
    return "VFL transfer", _place(t.get("to_name")), f"{t.get('request_no')} · {_when(f.get('late'))}"


def _place(name, most=32):
    """A VFL-transfer destination on one line: our own stores by name; another franchisee's store as 'place (owner)',
    so their Jayanagar never reads as ours; cut at `most` characters."""
    n = _short(name).lstrip("*").strip()
    if " - " in n:
        owner, place = n.split(" - ", 1)[0].strip(), n.rsplit(" - ", 1)[-1].strip()
        w = owner.replace("Pvt.Ltd.", "").replace("Pvt. Ltd", "").split()
        owner = " ".join(w[:3] if len(w) > 2 and w[1].lower() in ("of", "&", "and") else w[:2]).rstrip(".")
        n = f"{place} ({owner})"
    n = n.replace("(", " (").replace("  ", " ").strip()
    return n if len(n) <= most else n[: most - 1].rstrip() + "…"


def is_monday_pack(asof):
    """The pack built on a close is read the next morning: the order page goes in the pack that lands on a Monday."""
    if os.environ.get("STOCK_MONDAY", "").strip() in ("1", "0"):
        return os.environ["STOCK_MONDAY"].strip() == "1"
    return (pd.Timestamp(asof) + pd.Timedelta(days=1)).weekday() == 0


def _fits(blocks, room):
    return sum(b.height + 30 for b in blocks) <= room


def _pick(q, mix=None, cap=None):
    """(today, rest) from the store's queue. Moves to our stores = fast sellers first (a store sold the piece 2+ in 30
    days and has none: backtest 55% / 24% sell within 14 days), then dead pieces. A = returns first, then moves, then
    VFL transfers; B = shares of the day (returns 20 · moves 20 · VFL transfers 10), a section short of work gives its
    spare lines to the others; returns stay at the top."""
    cap = cap or DAILY_LINES
    mix = (mix or os.environ.get("STOCK_MIX", "A")).strip().upper()
    groups = [[t for t in q if t["kind"] == 1], [t for t in q if t["kind"] == 5] + [t for t in q if t["kind"] == 3],
              [t for t in q if t["kind"] == 2]]
    if mix == "B":
        take = [min(n, len(g)) for n, g in zip(SHARES, groups)]
        spare = cap - sum(take)
        for i, g in enumerate(groups):
            more = min(spare, len(g) - take[i])
            take[i] += more
            spare -= more
    else:
        take, room = [], cap
        for g in groups:
            take.append(min(room, len(g)))
            room -= take[-1]
    today = [t for g, n in zip(groups, take) for t in g[:n]]
    rest = [t for g, n in zip(groups, take) for t in g[n:]]
    return today, rest


def expired(rec, code=None):
    """★ 23 Dec 2026 (#149/#150): the engine's expired VFL requests still in our stores — the SAME pieces as the
    Monday ho@ 'Expired - re-raise' sheet (stores[code]["expired"] = {pcs, value, requests}). (pcs, value, requests),
    for one store or the whole estate; None when the record has no such field (engine before #150)."""
    if isinstance(rec, Exception) or not rec:
        return None
    sts = rec.get("stores") or {}
    got = [sts.get(str(code))] if code is not None else list(sts.values())
    got = [(x or {}).get("expired") for x in got]
    if all(g is None for g in got):
        return None
    g = [x for x in got if x]
    return (float(sum(float(x.get("pcs") or 0) for x in g)), float(sum(float(x.get("value") or 0) for x in g)),
            int(sum(int(x.get("requests") or 0) for x in g)))


def _v3_pages(rec, st, store, names, page, W, font_px):
    import festive_admin as FADM
    import snapshots_a4 as A4
    asof = pd.Timestamp(st.get("as_of") or rec.get("day"))
    q, inc, na = st.get("queue") or [], st.get("coming") or [], st.get("not_arrived") or []
    room = A4.PAGE_H - 2 * A4.PRINT_MARGIN - 260
    if "today_n" in st:                                  # the engine already chose today's list (its version B shares)
        today_all, rest = q[: int(st["today_n"])], q[int(st["today_n"]):]
    else:                                                # a sample record: choose here
        today_all, rest = _pick(q)

    def pcs(ts, kinds):
        return int(sum(float(t["pcs"]) for t in ts if t["kind"] in kinds))

    # ★ 19 Dec 2026 — Manav: "each kind of action in its OWN BLOCK, so it reads easily and is clearly separated".
    # Layout only: the engine's list for today is unchanged. One block per action — 1 Send back to VFL · 2 Send to our
    # stores · 3 VFL transfers · 4 Coming to you — each under its own highlighter band with the pieces it holds and one
    # line of what to do; numbering restarts at 1 in every block; an empty block says "Nothing today" (it was checked).
    out = []
    if "sansar" in st:   # SANSAR system: VFL returns are the store's own GR list, not part of the 50
        today_all = [t for t in today_all if t["kind"] != 1]
        rest = [t for t in rest if t["kind"] != 1]
    today = today_all
    rest_n = rest
    kinds = {"ret": (1,), "ours": (3, 5), "vfl": (2,), "push": (4,)}   # ours = moves whose GRT is raised (#51/#67)
    grp = {k: [t for t in today if t["kind"] in v] for k, v in kinds.items()}
    how = A4._caption(W, f"Today: {len(today)} lines, {pcs(today, (1, 2, 3, 4, 5)):,} pcs (50 a day at most): "
                         f"GRT moves {pcs(today, (3, 5))} pcs · "
                         + (f"VFL returns {pcs(today, (1,))} pcs · " if "sansar" not in st else "") +
                         f"VFL transfers {pcs(today, (2,))} pcs"
                         + (f" · Push on the floor {pcs(today, (4,))} pcs" if grp["push"] else ""),
                      f"Waiting after today's list: GRT moves {pcs(rest_n, (3, 5))} pcs · "
                      + (f"VFL returns {pcs(rest_n, (1,))} pcs · " if "sansar" not in st else "") +
                      f"VFL transfers {pcs(rest_n, (2,))} pcs; they come onto this page as "
                      "today's go. Each night's stock list closes every piece that has left the store, with no ticking; "
                      "a piece not sent stays on the list.")
    lead = [how]
    if na:
        lead.append(A4._caption(W, f"Not arrived: {int(sum(float(m['pcs']) for m in na)):,} pcs sent to you over 7 days ago",
                                "check the goods inward; if they are not in the store, tell the office"))
    if q or inc or na:   # ★ 23 Dec 2026 (#152, Manav): expired requests are dropped silently — no line about them
        out.append((lead, "today's list"))

    def rows_of(ts, with_to=True):
        r = []
        for i, t in enumerate(ts, 1):
            _, to, why = _do(t)
            f = t["facts"]
            grt = (f"{f['grt_no']} · {pd.Timestamp(f.get('grt_on')):%d %b}" if f.get("grt_on") else str(f["grt_no"])) \
                if f.get("grt_no") else "–"
            r.append({"i": i, "piece": _piece(f), "bar": t.get("barcode") or "", "to": to, "why": why, "grt": grt,
                      "n": float(t["pcs"])})
        return r

    P_, B_, N_ = ("piece", "text", PIECE_HEAD), ("bar", "text", "BARCODE"), ("n", "int", "PCS")
    I_, TO_, WHY_ = ("i", "int", "#"), ("to", "text", "SEND TO"), ("why", "text", "WHY")
    # ★ 19 Dec 2026 21:40 — Manav: the GRT-raised moves FIRST (#67), then VFL returns (at least 10 a day, #68), then
    # VFL transfers, Coming to you, Push on the floor.
    # ★ 24 Dec 2026 (#192 + #193, Manav): from the 25 Dec pack a store raises its own VFL returns in SANSAR — "Raise a GR in
    # SANSAR", then "Pack for VFL — accepted". A record WITHOUT the "sansar" key keeps the old "Send back to VFL" block:
    # its kind-1 returns must never drop off the page unseen.
    resting = ""
    if "sansar" in st:
        S_ = [I_, P_, B_, ("days", "rtext", "DAYS IN STORE"), N_, WHY_]
        wait = int(st.get("sansar_wait") or 0)
        # ★ 26 Dec 2026 (Merch, #211 fresh 50 a day): pieces listed before rest unless VFL accepts them, and
        # are in neither today's list nor the waiting count. We cannot see which of them a store really raised.
        # ★ 2 Jan 2027 (Merch #308): they no longer come back after 10 days; at 21 days they go on Arun's back-office list.
        rested = int((st.get("track") or {}).get("raised_wait") or 0)
        if rested:
            resting = (f"Listed earlier, not yet accepted by VFL: {rested:,} pcs. They stay off this list; after 21 days "
                       "the back office follows up.")
        vfl_back = [("Raise a GR in SANSAR", BAND["ret"], st.get("sansar") or [], S_,
                     "Raise a GR in SANSAR for these today (50 pieces a day at most, defective first). Once VFL accepts it, the "
                     "piece moves to 'Pack for VFL' below." + (f" Waiting for the next days: {wait:,} pcs." if wait else "")),
                    ("Pack for VFL — accepted", BAND["pack"], st.get("sansar_pack") or [], S_,
                     "VFL accepted these GRs. Pack them for pickup before the due date. A piece drops off once it has gone back.")]
    else:
        vfl_back = [("Send back to VFL", BAND["ret"], grp["ret"], [I_, P_, B_, WHY_, N_],
                     "Pack these for VFL against the request shown, oldest due first; at least 10 a day while returns are open.")]
    blocks = [("Pack for our stores — GRT raised", BAND["ours"], grp["ours"],
               [I_, P_, B_, TO_, ("grt", "text", "GRT"), N_], "The back office has raised these GRTs. Pack them for pickup."),
              *vfl_back,
              ("VFL transfers", BAND["vfl"], grp["vfl"], [I_, P_, B_, TO_, WHY_, N_],
               "VFL asked for these to go to the store named; send against the request shown.")]
    if grp["push"]:
        blocks.append(("Push on the floor (today's list)", BAND["push"], grp["push"], [I_, P_, B_, WHY_, N_],
                       "Put these where customers see them first."))
    for title, col, ts, spec, what in blocks:
        n = int(sum(float(t.get("pcs", t.get("n", 0))) for t in ts))
        head = band(W, col, f"{title} — {n:,} pcs", what if ts else "")   # an empty block: just "Nothing today"
        note = [_line(W, resting)] if resting and title.startswith("Raise a GR") else []
        if note and ts:
            head = A4._stack([head, *note], gap=4)
        if not ts:
            empty = "Nothing today"
            if title.startswith("Pack for our stores"):
                empty = "Nothing today. Moves to our stores come here once the back office raises the GRT."
            out.append(([A4._stack([head, _line(W, empty), *note], gap=8)], title))
            continue
        rows = [dict(r, i=i) for i, r in enumerate(ts, 1)] if title.startswith(("Raise a GR", "Pack for VFL")) else rows_of(ts)
        out.append(("flow", head, spec, rows, title, band(W, col, f"{title} (continued)", "")))
    ctitle = f"Coming to you — {int(sum(float(t['pcs']) for t in inc)):,} pcs"
    if inc:
        top = [{"i": i, "from": names.get(str(t["from"]), str(t["from"])), "piece": _piece(t["facts"]),
                "why": (f"GRT raised ({t['facts']['grt_no']}) · " if t["facts"].get("grt_no") else "") +
                       f"you sold {int(float(t['facts'].get('b_sold') or 0))} in 30 days", "n": float(t["pcs"])}
               for i, t in enumerate(inc[:COMING_TOP], 1)]
        what = "Check them in and put them out first" + (f"; the {len(top)} worth most below." if len(inc) > len(top) else ".")
        out.append(("flow", band(W, BAND["coming"], ctitle, what), [I_, ("from", "text", "FROM"), P_, WHY_, N_], top,
                    "Coming to you", band(W, BAND["coming"], "Coming to you (continued)", "")))
    elif q or na:
        out.append(([A4._stack([band(W, BAND["coming"], ctitle, "Pieces our stores are sending you."),
                                _line(W, "Nothing today")], gap=8)], "Coming to you"))
    ref = st.get("refill") or []
    # ★ 21 Dec 2026 (Merch): Monday is decided from the FILE's day (the run's own date), or the file's own
    # "monday_order" flag when Merch writes one — never a store's stock date, which trails on Mondays (Sunday closes
    # settle at 11:30), so the 21 Dec packs left the order page out for every store.
    monday = rec.get("monday_order") if isinstance(rec.get("monday_order"), bool) else \
        is_monday_pack(rec.get("day") or asof)
    if ref and monday:
        n_ord = int(st.get("order_lines") or ORDER_LINES)  # ★ 18 Dec (Manav #35): Grand + Jayanagar trial 60 lines, others 20
        top, rest = ref[:n_ord], ref[n_ord:]
        rows = [{"design": r["design"], "colour": (str(r.get("colour") or "").split("-", 1)[-1].strip().title() or "–"),
                 "size": r.get("size") or "–", "qty": float(r["qty"]), "sold": float(r["sold30"]),
                 "coming": float(r.get("coming") or 0), "oh": float(r.get("design_onhand") or 0)} for r in top]
        cap = A4._caption(W, f"Order these from VFL this week: {len(top)} lines, {int(sum(r['qty'] for r in top)):,} pcs, "
                             "the pieces worth most first",
                          "Pieces you sold 2+ of in 30 days, have none left, and no store in your city can spare. Sold 3+: order "
                          "what you sold (at most 4), less what is already coming from our stores · sold 2: order 1. Other sizes on hand = this "
                          "design in its other sizes; you have none in this size. Raise as a VFL request or order the exact piece. Waiting for next "
                          f"Monday: {len(rest):,} lines, {int(sum(float(r['qty']) for r in rest)):,} pcs.")
        spec = [("design", "text", "DESIGN"), ("colour", "text", "COLOUR"), ("size", "text", "SIZE"),
                ("sold", "int", "SOLD (30 DAYS)"), ("coming", "int", "COMING FROM OUR STORES"),
                ("qty", "int", "ORDER (PCS)"), ("oh", "int", "OTHER SIZES ON HAND")]
        out.append(("flow", cap, spec, rows, "Monday order from VFL"))
    # ★ 18 Dec 2026 (Manav, approval #27 "go with b"): PUSH ON THE FLOOR back on, every store, as its own section AFTER
    # the daily 50 (the 50 untouched): up to 20 of the store's highest-value dead pieces (120+ days, unsold since arrival,
    # no home elsewhere, no VFL request) — the engine's kind 4. A piece that sells drops off the next night. Pieces only,
    # no rupees on a manager's page (11 Dec).
    push = st.get("push") or []
    if push:
        prow = []
        for i, t in enumerate(sorted(push, key=lambda t: t.get("list_rank") or 0)[:20], 1):
            f = t.get("facts") or {}
            prow.append({"i": i, "piece": _piece(f), "bar": t.get("barcode") or "", "days": int(f.get("days") or 0),
                         "n": float(t["pcs"]), "do": "Mannequin or window" if i <= 5 else ("Front rack" if i <= 12 else "Brief the team")})
        pcap = band(W, BAND["push"], f"Push on the floor — {int(sum(r['n'] for r in prow)):,} pcs",
                    "Not part of today's 50: your oldest unsold pieces worth most (120+ days, no better home). Put them "
                    "where customers see them first; a piece that sells drops off the next night.")
        out.append(("flow", pcap, [("i", "int", "#"), ("piece", "text", PIECE_HEAD), ("bar", "text", "BARCODE"),
                                   ("days", "int", "DAYS IN STORE"), ("n", "int", "PCS"), ("do", "text", "WHERE")],
                    prow, "Push on the floor", band(W, BAND["push"], "Push on the floor (continued)", "")))
    return _flow(out, page, W, font_px, room, asof)


MIN_FLOW_ROWS = 5


def _flow(parts, page, W, font_px, room, asof):
    """★ 18 Dec 2026 (Manav: 'if a store has less things we can just flow the 2 tables one by one, this way it saves
    space'): sections FLOW — a later section starts right under the one before on the SAME page when its title, header
    and at least MIN_FLOW_ROWS rows fit, with a gap between; a table that does not fit whole continues on the next page
    with its header repeated. Nothing is shrunk or cut (report law 6)."""
    from PIL import Image
    import festive_admin as FADM
    import snapshots_a4 as A4
    GAP = 30
    pages_, cur, used, subs = [], [], 0, []

    def put(b):
        nonlocal used
        cur.append(b)
        used += b.height + GAP

    def flush():
        nonlocal cur, used, subs
        if cur:
            pages_.append((cur, subs))
        cur, used, subs = [], 0, []

    for part in parts:
        if part[0] != "flow":                               # a fixed block list (the daily page) — always fits one page
            blocks, sub = part
            if cur and used + sum(b.height + GAP for b in blocks) > room:
                flush()
            for b in blocks:
                put(b)
            subs.append(sub)
            continue
        _, cap, spec, rows, label = part[:5]
        cont = part[5] if len(part) > 5 else A4._caption(W, f"{label} (continued)", "")
        if cur and not str(label).startswith("Raise a GR"):   # ★ 19 Dec 2026: a block that fits a page whole is never broken — it starts on the next page instead (SANSAR list: starts under, rows split)
            whole = cap.height + 8 + FADM.table_image(rows, spec, W, font_px=font_px, spread_numbers=True).height + GAP
            if whole <= room and used + 40 + GAP + whole > room:
                flush()
        i, first = 0, True
        while i < len(rows):
            title = cap if first else cont
            spacer = Image.new("RGB", (W, 40), "white") if cur else None
            head_room = room - used - (spacer.height + GAP if spacer else 0) - title.height - 8 - GAP
            n = len(rows) - i
            tbl = None
            while n >= 1:
                t = FADM.table_image(rows[i:i + n], spec, W, font_px=font_px, spread_numbers=True)
                if t.height <= head_room:
                    tbl = t
                    break
                n -= 1
            if tbl is None or (n < min(MIN_FLOW_ROWS, len(rows) - i) and cur):
                if not cur:
                    raise RuntimeError("a section's first rows do not fit an empty page")
                flush()
                continue
            if spacer:
                put(spacer)
            put(A4._stack([title, tbl], gap=8))
            if label not in subs:
                subs.append(label)
            i += n
            first = False
            if i < len(rows):
                flush()
    flush()
    return [page(k + 1, len(pages_), bl, " · ".join(sb) + f" · stock as of the {asof:%d %b} close")
            for k, (bl, sb) in enumerate(pages_)]
