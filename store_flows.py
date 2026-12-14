"""Online orders (Browntape) and stock out (GRT) — two small tables at the end of each store's manager pack, under
the Google reviews (Manav, 11 Dec 2026: "i want both of these things to be part of the SM report that goes out to
stores everyday … as 2 more tables below the google reviews").

★ THE SOURCES are three files every store's agent writes each night into its DAILY REPORT folder, each one the
financial year so far (so only each store's NEWEST file is read — grt.newest_files):
  · <code>_<PR>_GRT_Advice_FY_…csv     one row per item on a "goods return advice". BrownTape=Yes rows are the
                                       online orders VFL assigns to the store (Remarks "Manyavar-PROD-BT-…").
                                       An order (AdviceNo) is PACKED when every item's PacketQty or TransferredQty
                                       reaches its OrderQty. The POS never records a rejection made in the Browntape
                                       panel, so "still open" = assigned and not packed — never called a rejection.
  · <code>_<PR>_GoodsReturn_FY_…csv    one row per GRT (the GST invoice back to VFL): date, GST doc no, pieces,
                                       value incl. GST — the GRT tab's source.
  · <code>_<PR>_GRT_EInvoice_FY_…csv   the same GRTs as e-invoice lines; SHIPPING_* says where the goods went. Blank
                                       ship-to = to VFL itself (the buyer). Joined on the GST doc no.; checked
                                       11 Dec 2026: 8,831 of 8,831 GRTs this year matched.

★ The advice file is NOT used for transfers: most GRTs are raised without an advice and advices never close.
★ Read-only, the store-intake@ service account (tailoring.creds_path), once per run for every store.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re

import pandas as pd

KINDS = ("GRT_Advice_FY", "GoodsReturn_FY", "GRT_EInvoice_FY", "Stock_Items")
# ★ 14 Dec 2026: Stock_Items (the till's item-by-item stock, agent 0.6.2 pilot → every store with 0.5.7) tells whether a
# past-due transfer / return item is still in the store. Stores without the file show "–" for that, never a guess.
DEST_ORDER = ("To VFL", "To our stores", "To other franchisees", "Destination not known")


def _date(s):
    s = str(s or "").strip().split(" ")[0]
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def _num(x) -> float:
    try:
        return float(str(x).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def _dest(name: str) -> str:
    n = (name or "").strip()
    if not n or n.lower().startswith("vedant fashions"):
        return "To VFL"
    if n.lower().startswith("peanuts"):
        return "To our stores"
    return "To other franchisees"


def _short(name: str) -> str:
    n = (name or "").strip()
    for p in ("Peanuts Retail Pvt. Ltd. - ", "Peanuts Retail Pvt Ltd - "):
        if n.startswith(p):
            return n[len(p):]
    return n


def parse(texts: dict) -> dict:
    """{kind: {code: csv text}} → {"orders": per-order frame, "grt": per-GRT frame with destination}."""
    rows = []
    for code, text in texts.get("GRT_Advice_FY", {}).items():
        for r in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
            no = (r.get("AdviceNo") or "").strip()
            bt = (r.get("BrownTape") or "").strip().lower() == "yes"
            # ★ 11 Dec 2026 (Manav: "there is a srtf also … table data … same format as browntape … for the store to
            # store transfers"): STFGR/… advices = VFL asking the store to send stock to another store (ours or another
            # franchisee's), each with its own due date (~7 days). NONGR / DEFGR (returns to VFL) are not shown.
            kind = "bt" if bt else ("stf" if no.upper().startswith("STF") else None)
            d = _date(r.get("AdviceDate"))
            if kind is None or d is None:
                continue
            q = _num(r.get("OrderQty"))
            rows.append({"kind": kind, "code": code, "order": no, "date": d, "due": _date(r.get("DueDate")),
                         "packed": _num(r.get("PacketQty")) >= q or _num(r.get("TransferredQty")) >= q,
                         "pcs": q, "value": q * _num(r.get("RSP")),          # value at MRP (RSP), for the back office
                         # ★ the NOT-packed part only: a big request mostly packed must not count whole (Malda, 11 Dec)
                         "open_value": max(q - max(_num(r.get("PacketQty")), _num(r.get("TransferredQty"))), 0) * _num(r.get("RSP")),
                         "open_pcs": max(q - max(_num(r.get("PacketQty")), _num(r.get("TransferredQty"))), 0),
                         # for the follow-up list: where it goes, and the number the store / Browntape panel knows it by
                         "to": _short((r.get("Destination") or "").strip()),
                         "ref": (re.search(r"IN-\d+", r.get("Remarks") or "").group(0)
                                 if kind == "bt" and re.search(r"IN-\d+", r.get("Remarks") or "") else no)})
    cols = ["kind", "code", "order", "date", "due", "packed", "pcs", "value", "open_value", "open_pcs", "to", "ref"]
    it = pd.DataFrame(rows, columns=cols)
    orders = (it.groupby(["kind", "code", "order"], as_index=False).agg(date=("date", "min"), due=("due", "min"),
                                                                       packed=("packed", "all"), pcs=("pcs", "sum"),
                                                                       value=("value", "sum"),
                                                                       open_value=("open_value", "sum"),
                                                                       open_pcs=("open_pcs", "sum"), to=("to", "first"),
                                                                       ref=("ref", "first"))[cols]
              if not it.empty else pd.DataFrame(columns=cols))

    ship = {}
    for code, text in texts.get("GRT_EInvoice_FY", {}).items():
        for r in csv.DictReader(io.StringIO(text.lstrip("﻿"))):
            doc = (r.get("DOCUMENT_NUMBER") or "").strip()
            if doc and (code, doc) not in ship:
                ship[(code, doc)] = (r.get("SHIPPING_LEGAL_NAME") or "").strip()
    g = []
    for code, text in texts.get("GoodsReturn_FY", {}).items():
        for r in csv.DictReader(io.StringIO(text.lstrip("﻿"))):
            d, doc = _date(r.get("DocDate")), (r.get("GSTDOCno") or "").strip()
            if d is None or not doc:
                continue
            to = ship.get((code, doc))
            g.append({"code": code, "doc": doc, "date": d, "pcs": _num(r.get("ReturnQty")),
                      "value": _num(r.get("GrossAmt")),
                      "dest": "Destination not known" if to is None else _dest(to), "to": _short(to or "")})
    grt = pd.DataFrame(g, columns=["code", "doc", "date", "pcs", "value", "dest", "to"]).drop_duplicates(["code", "doc"])
    return {"orders": orders, "grt": grt, **open_lines(texts)}


def open_lines(texts: dict) -> dict:
    """★ 14 Dec 2026 (Manav: "build 1 tonight" — overdue returns): every NOT-packed item line of a store transfer (STF)
    or a RETURN TO VFL (NONGR = non-moving stock, DEFGR = defective; until now left out of this report), with its barcode,
    and each store's stock by barcode from Stock_Items where the store sends it.
      lines: kind stf|ret, code, order, date, due, barcode, item, pcs (open), rsp
      stock: {code: {barcode: qty}} — only stores whose Stock_Items file was found"""
    rows = []
    for code, text in texts.get("GRT_Advice_FY", {}).items():
        for r in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
            no = (r.get("AdviceNo") or "").strip()
            if (r.get("BrownTape") or "").strip().lower() == "yes":
                continue
            kind = "stf" if no.upper().startswith("STF") else ("ret" if no.upper().startswith(("NONGR", "DEFGR")) else None)
            d = _date(r.get("AdviceDate"))
            if kind is None or d is None:
                continue
            q = _num(r.get("OrderQty"))
            left = max(q - max(_num(r.get("PacketQty")), _num(r.get("TransferredQty"))), 0)
            if left <= 0:
                continue
            due = _date(r.get("DueDate")) or d + dt.timedelta(days=7 if kind == "stf" else 30)
            rows.append({"kind": kind, "code": code, "order": no, "date": d, "due": due,
                         "why": ("Defective" if no.upper().startswith("DEFGR") else "Non-moving") if kind == "ret" else "",
                         "barcode": (r.get("Barcode") or "").strip(), "item": (r.get("ItemName") or "").strip(),
                         "pcs": left, "rsp": _num(r.get("RSP"))})
    lines = pd.DataFrame(rows, columns=["kind", "code", "order", "date", "due", "why", "barcode", "item", "pcs", "rsp"])
    stock = {}
    for code, text in texts.get("Stock_Items", {}).items():
        st = {}
        for r in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
            b = (r.get("Barcode") or "").strip()
            if b:
                st[b] = st.get(b, 0) + _num(r.get("Qty"))
        if st:
            stock[code] = st
    return {"lines": lines, "stock": stock}


def fetch(kinds=KINDS) -> dict:
    """{kind: {code: csv text}} — every store's NEWEST file of each kind, from the shared drives. Only files written in
    the last 4 days are listed (listing every nightly copy ever kept took ~2 minutes, 11 Dec 2026) and they are
    downloaded 8 at a time, one Drive client per thread (~75 files one after another took ~110 s)."""
    import re
    import threading
    from concurrent.futures import ThreadPoolExecutor
    import tailoring as TLR
    svc = TLR.drive(TLR.creds_path())
    since = (dt.datetime.utcnow() - dt.timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%S")
    found = {}
    for kind in kinds:
        newest, tok = {}, None
        while True:
            r = svc.files().list(q=f"name contains '{kind}_' and modifiedTime > '{since}' and trashed = false",
                                 corpora="allDrives", includeItemsFromAllDrives=True, supportsAllDrives=True,
                                 pageSize=1000, pageToken=tok, fields="nextPageToken, files(id,name,modifiedTime)").execute()
            for f in r.get("files", []):
                # FY files end "_to_<date>.csv"; the day's stock file is just "<code>_<fc>_Stock_Items_<date>.csv"
                m = re.match(rf"^(\d+)_.*{kind}_(?:.*_to_)?(\d{{2}}-\d{{2}}-\d{{4}})\.csv$", f["name"])
                if not m:
                    continue
                code, upto = int(m.group(1)), dt.datetime.strptime(m.group(2), "%d-%m-%Y").date()
                if code not in newest or (upto, f["modifiedTime"]) > newest[code][:2]:
                    newest[code] = (upto, f["modifiedTime"], f["id"])
            tok = r.get("nextPageToken")
            if not tok:
                break
        found[kind] = newest
    local = threading.local()

    def get(fid):
        if not hasattr(local, "svc"):
            local.svc = TLR.drive(TLR.creds_path())
        return local.svc.files().get_media(fileId=fid, supportsAllDrives=True).execute().decode("utf-8-sig", "replace")

    jobs = [(kind, c, v[2]) for kind, d in found.items() for c, v in d.items()]
    with ThreadPoolExecutor(max_workers=8) as ex:
        got = list(ex.map(lambda j: get(j[2]), jobs))
    out = {k: {} for k in kinds}
    for (kind, c, _), text in zip(jobs, got):
        out[kind][c] = text
    return out


def inputs():
    """Every store's newest three files, read once per run. Raises when the shared drives cannot be read."""
    return parse(fetch(KINDS))


