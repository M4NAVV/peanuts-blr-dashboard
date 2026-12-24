"""Alteration and parking collections, read out of the store-ops Drive.

Twelve-odd stores keep a workbook each, typed by hand as alterations are
booked. This turns them into one table the dashboard can total.

★ COLUMNS ARE FOUND BY NAME, NEVER BY POSITION. M.G. Road carries an extra
`InHouse or Suhail` column between `Due Paid` and `Total` — one store tracking
whether a job went to an outside tailor. A positional reader would have shifted
every figure after it one column to the left and reported confident nonsense.

★ THE USED RANGE LIES. Both sample files claim 5,063 rows and hold ~610. Rows
are kept only where the date parses.

★ THE `DAY TOTAL` TABS ARE IGNORED. They are human working areas — the
tailoring one interleaves dates with bill numbers and has unrelated credit-note
figures pasted into columns H-L. The detail table is the only source.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
from pathlib import Path

import pandas as pd

# The names we insist on, lower-cased and stripped for matching.
NEEDED = ("date", "bill no", "billed amount", "total")
# label in the file -> our column name
KNOWN = {
    "date": "date", "month": "month_no", "bill no": "bill_no",
    "billed amount": "billed", "due amount": "due", "due paid": "due_paid",
    "total": "total", "cash": "cash", "card/upi": "card_upi",
    "inhouse or suhail": "done_by",
}


def _key(v) -> str:
    return re.sub(r"\s+", " ", str(v or "").strip().lower())


def find_header(ws, limit: int = 60):
    """(row index, {column index: our name}) for the detail table's header.

    Scanned for, not assumed: the summary block above it is twelve months plus
    a Today/Yesterday pair today, and one inserted line would silently move it.
    """
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=limit,
                                         values_only=True), 1):
        keys = {_key(c) for c in row if c is not None}
        if all(n in keys for n in NEEDED):
            cols, unknown = {}, []
            for j, c in enumerate(row):
                k = _key(c)
                if not k:
                    continue
                if k in KNOWN:
                    cols[j] = KNOWN[k]
                else:
                    unknown.append(str(c).strip())
            return i, cols, unknown
    return None, {}, []


def read_workbook(path, store_code, kind, source_id=""):
    """(frame, notes). Every surprise is a note, never an exception."""
    import openpyxl
    notes = []
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        # The store sheet is whichever one carries the detail header.
        for ws in wb.worksheets:
            hdr, cols, unknown = find_header(ws)
            if hdr:
                break
        else:
            return pd.DataFrame(), [f"{store_code}/{kind}: no detail header found"]
        if unknown:
            notes.append(f"{store_code}/{kind}: extra column(s) {unknown}")
        missing = [n for n in ("cash", "card_upi", "due", "due_paid")
                   if n not in cols.values()]
        if missing:
            notes.append(f"{store_code}/{kind}: no {', '.join(missing)} column")

        out = []
        for row in ws.iter_rows(min_row=hdr + 1, values_only=True):
            rec = {name: row[j] if j < len(row) else None
                   for j, name in cols.items()}
            d = rec.get("date")
            if isinstance(d, str):
                d = pd.to_datetime(d, errors="coerce", dayfirst=False)
            if not isinstance(d, (_dt.datetime, _dt.date, pd.Timestamp)) or pd.isna(d):
                continue                     # summary rows, blanks, stray notes
            rec["date"] = pd.Timestamp(d).normalize()
            out.append(rec)
    finally:
        wb.close()

    f = pd.DataFrame(out)
    if f.empty:
        return f, notes + [f"{store_code}/{kind}: header found but no dated rows"]
    # ★ A COLUMN A STORE DOES NOT KEEP BECOMES ZERO, NOT A CRASH. Silchar's
    # book has no Due columns at all; `f.get(c)` on a missing column returns
    # None, and to_numeric(None) is a bare float with no .fillna.
    for c in ("billed", "due", "due_paid", "total", "cash", "card_upi"):
        f[c] = (pd.to_numeric(f[c], errors="coerce").fillna(0.0)
                if c in f.columns else 0.0)
    f["bill_no"] = (f["bill_no"].astype(str).str.strip()
                    if "bill_no" in f.columns else "")
    f["store_code"] = store_code
    f["kind"] = kind
    f["source_id"] = source_id
    if "done_by" in f.columns:
        f["done_by"] = f["done_by"].astype(str).str.strip().replace("None", "")
    else:
        f["done_by"] = ""
    keep = ["store_code", "kind", "date", "bill_no", "billed", "due", "due_paid",
            "total", "cash", "card_upi", "done_by", "source_id"]
    return f[keep], notes


def check(f: pd.DataFrame) -> list:
    """The identities that hold today. When one breaks, something real happened.

    They are reported, never corrected — a reader who silently repairs a file is
    a reader nobody can reconcile against.
    """
    problems = []
    for (store, kind), part in f.groupby(["store_code", "kind"]):
        tag = f"{store}/{kind}"
        bad = (part["billed"] - part["due"] + part["due_paid"] - part["total"]).abs() > 0.5
        if bad.any():
            problems.append(f"{tag}: {int(bad.sum())} row(s) where "
                            f"Total != Billed - Due + Due Paid")
        split = (part["cash"] + part["card_upi"] - part["total"]).abs() > 0.5
        if split.any():
            problems.append(f"{tag}: {int(split.sum())} row(s) where "
                            f"Cash + Card/Upi != Total")
        # the counter app's balance and refund rows repeat their bill's number by design
        dup = (part[part["is_bill"]] if "is_bill" in part else part)["bill_no"].value_counts()
        dup = dup[(dup > 1) & (dup.index != "")]
        if len(dup):
            problems.append(f"{tag}: {len(dup)} repeated bill number(s), "
                            f"e.g. {list(dup.index[:3])}")
    return problems


def freshness(f: pd.DataFrame, asof=None) -> pd.DataFrame:
    """Per store: when it last recorded anything. The first thing to read —
    a store that stopped typing looks exactly like a store that stopped selling.
    """
    asof = pd.Timestamp(asof or pd.Timestamp.today()).normalize()
    f = f.assign(is_bill=f["is_bill"] if "is_bill" in f else True)
    g = (f.groupby(["store_code", "kind"])
           .agg(last_bill=("date", "max"), rows=("is_bill", "sum"),
                total=("total", "sum")).reset_index())
    g["days_since"] = (asof - g["last_bill"]).dt.days
    return g.sort_values("days_since")


def by_month(f: pd.DataFrame) -> pd.DataFrame:
    m = f.copy()
    m["month"] = m["date"].values.astype("datetime64[M]")
    return (m.pivot_table(index="store_code", columns="month", values="total",
                          aggfunc="sum", fill_value=0.0))


# --------------------------------------------------------------------------- #
#  Drive — the registry is DERIVED from the folder tree, never typed
# --------------------------------------------------------------------------- #
KEY = os.path.expanduser(os.environ.get(
    "TAILORING_CREDS", "~/.config/store-intake/service-account.json"))
DRIVES = {"0AJeUruqtPn-cUk9PVA": "South", "0ACrnzXaZF1VgUk9PVA": "East & NE"}
OUT = Path("data/tailoring")
FOLDER_MIME = "application/vnd.google-apps.folder"
# `107_PRGK_Grand_Kamraj_Blr` -> code 107, pr PRGK
FOLDER_RE = re.compile(r"^(\d+)[_-]([A-Z]{2,6})?[_-]?(.*)$")
WANTED = ("alter", "tailor", "parking")


def drive(key=None):
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    creds = service_account.Credentials.from_service_account_file(
        key or KEY, scopes=["https://www.googleapis.com/auth/drive.readonly"])
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def children(svc, fid):
    out, tok = [], None
    while True:
        r = svc.files().list(q=f"'{fid}' in parents and trashed = false",
                             includeItemsFromAllDrives=True, supportsAllDrives=True,
                             pageSize=1000, pageToken=tok,
                             fields="nextPageToken, files(id,name,mimeType,modifiedTime)"
                             ).execute()
        out += r.get("files", [])
        tok = r.get("nextPageToken")
        if not tok:
            return out


def discover(svc):
    """(sources, loose, folders) — everything the tree says, nothing inferred."""
    sources, loose, folders = [], [], []
    for root, region in DRIVES.items():
        for entry in children(svc, root):
            if entry["mimeType"] != FOLDER_MIME:
                if any(k in entry["name"].lower() for k in WANTED):
                    loose.append({"region": region, **entry})
                continue
            m = FOLDER_RE.match(entry["name"])
            if not m or not m.group(1).isdigit():
                continue                       # `ab_OLD CN from_140626` and friends
            code, pr = int(m.group(1)), (m.group(2) or "")
            folders.append({"region": region, "store_code": code, "pr": pr,
                            "folder": entry["name"]})
            for f in children(svc, entry["id"]):
                low = f["name"].lower()
                if f["mimeType"] == FOLDER_MIME or not any(k in low for k in WANTED):
                    continue
                # ★ 30 Nov 2026: a store's own Google Sheet is not a collection book. Malda keeps a customer
                # delivery tracker called "ALTERATION SHEET" (names, phones, status - no billed/due columns) beside
                # its real book Alter_PRMD.xlsx; Drive cannot download a Google Sheet, so every read printed
                # "92/alter: download failed" while Malda's figures were in fact complete. The books are always
                # uploaded files, so anything Google-native is left alone.
                if f["mimeType"].startswith("application/vnd.google-apps."):
                    continue
                sources.append({
                    "region": region, "store_code": code, "pr": pr,
                    "folder": entry["name"], "name": f["name"], "id": f["id"],
                    "kind": "parking" if "parking" in low else "alter",
                    "modified": f["modifiedTime"]})
    return sources, loose, folders


def fetch(svc, fid, dest: Path, modified: str = ""):
    """Download, unless the copy on disk is already this version.

    ★ DRIVE'S OWN `modifiedTime` IS THE CACHE KEY. Re-downloading thirteen
    unchanged workbooks cost 31 seconds on every read — which is most of the
    time the tab took, spent fetching bytes we already had. A store that has
    not typed anything since the last read is now free.
    """
    from googleapiclient.http import MediaIoBaseDownload
    dest.parent.mkdir(parents=True, exist_ok=True)
    stamp = dest.with_suffix(".stamp")
    if modified and dest.exists() and stamp.exists() \
            and stamp.read_text().strip() == modified:
        return dest
    req = svc.files().get_media(fileId=fid, supportsAllDrives=True)
    with open(dest, "wb") as fh:
        dl = MediaIoBaseDownload(fh, req)
        done = False
        while not done:
            _status, done = dl.next_chunk()
    if modified:
        stamp.write_text(modified)
    return dest




def current_modified(svc, s) -> str:
    """The file's edit time AS DRIVE HAS IT NOW — never the registry's copy.

    ★★ THE REGISTRY IS A DAY OLD; THE BOOKS ARE NOT (4 Oct 2026). The registry is
    cached for 24 hours because folders almost never move, but it also carried each
    file's `modifiedTime`, and that stale time was the download key. A store could type
    all evening and `fetch` would still see the old stamp, call its copy current, and
    serve yesterday's book: the hourly refresh refreshed nothing for up to a day.
    One metadata call per book (~13, about a second) keeps the key honest. If even that
    fails, return "" so `fetch` downloads rather than trusting an old copy.
    """
    try:
        meta = svc.files().get(fileId=s["id"], fields="modifiedTime",
                               supportsAllDrives=True).execute()
        return meta.get("modifiedTime", "") or ""
    except Exception:
        return ""


def creds_path() -> str:
    """The service account, from a secret on the Space or a file on his Mac.

    ★ READ-ONLY BY DESIGN. `store-intake@` holds `drive.readonly` and nothing
    else, so this job cannot damage a store's workbook even if it is wrong.
    """
    inline = os.environ.get("TAILORING_CREDS_JSON")
    if inline:
        import tempfile
        p = Path(tempfile.gettempdir()) / "tailoring-sa.json"
        if not p.exists():
            p.write_text(inline)
            p.chmod(0o600)
        return str(p)
    try:
        import streamlit as st
        got = st.secrets.get("TAILORING_CREDS_JSON")
        if got:
            import tempfile
            p = Path(tempfile.gettempdir()) / "tailoring-sa.json"
            p.write_text(got)
            p.chmod(0o600)
            return str(p)
    except Exception:
        pass
    return KEY


_LAST_PROBLEM = ""


def last_problem() -> str:
    return _LAST_PROBLEM


def registry():
    """(sources, loose, folders) — the folder tree, which almost never moves.

    ★ CACHED SEPARATELY FROM THE FILES. Walking two drives is ~24 API calls and
    was the whole remaining cost of a read once downloads became conditional.
    A store is added perhaps twice a year; a store types into its book every
    day. The two deserve different lifetimes.
    """
    key = creds_path()
    if not Path(key).exists():
        raise FileNotFoundError(key)
    return discover(drive(key))


def load(cache_dir="data/tailoring/cache", reg=None):
    """(frame, notes, folders, sources). Everything, from Drive, parsed.

    ★ IT NEVER RAISES INTO THE PAGE. A missing key, an unreachable Drive or a
    store that renamed a sheet all come back as a note the tab prints, because
    a report that vanishes teaches nobody anything.
    See [[feedback-silent-failure-must-speak]].
    """
    global _LAST_PROBLEM
    _LAST_PROBLEM = ""
    key = creds_path()
    if not Path(key).exists():
        _LAST_PROBLEM = (f"no Drive credentials — set TAILORING_CREDS_JSON, "
                         f"or put the service-account key at {key}")
        return pd.DataFrame(), [_LAST_PROBLEM], [], []
    try:
        svc = drive(key)
        sources, loose, folders = reg if reg is not None else discover(svc)
    except Exception as e:                       # network, auth, API
        _LAST_PROBLEM = f"could not read Drive ({type(e).__name__}: {e})"
        return pd.DataFrame(), [_LAST_PROBLEM], [], []

    cache = Path(cache_dir)
    notes, parsed = [], {}
    for s in sources:
        local = cache / f"{s['store_code']}_{s['kind']}_{s['id'][:8]}.xlsx"
        try:
            fetch(svc, s["id"], local, current_modified(svc, s))
        except Exception as e:
            notes.append(f"{s['store_code']}/{s['kind']}: download failed ({e})")
            continue
        f, n = read_workbook(local, s["store_code"], s["kind"], s["id"])
        notes += n
        parsed.setdefault((s["store_code"], s["kind"]), []).append((s, f))

    frames = []
    for (code, kind), every in parsed.items():
        cands = [c for c in every if not is_app_book(c[0]["name"])]
        if len(cands) > 1:
            # ★ LATEST DATA WINS, NOT LATEST TIMESTAMP (Manav, 23 Sep). Opening
            # a file to look at it updates its mtime; only the bills inside say
            # which copy a store is actually working in.
            cands.sort(key=lambda c: (c[1]["date"].max() if not c[1].empty
                                      else pd.Timestamp.min), reverse=True)
            kept = cands[0]
            when = (f"{kept[1]['date'].max():%d %b}" if not kept[1].empty else "no bills")
            notes.append(f"{code}/{kind}: {len(cands)} candidate files — kept "
                         f"'{kept[0]['name']}' (latest bill {when}), ignored "
                         + ", ".join(f"'{d[0]['name']}'" for d in cands[1:]))
            cands = [kept]
        got = cands[0][1] if cands else pd.DataFrame()
        # one app book per financial year, all of them count; two copies of one year's book = the same money twice
        years = {}
        for s, f in every:
            if is_app_book(s["name"]) and not f.empty:
                years.setdefault(s["name"].strip(), []).append(f)
        if years:
            for nm, fs in years.items():
                if len(fs) > 1:
                    notes.append(f"{code}/{kind}: {len(fs)} copies of '{nm}' - the fullest one is used")
            app = pd.concat([max(fs, key=len) for fs in years.values()], ignore_index=True)
            # the app writes a balance or a refund as its own row: money, not another bill
            app["is_bill"] = app["billed"] > 0
            got, more = join_books(got, app, f"{code}/{kind}")
            notes += more
        if not got.empty:
            frames.append(got)

    for l in loose:
        notes.append(f"'{l['name']}' sits loose at the {l['region']} drive root, "
                     f"outside any store folder — not read")

    data = (pd.concat(frames, ignore_index=True) if frames else pd.DataFrame())
    if len(data):                                # a typed row always counts as a bill, as before
        data["is_bill"] = (data["is_bill"].astype("boolean").fillna(True).astype(bool)
                           if "is_bill" in data.columns else True)
    return data, notes, folders, sources


# ★ 24 Dec 2026 (T109): the alterations counter app writes its own yearly book, 'PRGK Alterations 26-27.xlsx'.
APP_BOOK = re.compile(r"^[A-Z0-9]{2,6} Alterations \d\d-\d\d\.xlsx$")


def is_app_book(name) -> bool:
    return bool(APP_BOOK.match(str(name or "").strip()))


def bill_number(v):
    """'PRJN/26-27/0057' -> 57, '57' -> 57, 57.0 -> 57; nothing readable -> None."""
    m = re.search(r"(\d+)(?:\.0)?\s*$", str(v or ""))
    return int(m.group(1)) if m else None


def join_books(old, app, tag=""):
    """(frame, notes): a store's hand-typed book up to the day its counter app started, the app's book from then on.

    ★ ONE BOOK USED TO WIN, and the other's bills vanished. The app's book starts mid-year and carries on the paper
    series, so taking the newest alone would drop the store's year so far. From the app's first day:
      - a typed row for a bill the app also has is the same money twice -> the app's row counts;
      - a typed row for an EARLIER bill (its balance, collected after the switch) is only in the typed book -> kept;
      - anything else typed is left out and SAID, never dropped in silence.
    """
    made = app[app["billed"] > 0]
    if made.empty:
        return old, [f"{tag}: the counter app's book has no bills yet - the typed book is used"]
    if old.empty:
        return app, []
    start = made["date"].min()
    have = {bill_number(b) for b in made["bill_no"]} - {None}
    first = min((bill_number(b) for b in made.loc[made["date"] == start, "bill_no"]
                 if bill_number(b) is not None), default=None)
    num = old["bill_no"].map(bill_number)
    after = old["date"] >= start
    earlier = num.map(lambda n: first is not None and pd.notna(n) and n < first)
    out = pd.concat([old[~after | earlier], app], ignore_index=True)
    lost = old[after & ~earlier & ~num.isin(have)]
    notes = [f"{tag}: typed book to {start - pd.Timedelta(days=1):%d %b}, counter app from {start:%d %b}"]
    if len(lost):
        notes.append(f"{tag}: {len(lost)} typed row(s) since then are NOT in the counter app and are not counted, "
                     f"e.g. bill {list(lost['bill_no'][:3])}, total {lost['total'].sum():,.0f}")
    return out, notes


def store_names(folders) -> dict:
    """`107_PRGK_Grand_Kamraj_Blr` -> `Grand Kamraj`. The folder is the master."""
    out = {}
    for f in folders:
        parts = str(f["folder"]).split("_")
        label = " ".join(parts[2:]) if len(parts) > 2 else f["folder"]
        label = re.sub(r"\s*(Blr|KOL|SLG|GHY)\s*$", "", label, flags=re.I).strip()
        label = label.replace("_", " ") or str(f["store_code"])
        # ★ ONE CASE ACROSS THE ESTATE. South folders are typed `Grand_Kamraj`
        # and the East ones `AGARTALA`, so a table listing both read as two
        # feeds joined badly. Short words are left alone — `CC2` is not `Cc2`.
        if label.isupper():
            label = " ".join(w if len(w) <= 3 else w.title()
                             for w in label.split())
        out[f["store_code"]] = label
    return out
