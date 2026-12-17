"""A new store, from storemaster alone (T36 step 2 — Manav, 17 Dec 2026 12:40: "important to get done").

When a store opens, the team fills ONLY storemaster (STORE CODE, STORE NAME, LOCATION, CITY, STATE, PRINCIPAL, CARPET,
FIRST BILL DATE) + Targets New. Every report then places the store by itself: this module turns storemaster rows into
the rows the committed CSVs carry, and the loaders merge them in for codes the CSVs do not hold.

★ THE CSV ROW ALWAYS WINS. His custom names, orders and places (Planet Mall = storemaster's "Sevok Road" 58, …) stay
  exactly as typed; derivation only FILLS codes that are missing.
★ NEVER A LEGACY ROW. Only a store open today in storemaster (no CLOSURE DATE), not head office, with a FIRST BILL DATE
  on or after NEW_FROM. An old row that was never in a CSV stays out — the store check names it instead.
★ NO LIVE MASTER, NO ROWS. Without the sheet (tests, offline) this returns nothing, so every report reads the CSVs
  exactly as before; it never invents a store.

Rules, the same everywhere (afternoon_sale.layout uses the same ones):
  region      STATE KARNATAKA → South, else East & NE
  is_vfl      PRINCIPAL == VFL
  opened/doo  FIRST BILL DATE · carpet CARPET · brand STORE NAME · location LOCATION (title case) · parent PRINCIPAL
  like to like: none until 12 months after the first bill (the loaders' rule, unchanged)
"""
from __future__ import annotations

import datetime as dt

import pandas as pd

NEW_FROM = pd.Timestamp(2026, 12, 1)
SOUTH_STATES = {"KARNATAKA"}


def _norm(v) -> str:
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()


def _when(v):
    s = _norm(v)
    if not s or s.upper() == "X":
        return None
    d = pd.to_datetime(s, dayfirst=True, errors="coerce")
    return None if pd.isna(d) else d


def new_stores(master: pd.DataFrame | None = None, today=None) -> pd.DataFrame:
    """One row per NEW open store in storemaster, with the derived fields. Empty when the master can't be read."""
    cols = ["code", "brand", "location", "city", "state", "region", "is_vfl", "opened", "carpet", "parent"]
    if master is None:
        try:
            import master_lookup as ML
            master = ML._read()
        except Exception:
            master = None
    if master is None or len(master) == 0:
        return pd.DataFrame(columns=cols)
    try:
        import master_lookup as ML
        non_store = set(ML.NON_STORE_CODES)
    except Exception:
        non_store = {1001}
    m = master.loc[:, ~pd.Index(master.columns).duplicated()]          # two LOCATION columns: the first is the place
    today = pd.Timestamp(today or dt.date.today())
    rows = []
    for _, r in m.iterrows():
        code = pd.to_numeric(_norm(r.get("STORE CODE")), errors="coerce")
        if pd.isna(code) or int(code) in non_store:
            continue
        if _when(r.get("CLOSURE DATE")) is not None:
            continue
        first = _when(r.get("FIRST BILL DATE"))
        if first is None or first < NEW_FROM or first > today:
            continue
        state = _norm(r.get("STATE")).upper()
        carpet = pd.to_numeric(_norm(r.get("CARPET")).replace(",", ""), errors="coerce")
        rows.append({
            "code": int(code),
            "brand": _norm(r.get("STORE NAME")).upper(),
            "location": _norm(r.get("LOCATION")).title(),
            "city": _norm(r.get("CITY")).upper(),
            "state": state,
            "region": "South" if state in SOUTH_STATES else "East & NE",
            "is_vfl": _norm(r.get("PRINCIPAL")).upper() == "VFL",
            "opened": first,
            "carpet": float(carpet) if pd.notna(carpet) else float("nan"),
            "parent": _norm(r.get("PRINCIPAL")).upper(),
        })
    return pd.DataFrame(rows, columns=cols)


def portfolio_rows(known_codes, new=None) -> pd.DataFrame:
    """Rows shaped like portfolio_store_master.csv for new stores it does not hold."""
    n = new_stores() if new is None else new
    n = n[~n["code"].isin(set(int(c) for c in known_codes if pd.notna(c)))]
    return pd.DataFrame({"code": n["code"], "brand": n["brand"], "location": n["location"], "city": n["city"],
                         "region": n["region"], "takeover_date": n["opened"], "is_vfl": n["is_vfl"]})


def gd_rows(known_codes, new=None) -> pd.DataFrame:
    """Rows shaped like gd_store_attrs.csv for new stores it does not hold. new_old is re-derived live from doo."""
    n = new_stores() if new is None else new
    n = n[~n["code"].isin(set(int(c) for c in known_codes if pd.notna(c)))]
    tl = [("Bengaluru" if v else "Non VFL") if reg == "South" else loc
          for reg, v, loc in zip(n["region"], n["is_vfl"], n["location"])]
    return pd.DataFrame({"code": n["code"], "region": n["region"], "new_old": "", "store_name_main": n["brand"],
                         "location_main": n["location"], "closed": "",
                         "doo": n["opened"].dt.strftime("%Y-%m-%d") if len(n) else [],
                         "parent": n["parent"], "brand_order": 9000 + n["code"], "location_tl": tl,
                         "loc_order": 9000 + n["code"], "sba": float("nan"), "ca": n["carpet"]})