def _windows(asof: dt.date):
    fy = dt.date(asof.year if asof.month >= 4 else asof.year - 1, 4, 1)
    return [("DAY", asof, asof, f"DAY · {asof:%d %b}"),
            ("MTD", asof.replace(day=1), asof, f"MTD · {asof.replace(day=1):%d %b}–{asof:%d %b}"),
            ("YTD", fy, asof, f"YTD · {fy:%d %b}–{asof:%d %b}")]


def order_rows(inp: dict, code: int, asof, kind: str = "bt", with_value: bool = False):
    """Browntape orders (kind "bt") or store transfer requests ("stf") raised in each window and where they stand now.
    ★ 11 Dec 2026 (Manav): the POS has no rejection, so not-packed is split by time — still inside its limit = OPEN,
    past it = NOT PACKED (for Browntape "likely rejected"). Limit: Browntape 2 days from assignment; a transfer its
    own due date (VFL gives ~7 days; date + 7 when the file has none). [] = none this year."""
    asof = pd.Timestamp(asof).date()
    o = inp["orders"]
    o = o[(o["kind"] == kind) & (o["code"] == code) & (o["date"] <= asof)]
    if o.empty:
        return []
    if kind == "bt":
        limit = o["date"].map(lambda d: d + dt.timedelta(days=2))
    else:
        limit = [du if isinstance(du, dt.date) and pd.notna(du) else d + dt.timedelta(days=7) for d, du in zip(o["date"], o["due"])]
    o = o.assign(late=[(not p) and asof > l for p, l in zip(o["packed"], limit)])
    if with_value:
        return o
    out = []
    for k, a, b, label in _windows(asof):
        w = o[(o["date"] >= a) & (o["date"] <= b)]
        n, p = len(w), int(w["packed"].sum())
        late = int(w["late"].sum())
        out.append({"p": label, "n": n, "pk": p, "pct": (p / n * 100) if n else None,
                    "op": n - p - late, "old": late})
    return out


