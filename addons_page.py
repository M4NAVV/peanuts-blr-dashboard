"""Add-ons — what to offer, who to practise with: one A4 page in every store's manager pack.

★ Manav, 19 Dec 2026 (approval #46): "this is good, we can add this to all the manager packs, and add this before all
the stock data, so basically after the salesman table". Design = sample v8 (Downloads, all 20 stores).

Two parts:
  1 · Offer these more — the store's 5 most important add-on gaps: of every 100 bills with an outfit, how many also had
      the add-on, against the top third of the region's stores. FROZEN at launch (addons_frozen.csv, from the Insight
      hunt v3 'airtight' run: one add-on credited to one outfit, quantity-aware, gender-matched, exchanges swapped out,
      a gap kept only if it shows in BOTH halves and on single-outfit bills). Reset quarterly — re-run the study and
      replace the two CSVs; this module never re-derives a pairing.
  2 · This week, practise with — up to 5 people (3 men's floor + 2 women's, all men when the store has no women's
      floor or gap) who missed the most add-ons, with their one add-on to offer. Recomputed WEEKLY: the 90 days to the
      most recent Sunday, so the names hold Monday to Sunday.

No rupees on the page and none in the CSVs (the study's money ranking is kept only as an order, `prio`); no customer data.

★ THE TWO CSVs ARE NOT IN THIS (PUBLIC) REPO. Store-level selling rates stay private: they live in the private sender
repo (WhatsAppSender/data/addons/) and are found through ADDONS_DIR, which generate.py sets. Without them every store
simply gets no add-on page — the pack is otherwise unchanged.
"""
from __future__ import annotations

import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
PEOPLE_DAYS, PEOPLE_MIN_BILLS, PERSON_MIN_OUTFITS = 90, 30, 10
GAP_MIN = 0.02                                   # a line shows only when the store is 2+ in 100 under target
TOP_LINES = 5

MEN = ("Kurta set", "Sherwani", "Jodhpuri / suit", "Indo-western", "Kurta only", "Jacket set")
WOM = ("Saree", "Lehenga", "Women's suit / gown")
G_A = {**{a: "M" for a in MEN}, **{a: "W" for a in WOM}, "Kids outfit": "K"}
G_X = {'Footwear': 'M', 'Safa': 'M', 'Mala': 'M', 'Stole': 'M', 'Pocket square': 'M', 'Socks': 'M', 'Handkerchief': 'M',
       'Brooch / fancy': 'M', 'Jacket / waistcoat': 'M', 'Bottom (dhoti/pyjama/patiala/trouser)': 'M', 'Inside kurta': 'M',
       'Footwear (women)': 'W', 'Dupatta / stole (women)': 'W', 'Blouse': 'W', 'Saree shaper': 'W', 'Bag (women)': 'W',
       'Jewellery (women)': 'W', 'Kids jooti': 'K', 'Kids outfit (family)': 'ADULT', 'Perfume': 'ADULT'}

_CACHE: dict = {}

# ★ THE TRACKER (Manav, 19 Dec 2026, #49: "yes to the tracker"). Section 1 shows LAST 4 WEEKS · WHEN WE STARTED · TARGET.
# The Chief's backtest (track_bt.py / track_bt2.py, Insight hunt v3): one line's move is too noisy to judge before
# ~3 months; the store as a whole (its 10 biggest lines, moved with its region) can be read after 8 weeks.
LAST_DAYS = 28                  # LAST 4 WEEKS = the 28 days to the pack's date
MIN_RECENT = 10                 # fewer outfit bills than this in 28 days -> "—" and "too few bills"
STORE_READ_WEEKS = 8            # the store line reads "too early" until 8 weeks after launch
STORE_LINES = 10                # the store line pools the store's 10 biggest frozen lines (as backtested)
HOLD_WEEKS = 13                 # a line at/above target in 13 weekly snapshots in a row leaves the page
LAUNCH_DEFAULT = "2026-12-21"   # the first Monday pack with the page; addons_meta.json beside the CSVs overrides
SNAPSHOT_FILE = "addons_weekly.csv"


