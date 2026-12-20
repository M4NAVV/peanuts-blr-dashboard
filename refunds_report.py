"""Head office's daily refunds & cancellations PDF (T80, Manav #94, 20 Dec 2026).

Every refund or cancellation at an alterations counter is a CREDIT NOTE (own series, PRGKR/26-27/0001…), made only with
head office's OK — the cashier types the approver and the reason. The nightly job (Ops) writes refunds_<day>.json to
Drive "Data platform checks": {day, stores: {"107": [{credit_no, bill_no, amount (money given back), value (GST value
reversed), reason, approver, cashier, at, cancel}]}} — no customer names, no mobiles. This draws one A4 PDF from it; the
sender mails it to ho@ and sends it on WhatsApp to head office. A day with none still gets a page that says so.
"""
from __future__ import annotations

import pandas as pd

import stock_actions_pages as SAP


def load():
    return SAP.load("refunds_")


def inr(v):
    import afternoon_sale as AS
    return AS.inr(v)


MODES = {"cash": "Cash", "upi": "UPI", "card": "Card"}


def _ist_hhmm(at):
    """'2026-12-20 18:15' (Ops' file: already IST, no zone) or an ISO time with a zone → '18:15' IST. Bad → ''."""
    if not at:
        return ""
    try:
        t = pd.Timestamp(at)
    except (ValueError, TypeError):
        return ""
    return f"{(t.tz_localize('Asia/Kolkata') if t.tzinfo is None else t.tz_convert('Asia/Kolkata')):%H:%M}"


def rows(rec, names=None):
    names = names or {}
    out = []
    for code, lst in sorted((rec.get("stores") or {}).items(), key=lambda kv: str(names.get(kv[0], kv[0]))):
        for r in sorted(lst or [], key=lambda r: str(r.get("at") or "")):
            out.append({"STORE": names.get(code, code), "CN": r.get("credit_no") or "", "INV": r.get("bill_no") or "",
                        "KIND": "Cancelled" if r.get("cancel") else "Part refund",
                        "BACK": float(r.get("amount") or 0), "VALUE": float(r.get("value") or 0),
                        "WHY": (r.get("reason") or "").strip() or "—", "APPR": (r.get("approver") or "").strip() or "—",
                        "BY": (r.get("cashier") or "").strip() or "—",
                        # #96 (Manav 20 Dec): how the money went back — only when some did (a ₹0 cancel has none)
                        "MODE": MODES.get(str(r.get("mode") or "").lower(), "—") if float(r.get("amount") or 0) else "—",
                        "AT": _ist_hhmm(r.get("at"))})
    return out


def build_pdf(rec, names=None):
    """→ (file name, PDF bytes). rec may be an Exception (the page says it could not be read)."""
    from PIL import Image
    import festive_admin as FADM
    import snapshots_a4 as A4
    W, M = A4.PAGE_W - 2 * A4.PRINT_MARGIN, A4.PRINT_MARGIN
    if isinstance(rec, Exception) or not rec:
        day = pd.Timestamp.now(tz="Asia/Kolkata").normalize() - pd.Timedelta(days=1)
        blocks = [A4._caption(W, "Refunds and cancellations", f"could not be read today ({type(rec).__name__ if rec else 'empty'})")]
        rs = []
    else:
        day = pd.Timestamp(rec.get("day"))
        rs = rows(rec, names)
        if not rs:
            blocks = [A4._caption(W, "No refunds or cancellations", "no credit note was made at any alterations counter on this day.")]
        else:
            n_c = sum(r["KIND"] == "Cancelled" for r in rs)
            back, val = sum(r["BACK"] for r in rs), sum(r["VALUE"] for r in rs)
            summ = A4._caption(W, f"{len(rs)} credit note{'s' if len(rs) != 1 else ''} · {inr(back)} given back",
                               f"{n_c} invoice{'s' if n_c != 1 else ''} cancelled · {len(rs) - n_c} part refund"
                               f"{'s' if len(rs) - n_c != 1 else ''} · GST value reversed {inr(val)}"
                               + "".join(f" · {m} {inr(sum(r['BACK'] for r in rs if r['MODE'] == m))}"
                                         for m in MODES.values() if any(r["MODE"] == m and r["BACK"] for r in rs)))
            show = [dict(r, BACK=inr(r["BACK"]), VALUE=inr(r["VALUE"])) for r in rs]
            show.append({"STORE": "", "CN": "OVERALL TOTAL", "INV": "", "KIND": "", "BACK": inr(back),
                         "VALUE": inr(val), "WHY": "", "APPR": "", "BY": "", "MODE": "", "AT": ""})
            # two tables so nothing is squeezed (report law 6): the money, then who approved it and why
            spec1 = [("CN", "text", "CREDIT NOTE"), ("INV", "text", "INVOICE"), ("STORE", "text", "STORE"), ("KIND", "text", "KIND"),
                     ("BACK", "text", "GIVEN BACK"), ("VALUE", "text", "GST VALUE"), ("AT", "text", "TIME")]
            spec2 = [("CN", "text", "CREDIT NOTE"), ("MODE", "text", "MONEY BACK BY"), ("WHY", "text", "REASON"), ("APPR", "text", "APPROVED BY"), ("BY", "text", "CASHIER")]
            t1 = FADM.table_image(show, spec1, W, font_px=32, spread_numbers=True)
            t2 = FADM.table_image([r for r in show if r["CN"] != "OVERALL TOTAL"], spec2, W, font_px=32)
            tbl = A4._stack([t1, A4._caption(W, "How it went back, who approved it, and why"), t2], gap=24)
            note = A4._caption(W, "", "Given back = money returned to the customer. GST value = the invoice value reversed by the "
                                      "credit note (the whole invoice when cancelled, even if nothing had been paid). Every one "
                                      "needs head office's OK — the approver's name is as the cashier typed it. No customer details here.")
            blocks = [summ, tbl, note]
    pages, cur, used = [], [], 0
    room = A4.PAGE_H - 2 * M - 220
    for b in blocks:
        if used and used + b.height > room:
            pages.append(cur)
            cur, used = [], 0
        cur.append(b)
        used += b.height + 30
    pages.append(cur)
    out = []
    for k, bl in enumerate(pages):
        pg = Image.new("RGB", (A4.PAGE_W, A4.PAGE_H), "white")
        head = A4._heading(W, "Alterations — refunds and cancellations" + (f" ({k + 1}/{len(pages)})" if len(pages) > 1 else ""),
                           f"{day:%A %d %b %Y} · every credit note at the alterations counters")
        pg.paste(head, (M, M))
        y = M + head.height + 26
        for b in bl:
            pg.paste(b, (M, y))
            y += b.height + 30
        out.append(pg)
    return f"ALTERATIONS REFUNDS AND CANCELLATIONS {day:%d %b %Y}.pdf".upper(), A4.pages_pdf(out)