def grt_rows(inp: dict, code: int, asof) -> tuple[list[dict], dict]:
    """GRTs by where the goods went: pieces and value (incl. GST) for the day, month and year; + the total row."""
    asof = pd.Timestamp(asof).date()
    g = inp["grt"]
    g = g[(g["code"] == code) & (g["date"] <= asof)]
    wins = _windows(asof)
    rows = []
    for dest in DEST_ORDER:
        d = g[g["dest"] == dest]
        if d.empty and dest == "Destination not known":
            continue
        r = {"d": dest}
        for k, a, b, _ in wins:
            w = d[(d["date"] >= a) & (d["date"] <= b)]
            r[k + "q"], r[k + "v"] = (int(w["pcs"].sum()) if len(w) else None), (float(w["value"].sum()) if len(w) else None)
        rows.append(r)
    tot = {"d": "TOTAL"}
    for k, a, b, _ in wins:
        w = g[(g["date"] >= a) & (g["date"] <= b)]
        tot[k + "q"], tot[k + "v"] = int(w["pcs"].sum()), float(w["value"].sum())
    # each destination's share of the pieces (★ 11 Dec 2026: the manager pack shows pieces and shares, no rupees)
    for k, _, _, _ in wins:
        for r in rows:
            r[k + "p"] = (r[k + "q"] / tot[k + "q"] * 100) if r[k + "q"] and tot[k + "q"] else None
        tot[k + "p"] = 100.0 if tot[k + "q"] else None
    return rows, tot