def anchor(dv: str, sc: str):
    """The outfit a line is (division + section, upper-cased) — the study's map, unchanged."""
    if dv in ('KURTA SET',) or sc in ('TWAM KURTA SET', 'KURTA SET-DIWAS', 'KURTA SET-MTHN') or dv == 'SOUTH PANCHA VESHTI':
        return "Kurta set"
    if dv == 'SHERWANI SET' or sc == 'TWAM SHERWANI SET':
        return 'Sherwani'
    if dv in ('JODHPURI SUIT', 'SUITS', 'BLAZER') or sc in ('TWAM JODHPURI SET', 'TWAM SUIT SET'):
        return 'Jodhpuri / suit'
    if dv == 'INDO WESTERN SET' or sc == 'TWAM INDO WESTERN SET':
        return 'Indo-western'
    if dv in ('KURTA ONLY', 'SHORT KURTA') or sc in ('KURTA ONLY-DIWAS', 'KURTA-MTHN'):
        return 'Kurta only'
    if dv == 'JACKET SET' or sc == 'TWAM JACKET SET':
        return 'Jacket set'
    if dv == 'MOHEY-SAREE' or sc == 'TWAM SAREE':
        return 'Saree'
    if dv in ('MOHEY-LEHENGA', 'MOHEY-CROP TOP LEHENGA') or sc == 'TWAM CROP TOP LEHENGA':
        return 'Lehenga'
    if dv == 'MOHEY-STITCHED SUIT' or sc in ('TWAM STITCHED SUIT', 'UNSTICHED SUIT', 'GOWN', 'TWAM INDO WESTERN WOMEN') \
            or sc.startswith('WOMENS-'):
        return "Women's suit / gown"
    if dv == 'CHILD' or sc.startswith('GIRLS-'):
        return 'Kids outfit'
    return None


_ADDON_SECTIONS = {
    'FOOTWEAR': 'Footwear', 'JOOTI': 'Footwear', 'TWAM FOOTWEAR': 'Footwear', 'MOHEY FOOTWEAR': 'Footwear (women)',
    'JOOTI CHILD': 'Kids jooti', 'SAFA': 'Safa', 'TWAM SAFA': 'Safa', 'MALA': 'Mala', 'TWAM MALA': 'Mala',
    'BANDANNA': 'Stole', 'TWAM BANDANNA': 'Stole', 'SHAWL': 'Stole', 'MOHEY BANDANNA': 'Dupatta / stole (women)',
    'POCKET SQUR': 'Pocket square', 'SOCKS': 'Socks', 'PERFUME': 'Perfume', 'HANKERCHIEF': 'Handkerchief',
    'FANCY ACCESSORIES': 'Brooch / fancy', 'BLOUSE': 'Blouse', 'MOHEY-SAREE SHAPER': 'Saree shaper',
    'MOHEY BAGS': 'Bag (women)', 'MOHEY JEWELLERY': 'Jewellery (women)', 'TWAM JACKET': 'Jacket / waistcoat'}


def addon(dv: str, sc: str):
    """The add-on a line is — the study's map, unchanged."""
    if sc in _ADDON_SECTIONS:
        return _ADDON_SECTIONS[sc]
    if dv == 'JACKET':
        return 'Jacket / waistcoat'
    if dv == 'LOWERS' and sc != 'CHILD DHOTI':
        return 'Bottom (dhoti/pyjama/patiala/trouser)'
    if dv == 'INSIDE KURTA ONLY':
        return 'Inside kurta'
    return None


def short(x: str) -> str:
    return x.replace(' (dhoti/pyjama/patiala/trouser)', ' (dhoti / pyjama)')


def fits(a: str, x: str) -> bool:
    return G_X.get(x) == G_A[a] or (G_X.get(x) == 'ADULT' and G_A[a] in ('M', 'W'))


def data_dir():
    return os.environ.get("ADDONS_DIR", "").strip() or HERE


def available() -> bool:
    return os.path.exists(os.path.join(data_dir(), "addons_frozen.csv"))


def frozen():
    """(pairings, rates) — read once per process."""
    if "p" not in _CACHE:
        _CACHE["p"] = pd.read_csv(os.path.join(data_dir(), "addons_frozen.csv"))
        r = pd.read_csv(os.path.join(data_dir(), "addons_rates.csv"))
        _CACHE["r"] = {(a, x): v for a, x, v in zip(r.anchor, r.addon, r.rate)}
    return _CACHE["p"], _CACHE["r"]


def credited(outfits, x, a, q, rate) -> bool:
    """One add-on piece is credited to ONE outfit on the bill: the q outfits it fits best (by the region-wide rate)."""
    return a in sorted([o for o in outfits if fits(o, x)], key=lambda o: -rate.get((o, x), 0))[:max(1, int(q))]