def top_destinations(inp: dict, code: int, asof, n: int = 3) -> list[tuple[str, float]]:
    """This month's biggest destinations other than VFL, by pieces (★ 11 Dec 2026: no rupees in the manager pack)."""
    asof = pd.Timestamp(asof).date()
    g = inp["grt"]
    g = g[(g["code"] == code) & (g["date"] >= asof.replace(day=1)) & (g["date"] <= asof) & (g["dest"] != "To VFL")
          & (g["to"] != "")]
    if g.empty:
        return []
    s = g.groupby("to")["pcs"].sum().sort_values(ascending=False, kind="stable").head(n)
    return list(s.items())


def blocks(inp, code, asof, width: int, font_px: int = 30):
    """[PIL] the captioned tables for one store: online orders, store transfers, stock out."""
    import festive_admin as FADM
    import snapshots_a4 as A4
    out = []
    o = order_rows(inp, code, asof, "bt")
    if o:
        spec = [("p", "text", "PERIOD"), ("n", "int", "ORDERS"), ("pk", "int", "PACKED"), ("pct", "pct", "PACKED %"),
                ("op", "int", "OPEN (2 DAYS OR LESS)"), ("old", "int", "NOT PACKED AFTER 2 DAYS (LIKELY REJECTED)")]
        t = FADM.table_image(o, spec, width, font_px=font_px, spread_numbers=True)
        cap = A4._caption(width, "Online orders (Browntape)",
                          "orders VFL assigned to the store, by the day assigned, and whether the POS shows them packed · "
                          "the POS does not record a rejection, so an order still not packed 2 days after assignment is "
                          "counted as likely rejected")
        out.append(A4._stack([cap, t], gap=8))
    else:
        out.append(A4._caption(width, "Online orders (Browntape)", "no Browntape orders assigned to this store this year"))
    o = order_rows(inp, code, asof, "stf")
    if o:
        spec = [("p", "text", "PERIOD"), ("n", "int", "REQUESTS"), ("pk", "int", "PACKED"), ("pct", "pct", "PACKED %"),
                ("op", "int", "OPEN (BEFORE DUE DATE)"), ("old", "int", "NOT PACKED AFTER DUE DATE")]
        t = FADM.table_image(o, spec, width, font_px=font_px, spread_numbers=True)
        cap = A4._caption(width, "Store transfers (STF)",
                          "VFL's requests to send stock to another store (ours or another franchisee's), by the day "
                          "raised · packed = every item on the request packed · each request carries its own due date")
        out.append(A4._stack([cap, t], gap=8))
    else:
        out.append(A4._caption(width, "Store transfers (STF)", "no store transfer requests for this store this year"))
    rows, tot = grt_rows(inp, code, asof)
    # ★ 11 Dec 2026 (Manav: "we dont want any ruppee figures, this is just for the managers to understand pending etc
    # … only quantities and percentages"): pieces, and each destination's share of them
    spec = [("d", "text", "WHERE IT WENT"), ("DAYq", "int", "DAY PCS"), ("MTDq", "int", "MTD PCS"), ("MTDp", "pct", "MTD SHARE %"),
            ("YTDq", "int", "YTD PCS"), ("YTDp", "pct", "YTD SHARE %")]
    if tot["YTDq"]:
        t = FADM.table_image(rows, spec, width, font_px=font_px, total_row=tot, spread_numbers=True)
        top = top_destinations(inp, code, asof)
        sub = "GRTs by where the goods were shipped, in pieces · share = of the pieces sent in that period · a blank = none"
        if top:
            sub += " · this month most to " + ", ".join(f"{n} ({int(v):,} pcs)" for n, v in top)
        out.append(A4._stack([A4._caption(width, "Stock out — GRTs", sub), t], gap=8))
    else:
        out.append(A4._caption(width, "Stock out — GRTs", "no GRTs this year"))
    return out