def launch() -> pd.Timestamp:
    """The day the page went live — the tracker's start. From addons_meta.json beside the CSVs if set."""
    import json
    f = os.path.join(data_dir(), "addons_meta.json")
    try:
        with open(f) as fh:
            return pd.Timestamp(json.load(fh)["launch"])
    except Exception:
        return pd.Timestamp(LAUNCH_DEFAULT)


def snapshots_path() -> str:
    return os.environ.get("ADDONS_SNAPSHOTS", "").strip() or os.path.join(data_dir(), SNAPSHOT_FILE)


def snapshots() -> pd.DataFrame:
    cols = ["week_end", "code", "anchor", "addon", "rate4", "bills4", "start_rate", "target"]
    try:
        t = pd.read_csv(snapshots_path(), parse_dates=["week_end"])
        return t[cols]
    except Exception:
        return pd.DataFrame(columns=cols)


def held_at_target(code: int, snaps: pd.DataFrame | None = None) -> set:
    """Lines whose 4-week rate sat at or above target in each of the last HOLD_WEEKS weekly snapshots."""
    t = snapshots() if snaps is None else snaps
    t = t[t.code == int(code)]
    out = set()
    for (a, x), g in t.groupby(["anchor", "addon"]):
        g = g.sort_values("week_end").tail(HOLD_WEEKS)
        if len(g) == HOLD_WEEKS and (g.rate4 >= g.target).all() and g.bills4.ge(MIN_RECENT).all():
            out.add((a, x))
    return out


def _bills(L, d0):
    """The study's bill view of a slice of the feed: outfits per bill, add-ons per bill, add-on pieces, swapped outfits."""
    dv = d0[L.COL_DIVISION].astype(str).str.upper().str.strip()
    sc = d0[L.COL_SECTION].astype(str).str.upper().str.strip()
    d0 = d0.assign(A=[anchor(a, b) for a, b in zip(dv, sc)], X=[addon(a, b) for a, b in zip(dv, sc)],
                   _q=pd.to_numeric(d0[L.COL_QTY], errors="coerce").fillna(0))
    d = d0[(d0[L.COL_AMOUNT] > 0) & (d0._q > 0)]
    bA = d[d.A.notna()].groupby(L.COL_BILL_UID).A.agg(set)
    bX = d[d.X.notna()].groupby(L.COL_BILL_UID).X.agg(set)
    XQ = d[d.X.notna()].groupby([L.COL_BILL_UID, 'X'])["_q"].sum().to_dict()
    neg = d0[(d0._q < 0) & d0.A.notna()]
    swp = set(zip(neg[L.COL_BILL_UID], neg.A))
    return d0, d, bA, bX, XQ, swp


def pair_counts(L, d0, pairs) -> dict:
    """{(anchor, add-on): (outfit bills, bills where the add-on was credited to that outfit)} — the study's rule."""
    _, RATE = frozen()
    _, _, bA, bX, XQ, swp = _bills(L, d0)
    out = {}
    for a, x in pairs:
        has_a = [u for u in bA[bA.apply(lambda z: a in z)].index if (u, a) not in swp]
        hits = sum(1 for u in has_a if (x in bX.get(u, set())) and credited(bA[u], x, a, XQ.get((u, x), 1), RATE))
        out[(a, x)] = (len(has_a), hits)
    return out


def _window(L, df, stores, start, end):
    return df[df[L.COL_STORE_LABEL].isin(stores) & (df["date"] > start) & (df["date"] <= end)]


def store_line(L, df, asof, store, code):
    """The one store line under section 1: extra add-on pieces vs expected since launch, moved with the region."""
    start = launch()
    first = start + pd.Timedelta(weeks=STORE_READ_WEEKS)
    asof = pd.Timestamp(asof)
    if asof < first:
        return f"Too early to tell — first read on {first:%d %b %Y}"
    P, _ = frozen()
    g = P[(P.code == int(code)) & (P.prio > 0)].sort_values("prio", ascending=False).head(STORE_LINES)
    if g.empty:
        return None
    region = g.region.iloc[0]
    m = L.load_store_master()
    m = m[m["code"].astype(str).str.strip() != "nan"]
    name = dict(zip(m["code"].astype(str).str.strip().astype(float).astype(int), m["tableau_name"]))
    others = P[(P.region == region) & (P.code != int(code))]
    pairs = list(zip(g.anchor, g.addon))
    mine = pair_counts(L, _window(L, df, [store], start - pd.Timedelta(days=1), asof), pairs)
    rest_names = [name[c] for c in others.code.unique() if c in name]
    rest = pair_counts(L, _window(L, df, rest_names, start - pd.Timedelta(days=1), asof), pairs)
    got = exp = 0.0
    for r in g.itertuples():
        n, k = mine[(r.anchor, r.addon)]
        o = others[(others.anchor == r.anchor) & (others.addon == r.addon)]
        base_region = (o.r2 * o.bills).sum() / o.bills.sum() if o.bills.sum() else float("nan")
        rn, rk = rest[(r.anchor, r.addon)]
        moved = (rk / rn - base_region) if rn and base_region == base_region else 0.0
        got += k
        exp += n * min(1.0, max(0.0, r.r2 + moved))
    return f"Extra add-on pieces vs expected since launch: {round(got - exp):+,} (moved with the region)"


def snapshot_rows(L, df, asof) -> pd.DataFrame:
    """One weekly snapshot (week to the last Sunday) for every store × frozen line on the page list."""
    end = week_end(asof)
    P, _ = frozen()
    m = L.load_store_master()
    m = m[m["code"].astype(str).str.strip() != "nan"]
    name = dict(zip(m["code"].astype(str).str.strip().astype(float).astype(int), m["tableau_name"]))
    try:
        st = pd.read_csv(start_path())
        began = {(c, a, x): r for c, a, x, r in zip(st.code, st.anchor, st.addon, st.start_rate)}
    except Exception:
        began = {}
    rows = []
    for code in sorted(P.code.unique()):
        if code not in name:
            continue
        g = P[(P.code == code) & (P.prio > 0)]
        if g.empty:
            continue
        c = pair_counts(L, _window(L, df, [name[code]], end - pd.Timedelta(days=LAST_DAYS), end),
                        list(zip(g.anchor, g.addon)))
        for r in g.itertuples():
            n, k = c[(r.anchor, r.addon)]
            rows.append(dict(week_end=end.date().isoformat(), code=int(code), anchor=r.anchor, addon=r.addon,
                             rate4=round(k / n, 4) if n else None, bills4=n, start_rate=began.get((int(code), r.anchor, r.addon)),
                             target=round(r.tg2, 4)))
    return pd.DataFrame(rows)


def write_snapshot(L, df, asof) -> str:
    """Append this week's snapshot once (the first run whose data reaches a Sunday). Returns what it did."""
    end = week_end(asof)                       # the feed reaches `asof`, so it reaches the Sunday before it
    have = snapshots()
    if len(have) and (have.week_end == end).any():
        return f"week to {end:%d %b} already kept"
    t = snapshot_rows(L, df, asof)
    if t.empty:
        return "nothing to keep"
    path = snapshots_path()
    t.to_csv(path, mode="a", header=not os.path.exists(path), index=False)
    return f"kept week to {end:%d %b}: {len(t)} lines"


def start_path() -> str:
    return os.environ.get("ADDONS_START", "").strip() or os.path.join(data_dir(), "addons_start.csv")


def start_window(asof) -> tuple:
    """AT START = the store's rate on the 28 days ending the day before launch (23 Nov – 20 Dec for a 21 Dec launch),
    the same window length as LAST 4 WKS, so the two columns differ only by real movement, never by the season.
    Before launch (samples) the window ends on the pack's own date, so the two columns match."""
    end = min(pd.Timestamp(asof).normalize(), launch() - pd.Timedelta(days=1))
    return end - pd.Timedelta(days=LAST_DAYS - 1), end


def start_rows(L, df, asof) -> pd.DataFrame:
    """AT START for every store x frozen line, on start_window(asof)."""
    first, end = start_window(asof)
    P, _ = frozen()
    m = L.load_store_master()
    m = m[m["code"].astype(str).str.strip() != "nan"]
    name = dict(zip(m["code"].astype(str).str.strip().astype(float).astype(int), m["tableau_name"]))
    rows = []
    for code in sorted(P.code.unique()):
        g = P[(P.code == code) & (P.prio > 0)]
        if code not in name or g.empty:
            continue
        c = pair_counts(L, _window(L, df, [name[code]], first - pd.Timedelta(days=1), end), list(zip(g.anchor, g.addon)))
        for r in g.itertuples():
            n, k = c[(r.anchor, r.addon)]
            rows.append(dict(code=int(code), anchor=r.anchor, addon=r.addon, start_rate=round(k / n, 4) if n else None,
                             start_bills=n, window_from=first.date().isoformat(), window_to=end.date().isoformat()))
    return pd.DataFrame(rows)


def freeze_start(L, df, asof) -> str:
    """Once the feed reaches the day before launch, AT START is computed once and frozen (start_path) until the
    quarterly reset. Called once per run by the sender; packs only read it."""
    if pd.Timestamp(asof).normalize() < launch() - pd.Timedelta(days=1):
        return "before launch: AT START follows the pack's own 28 days"
    if os.path.exists(start_path()):
        return "AT START already frozen"
    t = start_rows(L, df, asof)
    if t.empty:
        return "nothing to freeze"
    t["on_page"] = False
    for code, g in t.groupby("code"):
        began = {(a, x): (n, r) for a, x, n, r in zip(g.anchor, g.addon, g.start_bills.fillna(0), g.start_rate)}
        P, _ = frozen()
        tg = {(a, x): v for a, x, v in P[P.code == code][["anchor", "addon", "tg2"]].itertuples(index=False)}
        out = {p for p, (n, r) in began.items() if n >= MIN_RECENT and r == r and r >= tg.get(p, 9)}
        lag = lines(code, out | held_at_target(code))[0]
        on = set(zip(lag.anchor, lag.addon))
        t.loc[g.index, "on_page"] = [(a, x) in on for a, x in zip(g.anchor, g.addon)]
    t.to_csv(start_path(), index=False)
    return f"AT START frozen on {t.window_from.iloc[0]} – {t.window_to.iloc[0]}: {len(t)} lines"


def at_start(L, df, asof, store, code, pairs) -> dict:
    """{(anchor, add-on): (outfit bills, hits)} for AT START — the frozen file when it holds this store, else computed."""
    try:
        t = pd.read_csv(start_path())
        t = t[t.code == int(code)]
        if len(t):
            return {(a, x): (int(n), round(r * n) if r == r else 0) for a, x, n, r in
                    zip(t.anchor, t.addon, t.start_bills.fillna(0), t.start_rate)}
    except Exception:
        pass
    first, end = start_window(asof)
    return pair_counts(L, _window(L, df, [store], first - pd.Timedelta(days=1), end), pairs)


def fixed_lines(code) -> list:
    """The 5 lines frozen on the page at launch (start file, on_page), [] before launch."""
    try:
        t = pd.read_csv(start_path())
        t = t[(t.code == int(code)) & t.on_page.astype(bool)]
        return [(a, x) for a, x in zip(t.anchor, t.addon)]
    except Exception:
        return []


def skip(L, df, asof, store, code) -> set:
    """Lines that leave the page: at/above target in 13 weekly snapshots in a row, and (★ Manav, 19 Dec 2026, #50:
    "do 2 first") any line ALREADY at/above target on the AT START window — the next persistent gap takes its place."""
    out = held_at_target(code)
    P, _ = frozen()
    g = P[(P.code == int(code)) & (P.prio > 0) & ((P.tg2 - P.r2) >= GAP_MIN)]
    if g.empty:
        return out
    began = at_start(L, df, asof, store, code, list(zip(g.anchor, g.addon)))
    for r in g.itertuples():
        n, k = began.get((r.anchor, r.addon), (0, 0))
        if n >= MIN_RECENT and k / n >= r.tg2:
            out.add((r.anchor, r.addon))
    return out


def week_end(asof) -> pd.Timestamp:
    """The most recent Sunday on or before `asof` — the practise list holds for the week."""
    asof = pd.Timestamp(asof).normalize()
    return asof - pd.Timedelta(days=(asof.weekday() + 1) % 7)


def lines(code: int, held: set | None = None, fixed: list | None = None):
    """(lag, lead, pool, first, region) for one store from the frozen pairings; lag = the page's top 5. A line in
    `held` (at target 13 weeks, or already at target at the start — #50) leaves, and the next persistent gap from the
    frozen list takes its place. `fixed` = the 5 lines frozen at launch: kept in that order (minus `held`), topped up."""
    if not available():
        return None
    P, _ = frozen()
    g = P[P.code == int(code)]
    if g.empty:
        return None
    gone = pd.Series([(a, x) in (held or set()) for a, x in zip(g.anchor, g.addon)], index=g.index)
    ok = (g.prio > 0) & ((g.tg2 - g.r2) >= GAP_MIN) & ~gone
    order = g[ok & (g.addon != 'Kids outfit (family)')].sort_values('prio', ascending=False)
    if fixed:
        keys = list(zip(order.anchor, order.addon))
        keep = [p for p in fixed if p in keys]
        pick = keep + [p for p in keys if p not in keep]
        order = order.set_index(['anchor', 'addon'], drop=False).loc[pick].reset_index(drop=True)
    lag = order.head(TOP_LINES)
    lead = g[(g.r2 >= g.tg2) & g.is_best & g.stable & (g.r2 >= GAP_MIN)].sort_values('bills', ascending=False).head(4)
    wl = lag[lag.anchor.isin(WOM)]
    if not len(wl):
        wl = g[ok & g.anchor.isin(WOM)].sort_values('prio', ascending=False).head(2)
    pool = pd.concat([lag, wl]).drop_duplicates(['anchor', 'addon'])
    ext = g[ok & (g.addon != 'Kids outfit (family)')].sort_values('prio', ascending=False)
    ext = ext[~ext.set_index(['anchor', 'addon']).index.isin(pool.set_index(['anchor', 'addon']).index)].head(8)
    first = set(zip(pool.anchor, pool.addon))
    return lag, lead, pd.concat([pool, ext]), first, str(g.region.iloc[0])


def _floors(L, d):
    """Each person's floor, from their 30+ bills (the bill's biggest line); a person on two floors keeps the one with
    the higher pieces per bill — the order the pieces-per-bill table used."""
    import salespeople as SP
    d = d[d[L.COL_AMOUNT] > 0].copy()
    d["q"] = pd.to_numeric(d[L.COL_QTY], errors="coerce").fillna(0)
    d = d.sort_values(L.COL_AMOUNT, ascending=False)
    head = d.groupby(L.COL_BILL_UID).head(1).set_index(L.COL_BILL_UID)
    b = d.groupby(L.COL_BILL_UID).agg(q=("q", "sum"))
    b["floor"] = head[L.COL_MWC].astype(str).str.title()
    b["sid"] = head["SALESPERSON_NO"].astype(str)
    b["who"] = head[L.COL_SALESPERSON].astype(str).map(SP._clean_name)
    b = b[b.q > 0]
    g = b.groupby(["floor", "sid"])
    t = pd.DataFrame({"who": g["who"].first(), "bills": g.size(), "ppb": g["q"].mean()}).reset_index()
    t = t[t.bills >= PEOPLE_MIN_BILLS].sort_values(["floor", "ppb"])
    return dict(zip(t.who, t.floor))


def practise(L, df, asof, store, code, held=None):
    """Up to 5 people for 'This week, practise with' — the v8 rule, on the 90 days to the last Sunday."""
    import salespeople as SP
    got = lines(code, skip(L, df, asof, store, code) if held is None else held, fixed_lines(code))
    if got is None:
        return []
    lag, lead, pool, first, region = got
    _, RATE = frozen()
    end = week_end(asof)
    d0 = df[(df[L.COL_STORE_LABEL] == store) & (df["date"] > end - pd.Timedelta(days=PEOPLE_DAYS))
            & (df["date"] <= end)].copy()
    if d0.empty:
        return []
    dv = d0[L.COL_DIVISION].astype(str).str.upper().str.strip()
    sc = d0[L.COL_SECTION].astype(str).str.upper().str.strip()
    d0["A"] = [anchor(a, b) for a, b in zip(dv, sc)]
    d0["X"] = [addon(a, b) for a, b in zip(dv, sc)]
    qty = pd.to_numeric(d0[L.COL_QTY], errors="coerce").fillna(0)
    d = d0[(d0[L.COL_AMOUNT] > 0) & (qty > 0)].copy()
    d["_q"] = qty[d.index]
    head = d.sort_values(L.COL_AMOUNT, ascending=False).groupby(L.COL_BILL_UID).head(1).set_index(L.COL_BILL_UID)
    who = head[L.COL_SALESPERSON].astype(str).map(SP._clean_name)
    bA = d[d.A.notna()].groupby(L.COL_BILL_UID).A.agg(set)
    bX = d[d.X.notna()].groupby(L.COL_BILL_UID).X.agg(set)
    XQ = d[d.X.notna()].groupby([L.COL_BILL_UID, 'X'])["_q"].sum().to_dict()
    neg = d0[(qty < 0) & d0.A.notna()]
    swp = set(zip(neg[L.COL_BILL_UID], neg.A))                     # an exchange swaps the outfit out
    tg = {(r.anchor, r.addon): r.tg2 for r in pool.itertuples()}
    rows = []
    for a, x in [(r.anchor, r.addon) for r in pool.itertuples()]:
        has_a = [u for u in bA[bA.apply(lambda s: a in s)].index if (u, a) not in swp]
        if not has_a:
            continue
        hit = [(x in bX.get(u, set())) and credited(bA[u], x, a, XQ.get((u, x), 1), RATE) for u in has_a]
        per = pd.DataFrame({'who': who.reindex(has_a).values, 'hit': hit}).groupby('who').hit.agg(['mean', 'size'])
        for w, r in per.iterrows():
            if r['size'] >= PERSON_MIN_OUTFITS:
                rows.append(dict(who=w, a=a, x=x, rate=r['mean'], n=int(r['size']),
                                 missed=max(0.0, tg[(a, x)] - r['mean']) * r['size']))
    T = pd.DataFrame(rows, columns=['who', 'a', 'x', 'rate', 'n', 'missed'])
    T['floor'] = T.who.map(_floors(L, d0))
    T = T[T.floor.isin(['Men', 'Women'])]
    T = T[[(fl == 'Women') == (a in WOM) for fl, a in zip(T.floor, T.a)]]
    T['first'] = [(a, x) in first for a, x in zip(T.a, T.x)]

    def ranked(fl):
        f = T[(T.floor == fl) & (T.missed > 0)]
        r1 = f[f['first']].groupby('who').missed.sum().sort_values(ascending=False)
        r2 = f[~f['first'] & ~f.who.isin(r1.index)].groupby('who').missed.sum().sort_values(ascending=False)
        return [(w, True) for w in r1.index] + [(w, False) for w in r2.index]
    rank = {fl: ranked(fl) for fl in ('Men', 'Women')}
    nw = min(2, len(rank['Women'])); nm = min(5 - nw, len(rank['Men'])); nw = min(5 - nm, len(rank['Women']))
    pick = []
    for fl, k in (('Men', nm), ('Women', nw)):
        for w, fp in rank[fl][:k]:
            r = T[(T.who == w) & (T['first'] == fp)].sort_values('missed', ascending=False).iloc[0]
            pick.append(dict(who=w, a=r.a, x=r.x, rate=r.rate, aim=tg[(r.a, r.x)], fl=fl))
    return pick


def page(L, df, asof, store, code):
    """The add-on page as a list of A4 images ([] when the store is not in the frozen study, e.g. a new store)."""
    if code is None:
        return []
    if lines(code) is None:
        return []
    gone = skip(L, df, asof, store, code)
    got = lines(code, gone, fixed_lines(code))
    if got is None:
        return []
    lag, lead, _, _, region = got
    pick = practise(L, df, asof, store, code, gone)
    asof_t = pd.Timestamp(asof)
    d28 = _window(L, df, [store], asof_t - pd.Timedelta(days=LAST_DAYS), asof_t)
    pairs = list(zip(lag.anchor, lag.addon))
    recent = pair_counts(L, d28, pairs)
    last4 = [(100 * k / n) if n >= MIN_RECENT else float("nan") for n, k in (recent[p] for p in pairs)]
    began = at_start(L, df, asof, store, code, pairs)
    start = [(100 * began[p][1] / began[p][0]) if began.get(p, (0, 0))[0] >= MIN_RECENT else float("nan")
             for p in pairs]
    s_from, s_to = start_window(asof)
    sline = store_line(L, df, asof, store, code)
    import snapshots_a4 as A4
    import salespeople as SP
    import portfolio_pdf as PP
    keep = (A4.MARGIN, A4.CONTENT_W, PP.PAD_Y)
    A4.MARGIN = A4.PRINT_MARGIN
    A4.CONTENT_W = A4.PAGE_W - 2 * A4.MARGIN
    try:
        W = A4.CONTENT_W
        sh = A4._Sheet(store, pd.Timestamp(asof), "", bounded=False, footer=True)
        sh.put(A4._heading(W, f"{store} — add-ons: what to offer, who to practise with",
                           f"compared with the top third of {region} stores · a line shows only if the gap was there "
                           f"in both Apr 2025 – Feb 2026 and Mar – Dec 2026"), gap=20)
        sh.put(SP._band(W, "1 · Offer these more", "your 5 most important add-ons · all numbers = of every 100 bills "
                        "with that outfit, how many also had the add-on · last 4 wks = 28 days to "
                        f"{asof_t:%d %b} · at start = {s_from:%d %b} – {s_to:%d %b}"), gap=12)
        disp = pd.DataFrame({"WHEN A CUSTOMER BUYS": lag.anchor.values, "ALSO OFFER": [short(x) for x in lag.addon],
                             "LAST 4 WKS": [round(v, 1) for v in last4],
                             "AT START": [round(v, 1) for v in start],
                             "TARGET": (100 * lag.tg2).round(1).values})
        m = PP._measure_table(disp, num=("LAST 4 WKS", "AT START", "TARGET"), num_dp=1, font_px=26, header_px=23)
        sh.put(PP._render_chunk(A4._widen(m, W), ["data"] * len(disp), list(range(len(disp)))), gap=10)
        notes = []
        if sline:
            notes.append((sline, A4._ft(24)[0], A4.SUB))
        if any(v != v for v in last4 + start):
            notes.append((f"— = too few bills (under {MIN_RECENT} with that outfit in those 28 days)",
                          A4._ft(21)[0], A4.SUB))
        if notes:
            sh.put(A4._text_block(W, notes), gap=16)
        if len(lead):
            sh.put(SP._lines(W, [("You lead the region on", '; '.join(
                f"{a} + {short(x)} ({100 * r:.0f} of 100)" for a, x, r in zip(lead.anchor, lead.addon, lead.r2)))],
                px=24), gap=26)
        women = sum(p['fl'] == 'Women' for p in pick)
        who_from = (f"{len(pick) - women} from the men's floor, {women} from the women's" if women
                    else "from the men's floor")
        sh.put(SP._band(W, "2 · This week, practise with",
                        who_from + " · who missed the most add-ons · NOW and AIM = of every 100 bills · "
                        f"90 days to Sun {week_end(asof):%d %b} · practice, not a score"), gap=12)
        if pick:
            tab = pd.DataFrame({
                "FLOOR": [p['fl'] for p in pick], "NAME": [p['who'] for p in pick],
                "PRACTISE": [f"Offer {short(p['x']).replace(' (women)', '').lower()} with every {p['a'].lower()}"
                             for p in pick],
                "NOW": [round(100 * p['rate']) for p in pick], "AIM": [round(100 * p['aim']) for p in pick]})
            m2 = PP._measure_table(tab, whole=("NOW", "AIM"), font_px=27, header_px=23)
            sh.put(PP._render_chunk(A4._widen(m2, W), ["data"] * len(tab), list(range(len(tab)))), gap=14)
        sh.put(A4._text_block(W, [("How to use: on Monday, tell each person their one add-on to offer this week. "
                                   "Next week's page shows their new number. Judge over three months, never one week.",
                                   A4._ft(22)[0], A4.SUB)]), gap=0)
        return sh.images()
    finally:
        A4.MARGIN, A4.CONTENT_W, PP.PAD_Y = keep


def swap_report(L, df, asof) -> pd.DataFrame:
    """#50: per store, the lines a start-at-target swap takes out and puts in (start vs target, of 100)."""
    P, _ = frozen()
    m = L.load_store_master()
    m = m[m["code"].astype(str).str.strip() != "nan"]
    name = dict(zip(m["code"].astype(str).str.strip().astype(float).astype(int), m["tableau_name"]))
    rows = []
    for code in sorted(P.code.unique()):
        if code not in name:
            continue
        store = name[code]
        before = lines(code)[0]
        gone = skip(L, df, asof, store, code)
        after = lines(code, gone)[0]
        b, a = list(zip(before.anchor, before.addon)), list(zip(after.anchor, after.addon))
        outs, ins = [p for p in b if p not in a], [p for p in a if p not in b]
        began = at_start(L, df, asof, store, code, list(dict.fromkeys(b + a)))
        tg = dict(zip(zip(P[P.code == code].anchor, P[P.code == code].addon), P[P.code == code].tg2))

        def say(p):
            n, k = began.get(p, (0, 0))
            return f"{p[0]} + {short(p[1])} ({100 * k / n:.1f} vs {100 * tg[p]:.1f}, {n} bills)" if n else \
                f"{p[0]} + {short(p[1])} (no bills vs {100 * tg[p]:.1f})"
        for i in range(max(len(outs), len(ins))):
            rows.append(dict(store=store, out=say(outs[i]) if i < len(outs) else "—",
                             into=say(ins[i]) if i < len(ins) else "— (list ran out)"))
        if not outs and not ins:
            rows.append(dict(store=store, out="no swap", into=""))
    return pd.DataFrame(rows)
