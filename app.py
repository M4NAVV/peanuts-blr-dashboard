"""
Peanuts (Manyavar) — Grand Kamraj Road, Bengaluru
Self-serve sales KPI dashboard.

Reads the daily sales export (published Google Sheet in production, local Excel
in development). Every viewer can choose which KPIs to see, switch the time
granularity (day → week → month → quarter → year), and compose their own layout
of charts in the "Build your view" tab. Auto-refreshes on a short cache TTL, so
updating the source sheet updates the dashboard with no redeploy.
"""

from __future__ import annotations

import os
import re

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

import festive as FEST
import loader as L
import portfolio_loader as PL
import report_names as RN
from imaging import table_to_png

st.set_page_config(
    page_title="VFL × Peanuts Retail — Sales Dashboard",
    # ★ 3 Nov 2026 (Manav: "change the favicon to our logo"): the peanutsretail.com tab icon — the symbol on green.
    page_icon=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "favicon.png"),
    layout="wide",
    initial_sidebar_state="auto",  # collapses on mobile, open on desktop
)

# --- Brand palette (Manyavar-ish maroon / gold) ---------------------------- #
MAROON = "#7A1F2B"
GOLD = "#C9A24B"
INK = "#2B2B2B"
SEQ = ["#7A1F2B", "#C9A24B", "#A8434F", "#E0C07A", "#5B6770", "#9AA5AD", "#3F5765",
       "#D98C5F", "#6B8E7F", "#B0454A"]

st.markdown(
    f"""
    <style>
      .stApp {{ background: #FAF7F2; }}
      h1, h2, h3 {{ color: {MAROON}; }}
      [data-testid="stMetricValue"] {{ color: {MAROON}; font-weight: 700; }}
      [data-testid="stMetricLabel"] {{ color: {INK}; }}
      div[data-testid="stMetric"] {{
        background: #FFFFFF; border: 1px solid #ECE4D6; border-radius: 12px;
        padding: 14px 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.04);
      }}

      /* ---- Top navigation: EVERY section as a pill, wrapped over rows ----
         Manav, 21 Aug: "remove that more option for the tabs, and make all the
         tabs come in the screen itself." A hidden section is a section nobody
         opens; twelve of the twenty-five lived behind a popover. They now wrap
         onto as many rows as they need. */
      [data-testid="stButtonGroup"] {{
        margin: 16px 0 !important;
        display: flex !important; flex-wrap: wrap !important; gap: 6px !important;
      }}
      [data-testid^="stBaseButton-segmented_control"] {{
        border-radius: 999px !important; padding: 4px 12px !important;
        font-weight: 600 !important; font-size: 0.78rem !important;
        white-space: nowrap !important; min-height: 34px !important;
        color: {MAROON} !important; background: #FFFFFF !important;
        border: 1px solid #ECE4D6 !important; transition: all .12s ease;
      }}
      [data-testid^="stBaseButton-segmented_control"] p {{
        color: {MAROON} !important; white-space: nowrap !important; font-size: 0.78rem !important;
      }}
      [data-testid^="stBaseButton-segmented_control"]:hover {{
        background: #FBEFEA !important; border-color: {MAROON} !important;
      }}
      [data-testid="stBaseButton-segmented_controlActive"] {{
        background: {MAROON} !important; border-color: {MAROON} !important;
        box-shadow: 0 1px 4px rgba(122,31,43,.28);
      }}
      [data-testid="stBaseButton-segmented_controlActive"] p {{ color: #FFFFFF !important; }}



      /* ---- Mobile responsiveness (phones / narrow screens) ---- */
      @media (max-width: 640px) {{
        /* Let column rows wrap instead of squishing side by side */
        [data-testid="stHorizontalBlock"] {{ flex-wrap: wrap !important; }}
        [data-testid="stHorizontalBlock"] > div {{
          min-width: 46% !important; flex: 1 1 46% !important;
        }}
        /* Tighter page padding + smaller headings on mobile */
        .block-container {{ padding: 0.6rem 0.7rem !important; }}
        [data-testid="stMetricValue"] {{ font-size: 1.15rem !important; }}
        [data-testid="stMetricLabel"] {{ font-size: 0.72rem !important; }}
        div[data-testid="stMetric"] {{ padding: 8px 10px; }}
        h1 {{ font-size: 1.4rem !important; }}
        h2, h3 {{ font-size: 1.1rem !important; }}
        .stTabs [data-baseweb="tab"] {{ padding: 6px 8px; font-size: 0.8rem; }}
      }}
    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------------------------------- #
# Data loading (cached). The sheet is refreshed once a day (morning re-import),
# so we cache for 6h — after the first load everyone gets it instantly — and
# expose a manual "Refresh" button + a "data as of" timestamp for on-demand
# updates. This avoids re-downloading the ~265k-row sheet on a short TTL.
# --------------------------------------------------------------------------- #
def _clear_quick_caches():
    """Every Refresh button empties the short-lived caches too, so 'refresh' always means fresh."""
    import master_lookup, validation
    master_lookup.clear_cache()
    validation.clear_cache()


@st.cache_data(ttl=21600, show_spinner="Loading sales data… (first load ~10s)")
def _load_cached():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    # ★ The night's VFL figures come from PEANUTS TOTAL (28 Sep), so the
    # portfolio frame is handed over from its own cache rather than downloaded
    # a second time. If it cannot load, the VFL page still loads without it.
    # ★ BOTH SHEETS AT ONCE (30 Oct 2026). The bill sheet used to wait for the portfolio sheet; each is mostly
    # Google generating a CSV (~8-9 s), so the bill sheet now downloads on a helper thread while the portfolio one
    # loads. If that early download fails for ANY reason it is discarded and `load_data` reads the sheet itself,
    # exactly as before — same retry, same error on screen. At worst it is as slow as it was; never more fragile.
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=1) as _ex:
        _raw_f = _ex.submit(L._read_raw)
        try:
            _pf = _load_portfolio_cached()[0]
        except Exception:
            _pf = None
        try:
            _raw = _raw_f.result()
        except Exception:
            _raw = None
    df = L.load_data(pf=_pf, raw=_raw)
    # Carried out of the cache explicitly; attrs are not guaranteed to survive it.
    return (df, datetime.now(ZoneInfo("Asia/Kolkata")),
            df.attrs.get("provisional_date"),
            df.attrs.get("provisional_from"),
            df.attrs.get("provisional_estimated") or [])



# --------------------------------------------------------------------------- #
# ★ A PROGRESS BAR, BECAUSE SILENCE READS AS A HANG (Manav, 11 Sep: "ADD A
# PROGRESS BAR so its clear that the reports are generating"). A pack is ~35s
# here and a couple of minutes on the Space's two vCPUs; `st.spinner` shows the
# same frame throughout, so there is nothing to tell a slow report from a dead
# one. This names what is being built and how far along it is.
# --------------------------------------------------------------------------- #
class _ReportProgress:
    """Moves a bar across the reports picked, and within the long one.

    `step(label)` advances one report. `sub(label, done, total)` is handed to
    `portfolio_pdf.build` so the pack's own six pieces move the bar too —
    without it the bar would sit still for the thirty seconds that pack takes,
    which is the whole problem being fixed.
    """

    def __init__(self, total: int):
        self.total = max(int(total), 1)
        self.i = 0
        self.label = ""
        self.bar = st.progress(0.0, text="Starting…")

    def _show(self, frac: float, text: str):
        self.bar.progress(min(max(frac, 0.0), 1.0), text=text)

    def step(self, label: str):
        self.label = label
        self._show(self.i / self.total,
                   f"{label}…  ({self.i + 1} of {self.total})")
        self.i += 1

    def sub(self, label, done, total):
        # progress WITHIN the current report, scaled into its own slice
        base = (self.i - 1) / self.total
        self._show(base + (done / max(total, 1)) / self.total,
                   f"{self.label} — {label}…  ({self.i} of {self.total})")

    def done(self, text="Done"):
        self._show(1.0, text)
        self.bar.empty()


def get_data() -> pd.DataFrame:
    return _load_cached()[0]


def vfl_provisional_date():
    """The day VFL data came from the night fill rather than the sheet, if any."""
    try:
        return _load_cached()[2]
    except Exception:
        return None


def data_loaded_at():
    """When the currently-cached data was fetched (IST)."""
    return _load_cached()[1]


def inr(x: float) -> str:
    """Compact Indian rupees: Cr / L / K."""
    if x is None or pd.isna(x):
        return "—"
    x = float(x)
    if abs(x) >= 1e7:
        return f"₹{x/1e7:.2f} Cr"
    if abs(x) >= 1e5:
        return f"₹{x/1e5:.2f} L"
    if abs(x) >= 1e3:
        return f"₹{x/1e3:.1f} K"
    return f"₹{x:,.0f}"


def fmt_in(x, dec: int = 2) -> str:
    """Indian digit grouping (1,69,709.00) with fixed decimals."""
    if x is None or pd.isna(x):
        return ""
    neg = x < 0
    x = abs(float(x))
    s = f"{x:.{dec}f}"
    intpart, _, frac = s.partition(".")
    if len(intpart) > 3:
        head, tail = intpart[:-3], intpart[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        intpart = head + "," + tail
    out = intpart + ("." + frac if dec else "")
    return ("-" if neg else "") + out


def fmt_metric(value: float, is_money: bool) -> str:
    if pd.isna(value):
        return "—"
    if is_money:
        return inr(value)
    if value >= 1000 or float(value).is_integer():
        return f"{value:,.0f}"
    return f"{value:,.2f}"


# --------------------------------------------------------------------------- #
# Custom KPI cards (big number + YoY badge + inline SVG sparkline)
# --------------------------------------------------------------------------- #
def _sparkline_svg(values, w=118, h=34, color=GOLD) -> str:
    vals = [float(v) for v in (values or []) if v is not None and not pd.isna(v)]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1.0
    n = len(vals)
    pts = [f"{i/(n-1)*w:.1f},{h - ((v-lo)/rng)*(h-6) - 3:.1f}" for i, v in enumerate(vals)]
    poly = " ".join(pts)
    area = f"0,{h} " + poly + f" {w},{h}"
    last_x, last_y = pts[-1].split(",")
    return (
        f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'style="overflow:visible">'
        f'<polygon points="{area}" fill="{color}22"/>'
        f'<polyline points="{poly}" fill="none" stroke="{color}" '
        f'stroke-width="1.6" stroke-linejoin="round"/>'
        f'<circle cx="{last_x}" cy="{last_y}" r="2.4" fill="{color}"/></svg>'
    )


def kpi_card(label, value, delta_pct=None, spark=None, hero=False) -> str:
    """HTML for one KPI card: label, big value, YoY badge, optional sparkline."""
    delta_html = "&nbsp;"
    if delta_pct is not None and not pd.isna(delta_pct):
        up = delta_pct >= 0
        color = "#1B7F3B" if up else "#C0143C"
        arrow = "▲" if up else "▼"
        delta_html = (
            f'<span style="color:{color};font-weight:700;font-size:.82rem;">'
            f'{arrow} {abs(delta_pct):.1f}%</span>'
            f'<span style="color:#9a9a9a;font-weight:500;font-size:.72rem;"> YoY</span>'
        )
    spark_html = _sparkline_svg(spark) if spark is not None else ""
    val_size = "2.0rem" if hero else "1.5rem"
    minh = "112px" if hero else "96px"
    return (
        f'<div style="background:#fff;border:1px solid #ECE4D6;border-radius:14px;'
        f'padding:14px 16px;box-shadow:0 1px 4px rgba(0,0,0,.05);min-height:{minh};'
        f'display:flex;flex-direction:column;justify-content:space-between;">'
        f'<div style="color:#6b6b6b;font-size:.78rem;font-weight:600;'
        f'text-transform:uppercase;letter-spacing:.03em;">{label}</div>'
        f'<div style="color:{MAROON};font-size:{val_size};font-weight:800;'
        f'line-height:1.15;margin:4px 0;">{value}</div>'
        f'<div style="display:flex;justify-content:space-between;align-items:flex-end;'
        f'gap:8px;">{delta_html}{spark_html}</div></div>'
    )


def stat_card(title, rows) -> str:
    """A titled card with several label→value rows (colored)."""
    body = "".join(
        f'<div style="display:flex;justify-content:space-between;align-items:center;'
        f'padding:4px 0;">'
        f'<span style="color:#6b6b6b;font-size:.86rem;">{lbl}</span>'
        f'<span style="color:{col};font-weight:800;font-size:1.02rem;'
        f'font-variant-numeric:tabular-nums;">{val}</span></div>'
        for lbl, val, col in rows)
    return (
        f'<div style="background:#fff;border:1px solid #ECE4D6;border-radius:14px;'
        f'padding:14px 16px;box-shadow:0 1px 4px rgba(0,0,0,.05);min-height:158px;">'
        f'<div style="color:{MAROON};font-weight:700;font-size:.78rem;'
        f'text-transform:uppercase;letter-spacing:.03em;margin-bottom:8px;'
        f'border-bottom:1px solid #EFE7D8;padding-bottom:7px;">{title}</div>'
        f'{body}</div>')


GRN_TXT, RED_TXT = "#137a3a", "#C0143C"


# The client's workbook palette, sampled off their reference PDF — the same
# constants the report PDFs use (see portfolio_pdf.py).
WB_HDR_BG, WB_INK = "#DAEEF3", "#000000"
WB_TOTAL, WB_NEG, WB_GRID = "#FFFF00", "#FF0000", "#9AA0A6"
# GD/Brand/Loc/Average sheets colour every total tier the same yellow; the VFL
# sheets grade them instead.
WB_ROWS = {"subtotal": WB_TOTAL, "grand": WB_TOTAL,
           "storetotal": WB_TOTAL, "block": WB_TOTAL, "loctotal": WB_TOTAL,
           # A store shown as its comparable and non-comparable halves: tinted a
           # step under the header blue, so the pair reads as detail belonging to
           # the total beneath it rather than as two more stores.
           "split": "#EDF6F9",
           # LIKE TO LIKE / NO L2L — the sheet's summary of itself, and the
           # figure page 1 prints. Header blue, not a third yellow, so it does
           # not read as one more total in a column of them.
           "summary": WB_HDR_BG}
WB_ROWS_VFL = {"storetotal": "#FDE9D9", "subtotal": "#95B3D7",
               "loctotal": "#92D050", "block": "#92D050", "grand": WB_TOTAL,
               # The like-to-like halves and the sheet's own summary of itself,
               # in this sheet's palette rather than the portfolio's: a pale
               # step under the store-total blue, so the pair reads as detail
               # belonging to the total beneath it, and header blue for the
               # footer so it is not mistaken for one more total.
               "split": "#DCE6F1", "summary": WB_HDR_BG}


def styled_report_html(disp, money_cols=(), pct_cols=(), sign_cols=(),
                       row_types=None, font_px=12.5, full_width=True,
                       compact=False, palette="workbook"):
    """Compact, high-contrast HTML table built with INLINE styles (so colors
    always render in Streamlit): tabular right-aligned numbers, shaded
    subtotals/totals, and negatives in red.

    Colours are the client's own, sampled off their GROWTH DEGROWTH workbook
    print, so the dashboard and the report PDFs read as one document rather than
    two systems that happen to share numbers. `palette="vfl"` selects the graded
    tiers their VFL sheets use instead of the flat yellow of the GD sheets.

    Headers always wrap onto multiple lines (never truncated), so columns size to
    their data rather than to a long header — keeping every report compact and
    readable at full font. `compact=True` adds extra width-savers for the very
    wide sheets (tighter padding + whole-rupee money on the 16-column Gender G/D
    detail) so they fit one screen without shrinking the font."""
    money, pct, sign = set(money_cols), set(pct_cols), set(sign_cols)
    cols = list(disp.columns)
    money_dp = 0 if compact else 2
    th_pad = "6px 6px" if compact else "8px 10px"
    td_pad = "3px 7px" if compact else "5px 10px"

    def align(c):
        return "right" if (c in money or c in pct) else "left"

    tiers = WB_ROWS_VFL if palette == "vfl" else WB_ROWS
    ths = "".join(
        f'<th style="background:{WB_HDR_BG};color:{WB_INK};font-weight:700;'
        f'font-size:{font_px - 1:.0f}px;text-transform:uppercase;letter-spacing:.01em;'
        f'padding:{th_pad};text-align:center;position:sticky;top:0;'
        f'line-height:1.15;white-space:normal;vertical-align:bottom;'
        f'border:1px solid {WB_GRID};">{c}</th>'
        for c in cols)

    trs = []
    for i in range(len(disp)):
        t = row_types[i] if row_types is not None else "store"
        # White body, no zebra — the workbook relies on the grid, not banding.
        rbg = tiers.get(t, "#FFFFFF")
        fw = "700" if t in tiers else "500"
        tds = []
        for c in cols:
            v = disp.iloc[i][c]
            if c in money:
                txt = fmt_in(v, money_dp) if pd.notna(v) else "—"
            elif c in pct:
                txt = f"{v:,.2f}%" if pd.notna(v) else "—"
            else:
                txt = "" if (isinstance(v, float) and pd.isna(v)) else str(v)
            # Negatives are red TEXT, not a red fill. On screen a solid fill
            # fights the total-row shading and reads as a block of alarm; the
            # figures are what matter, so the colour goes on them.
            cbg, color, cfw = rbg, WB_INK, fw
            if c in sign and pd.notna(v):
                try:
                    if float(v) < 0:
                        color, cfw = WB_NEG, "700"
                except (TypeError, ValueError):
                    pass
            tds.append(
                f'<td style="padding:{td_pad};text-align:{align(c)};color:{color};'
                f'font-weight:{cfw};background:{cbg};border:1px solid {WB_GRID};'
                f'white-space:nowrap;font-variant-numeric:tabular-nums;">{txt}</td>')
        trs.append(f"<tr>{''.join(tds)}</tr>")

    # Always size the table to its content (width:auto) so column widths depend
    # only on the data, never on the container — no stretching / no dead
    # whitespace inside columns when the page is wide or zoomed out. `full_width`
    # only controls whether we add the horizontal-scroll wrapper.
    table = (
        f'<table style="border-collapse:collapse;width:auto;'
        f'font-family:Inter,-apple-system,Segoe UI,sans-serif;font-size:{font_px}px;">'
        f'<thead><tr>{ths}</tr></thead><tbody>{"".join(trs)}</tbody></table>')
    if not full_width:
        return table
    return (f'<div style="overflow-x:auto;max-width:100%;border:1px solid {WB_GRID};'
            f'border-radius:4px;display:inline-block;">{table}</div>')


def render_fit_to_screen(table_html, panel_h=600):
    """A single button that opens the table in native browser full screen,
    auto-scaled to fit — no scrollbars, nothing cut off. The full-screen area
    holds only the table (the button is outside it), so a screenshot is clean.
    Esc exits, browser-native — no on-screen controls."""
    doc = f"""
    <button id="fsbtn" style="padding:9px 18px;border:0;border-radius:8px;
            background:{MAROON};color:#fff;font-weight:700;font-size:14px;cursor:pointer;
            font-family:Inter,Segoe UI,sans-serif;margin:0 0 10px;">
      ⛶ Open in full screen
    </button>
    <div id="stage" style="width:100%;height:{panel_h}px;overflow:hidden;background:#fff;
         display:flex;justify-content:center;align-items:flex-start;">
      <div id="fittable" style="transform-origin:top center;">{table_html}</div>
    </div>
    <script>
      var stage=document.getElementById('stage'),
          t=document.getElementById('fittable'),
          btn=document.getElementById('fsbtn');
      function fit() {{
        t.style.transform='scale(1)';
        var s=Math.min(stage.clientWidth/t.scrollWidth,
                       stage.clientHeight/t.scrollHeight);
        t.style.transform='scale('+Math.min(s,2.6)+')';
      }}
      btn.onclick=function(){{
        var req=stage.requestFullscreen||stage.webkitRequestFullscreen;
        if(req) req.call(stage);
      }};
      function onFs(){{
        var on=(document.fullscreenElement||document.webkitFullscreenElement)===stage;
        stage.style.height=on?'100vh':'{panel_h}px';
        stage.style.alignItems=on?'center':'flex-start';
        setTimeout(fit,30); setTimeout(fit,150);
      }}
      document.addEventListener('fullscreenchange',onFs);
      document.addEventListener('webkitfullscreenchange',onFs);
      window.addEventListener('resize',fit);
      window.addEventListener('load',fit);
      setTimeout(fit,50); setTimeout(fit,300);
    </script>"""
    components.html(doc, height=panel_h+58, scrolling=False)


def _fmt_cell_money(v):
    return fmt_in(v, 2) if pd.notna(v) else "—"


def _fmt_cell_pct(v):
    return f"{v:,.2f}%" if pd.notna(v) else "—"


# st.dataframe serializes to Arrow via pyarrow, which can segfault on object
# columns holding non-primitive Python values. Route every st.dataframe through
# this: it str-casts ONLY columns that actually contain such values, leaving
# clean numeric/string frames (and their column_config formatting) untouched.
_st_dataframe = st.dataframe


def _arrow_safe(df):
    if not isinstance(df, pd.DataFrame):
        return df  # Stylers etc. — leave as-is
    out = None
    for c in df.columns:
        if df[c].dtype == object:
            col = df[c]
            ok = col.map(lambda v: v is None or isinstance(v, (str, int, float, bool)))
            if not bool(ok.all()):
                if out is None:
                    out = df.copy()
                out[c] = col.astype(str)
    return out if out is not None else df


def _safe_dataframe(data, **kwargs):
    _st_dataframe(_arrow_safe(data), **kwargs)


# =========================================================================== #
# PORTFOLIO MODE — breadth layer (all 63 stores, sales-only)
# A self-contained render path so the VFL (depth) code below stays untouched.
# =========================================================================== #
@st.cache_data(ttl=21600, show_spinner="Loading portfolio sales…")
def _load_portfolio_cached():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    df = PL.load_portfolio()
    # Carried out of the cache explicitly rather than read off df.attrs, which
    # is not guaranteed to survive caching.
    return (df, datetime.now(ZoneInfo("Asia/Kolkata")),
            df.attrs.get("provisional_date"))


@st.cache_data(ttl=3600, show_spinner=False)
def _festive_windows():
    """The dated festivals, cached for an hour — the tab changes once a year,
    and this must not be fetched on every rerun of the page."""
    return FEST.festive_windows()


def _festive_tab(df, *, vfl: bool):
    """The festive run-up sheets, on whichever feed the page is showing.

    Same windows, same columns, same arithmetic in both modes — only the store
    list and the groupings differ, because the VFL feed knows brand lines and
    the portfolio feed knows parents.
    """
    st.subheader("🪔 Festive run-up")
    st.caption(
        "The last N days **ending on the festival**, this year against last — "
        "Puja and Diwali move about three weeks a year, so a calendar window "
        "compares the run-up with something that is not one. Dates come from "
        "the **ImpFestiveDates** tab. Last year is **truncated to the same "
        "elapsed days**, so the comparison is like for like; `LY FULL` is the "
        "whole of last year's window, the season's target.")

    windows = _festive_windows()
    if FEST.last_problem():
        st.warning(f"Festive dates: {FEST.last_problem()}")
    if not windows:
        st.info("No dated festival with a tenure was found in the sheet.")
        return

    labels = [f"{w.festival} · {w.tenure} days · ends {w.ty_end:%d %b %Y}" for w in windows]
    pick = st.radio("Window", labels, horizontal=True, key=f"fest_pick_{vfl}")
    w = windows[labels.index(pick)]
    st.markdown(f"**{w.basis()}**")
    if not w.started:
        st.info("This year's window has not opened yet, so only last year's "
                "columns carry figures. It fills day by day once it starts.")

    f = FEST.vfl_figures(df, w) if vfl else FEST.store_figures(df, w)
    sales = (df.groupby("date")[L.COL_AMOUNT].sum() if vfl
             else df.groupby("date")["sales"].sum())
    money = list(FEST._MONEY_COLS)
    sheets = [("Growth / Degrowth", *FEST.gd_report(f)),
              ("Brand wise", *FEST.brand_report(f)),
              ("Location wise", *FEST.location_report(f))]
    for title, disp, types in sheets:
        st.markdown(f"##### {FEST.sheet_title(w, title.upper())}")
        st.markdown(styled_report_html(disp, money_cols=money, row_types=types,
                                       compact=True),
                    unsafe_allow_html=True)

    with st.expander(f"Day by day — {w.tenure} days to {w.festival}"):
        st.markdown(styled_report_html(FEST.day_ladder(sales, w),
                                       money_cols=["Amount", "Running Total",
                                                   "Amount ", "Running Total "],
                                       compact=True),
                    unsafe_allow_html=True)

    if st.button("🧾 Generate PDF", key=f"fest_pdf_{vfl}", type="primary"):
        with st.spinner("Building…"):
            try:
                name, payload = FEST.build_festive_pdf(df, w, vfl=vfl)
                # ★ the house file name (10 Nov 2026) — the workbook sheets, not the bot's run-up pack, so no code
                name = RN.plain(f"Festive sheets{' VFL' if vfl else ''} ({w.festival} {w.tenure})",
                                pd.to_datetime(df["date"]).max(), name)
                st.session_state[f"fest_out_{vfl}"] = (name, payload)
            except Exception as e:                      # surface, don't crash tab
                st.session_state[f"fest_out_{vfl}"] = None
                st.error(f"Could not build: {e}")
    out = st.session_state.get(f"fest_out_{vfl}")
    if out:
        st.download_button("⬇ Download", out[1], file_name=out[0],
                           mime="application/pdf")


def _open_store_count() -> int | None:
    """Stores the master says are trading — the estate the feed should carry."""
    try:
        import loader as _L
        m = PL.store_master().dropna(subset=["code"])
        shut = _L.closed_map()
        today = pd.Timestamp.today().normalize()
        return int(sum(1 for c in m["code"].astype(int)
                       if not (c in shut and pd.Timestamp(shut[c]) <= today)))
    except Exception:
        return None


def _gate(df, kind, *, date_col, store_col, value_col, expect_stores=None):
    """Refuse to serve a feed that is not fit, and say why on screen.

    The override exists because a check can be wrong, and a wrong check must
    not take the dashboard away from the team. It is deliberate, it is visible,
    and the numbers are labelled unvalidated while it is on.
    """
    import validation
    rep = validation.validate_cached(df, kind, date_col=date_col, store_col=store_col,
                                     value_col=value_col, expect_stores=expect_stores)
    if rep.problems:
        st.error("**This data does not look right, so it is not being shown.**")
        for p in rep.problems:
            st.markdown(f"- {p}")
        st.caption(f"What arrived: {rep.summary()}"
                   + (f" · last good load: {rep.baseline['rows']:,} rows through "
                      f"{rep.baseline['max_date']}" if rep.baseline else ""))
        # ★ THE RECOVERY HAS TO BE ON THE REFUSAL SCREEN (Manav, 29 Aug). The
        # feed is cached for six hours, and `st.stop()` below halts the script
        # 165 lines before the sidebar's "Refresh data now" button is created —
        # so a source that had ALREADY been fixed still showed the old refusal,
        # with no control on screen able to clear the cache. A gate that
        # refuses must offer the retry, or it holds the dashboard shut for six
        # hours after the problem is gone.
        st.caption("Fixed the source already? The feed is cached for 6 hours — "
                   "reload it here.")
        if st.button("🔄 Re-read the feed now", key=f"gate_reload_{kind}"):
            _load_cached.clear()
            _load_portfolio_cached.clear()
            _clear_quick_caches()
            st.rerun()
        if not st.checkbox("Show it anyway (numbers are unverified)",
                           key=f"override_{kind}"):
            st.stop()
        st.warning("Showing unverified data — treat every figure as suspect.")
    for w in rep.warnings:
        st.warning(w)
    return rep


def _cr(x) -> str:
    return f"₹{(x or 0) / 1e7:,.2f} Cr"


# ★ 6 Nov 2026 (Manav: "make excel builder the landing page for both VFL and portfolio"): first in the list = where
# the page opens (pf_active_nav starts at _PF_TABS[0]); the VFL list below does the same.
# ★ 25 Dec 2026: "Staff today" (staff_today.py) is on the page only once its Space secret exists.
_PF_TABS = ["🧮 Excel Builder", *([__import__("staff_today").LABEL] if __import__("staff_today").on() else []), "📈 MW Data", "🧾 GD Sheet", "🏷️ Brand-wise GD", "🗺️ Loc-wise GD",
            "📐 Average", "📊 Executive", "📋 MTD / YTD Report", "📉 Degrowth",
            "🎯 Day Targets", "🥧 Contribution", "📆 Weekday vs Weekend",
            "🏙️ City-wise G/D", "🏬 Stores",
            "📅 Monthly", "🗓️ Day calendar", "🧾 Samir Report",
            "🕒 Afternoon Sales", "📄 REPORTS PDF", "📣 Socials"]


# ================= Afternoon sales (26 Oct 2026) ================= #
# The 3:30 figures the back office types into the `afternoonsales` tab, drawn as the same seven pictures that go
# to the directors on WhatsApp when SEND is ticked — one drawing module (`afternoon_sale.py`) serves both.
@st.cache_data(ttl=120, show_spinner=False)
def _afternoon_read():
    import afternoon_sale as AS
    return AS._fetch(AS.AFTERNOON_GID), AS._fetch(AS.STOREMASTER_GID)


@st.cache_data(show_spinner=False, max_entries=4)
def _afternoon_pngs(tab, master):
    import tempfile
    from pathlib import Path as _P
    import afternoon_sale as AS
    d = AS.parse(tab, master)
    with tempfile.TemporaryDirectory() as t:
        files = AS.build(d, _P(t))
        return [(AS.shown_name(n, words, d.date), words, p.read_bytes())
                for n, (_, words, p) in enumerate(files, 1)]


def _afternoon_tab():
    import datetime as _dt
    import afternoon_sale as AS
    st.subheader("Afternoon sales")
    st.caption("The 3:30 figures from the `afternoonsales` tab, drawn as the seven pictures the directors get on "
               "WhatsApp when SEND is ticked. Download all seven as one zip below.")
    if st.button("🔄 Read the sheet again", key="aft_refresh"):
        _afternoon_read.clear()
    try:
        tab, master = _afternoon_read()
        d = AS.parse(tab, master)
    except Exception as e:                      # a bad sheet must say why, never show an empty page
        st.error(f"**The afternoon tab could not be read.** {e}")
        return
    today = _dt.datetime.now(AS.IST).date()
    open_codes = [c for c in d.sale if c not in d.closed]
    filled = [c for c in open_codes if d.sale.get(c) is not None]
    vfl = [c for v in AS.VFL.values() for c, _, _ in v if c not in d.closed]
    tgts = [c for c in vfl if d.target.get(c)]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Date in the sheet", f"{d.date:%d %b %Y}")
    c2.metric("Time taken", d.taken or "—")
    c3.metric("Stores filled", f"{len(filled)} of {len(open_codes)}")
    c4.metric("VFL targets", f"{len(tgts)} of {len(vfl)}")
    if d.date != today:
        st.warning(f"These are the figures for **{d.date:%d %b %Y}** — today's ({today:%d %b %Y}) have not been "
                   "entered yet.")
    missing = [c for c in open_codes if d.sale.get(c) is None]
    if missing and filled:
        st.info("Not received yet (shown as — and left out of the totals): " + ", ".join(map(str, missing)))
    if not filled:
        st.info("No sales typed in the tab yet — nothing to draw.")
        return
    with st.spinner("Drawing the seven pictures (about half a minute the first time)…"):
        try:
            pngs = _afternoon_pngs(tab, master)
        except Exception as e:
            st.error(f"**The pictures could not be drawn.** {type(e).__name__}: {e}")
            return
    st.download_button("⬇️ Download all 7 as a zip", AS.zip_bytes([(n, b) for n, _, b in pngs]),
                       file_name=RN.plain("AFT · Afternoon sale", d.date, ".zip"), mime="application/zip",
                       type="primary", key="aft_zip")
    tabs = st.tabs([f"AFT {i}" for i in range(1, len(pngs) + 1)])
    for t, (name, words, png) in zip(tabs, pngs):
        with t:
            st.caption(words)
            st.image(png, width=760)
            st.download_button("⬇️ This picture", png, file_name=name, mime="image/png", key=f"aft_{name}")


# ★ Defined up here (10 Nov 2026): the Portfolio Excel Builder reads the alteration books too, and
# render_portfolio() runs before the rest of this file is reached.
@st.cache_data(ttl=86400, show_spinner=False)
def _tailoring_registry():
    """Which store folder holds which workbook. A store is added maybe twice a
    year, so this is walked once a day and not on every read."""
    import tailoring as TLR
    return TLR.registry()


@st.cache_data(ttl=3600, show_spinner=False)
def _tailoring():
    """Read every store's workbook, hourly.

    ★ ONLY WHAT CHANGED IS DOWNLOADED — Drive's own `modifiedTime` is the cache
    key, so a store that has not typed since the last read costs nothing. The
    stores enter bills through the day; an hour behind them is close enough,
    and a page load never waits on thirteen downloads."""
    import tailoring as TLR
    try:
        reg = _tailoring_registry()
    except Exception:
        reg = None                 # no credentials: load() says so properly
    return TLR.load(reg=reg)


def render_portfolio():
    try:
        pf_all, pf_at, pf_provisional = _load_portfolio_cached()
    except Exception as e:                      # the boundary — see `feed.py`
        st.error(f"**The portfolio data could not be loaded.** {e}")
        st.info("Nothing below would be trustworthy without it, so the page "
                "stops here. Fix the source and press R to reload.")
        st.stop()
    _gate(pf_all, "portfolio", date_col="date", store_col="code",
          value_col="sales", expect_stores=_open_store_count())

    # ---- Sidebar: portfolio brand + cascading sales-only filters ----
    st.sidebar.markdown(
        f'<div style="display:flex;align-items:center;gap:10px;margin:0 0 2px;">'
        f'<div style="width:38px;height:38px;border-radius:9px;background:{GOLD};'
        f'color:{MAROON};font-weight:800;font-size:20px;font-family:Georgia,serif;'
        f'display:flex;align-items:center;justify-content:center;flex:0 0 auto;">◎</div>'
        f'<div style="font-size:18px;font-weight:800;color:{MAROON};line-height:1.12;">'
        f'Whole Portfolio</div></div>', unsafe_allow_html=True)
    st.sidebar.caption(
        f"{pf_all['code'].nunique()} stores · {pf_all['brand'].nunique()} brands · "
        f"sales-only breadth view")
    # Always state the last day the data covers. Portfolio mode had no freshness
    # line at all, so a stale cache and a fresh one looked identical — the point
    # of the reliability audit's fourth finding, and how a missing night fill
    # went unnoticed.
    st.sidebar.caption(
        f"**Data through {pf_all['date'].max():%d %b %Y}** · "
        f"loaded {pf_at:%H:%M}")
    if pf_provisional is not None:
        # The latest day came from the night fill, before the morning paste.
        # Say so wherever it is used: a provisional figure that looks final is
        # the failure this whole pipeline exists to avoid.
        st.sidebar.warning(
            f"**{pf_provisional:%d %b}** is provisional — taken from the night "
            f"fill, not yet pasted or replaced by Tableau.")
    else:
        # A configured night fill that yields nothing is worth saying out loud:
        # it went dead once already when the tab's columns were rearranged, and
        # nothing on screen showed it.
        try:
            import night_fill as _NF
            if _NF.last_problem():
                st.sidebar.caption(f"Night fill not used — {_NF.last_problem()}.")
        except Exception:
            pass

    min_d, max_d = pf_all["date"].min().date(), pf_all["date"].max().date()
    st.sidebar.markdown("#### 📅 Date")
    start_d = st.sidebar.date_input("From", value=min_d, min_value=min_d,
                                    max_value=max_d, key="pf_from")
    end_d = st.sidebar.date_input("To", value=max_d, min_value=min_d,
                                  max_value=max_d, key="pf_to")
    if start_d > end_d:                 # tolerate an inverted pick, don't blank out
        st.sidebar.warning("From is after To — showing the range flipped.")
        start_d, end_d = end_d, start_d

    # Scope: quickly focus on VFL vs the rest (the user's core ask).
    scope = st.sidebar.radio("Scope", ["All brands", "VFL only", "Non-VFL only"],
                             key="pf_scope", horizontal=False)
    _pool = pf_all
    if scope == "VFL only":
        _pool = _pool[_pool["is_vfl"]]
    elif scope == "Non-VFL only":
        _pool = _pool[~_pool["is_vfl"]]

    with st.sidebar.expander("🧭 Region", expanded=False):
        sel_region = st.multiselect(
            "Region", sorted(_pool["region"].dropna().unique()), default=[],
            key="pf_f_region")
    if sel_region:
        _pool = _pool[_pool["region"].isin(sel_region)]

    with st.sidebar.expander("🏬 Store", expanded=False):
        sel_city = st.multiselect(
            "City", sorted(_pool["city"].dropna().unique()), default=[],
            key="pf_f_city")
        _cpool = _pool[_pool["city"].isin(sel_city)] if sel_city else _pool
        sel_store = st.multiselect(
            "Store (location)", sorted(_cpool["location"].dropna().unique()),
            default=[], key="pf_f_store")

    with st.sidebar.expander("🏷️ Brand", expanded=False):
        sel_brand = st.multiselect(
            "Brand", sorted(_pool["brand"].dropna().unique()), default=[],
            key="pf_f_brand")

    with st.sidebar.expander("🌱 Growth / Degrowth", expanded=False):
        sel_gd = st.multiselect("Growth / Degrowth", ["Growing", "De-Growing"],
                                 default=[], key="pf_f_gd")
        st.caption("Stores whose YTD sales are up / down vs last year "
                   "(takeover-anchored, as of the date picker end).")

    if st.sidebar.button("↺ Reset portfolio filters"):
        for _k in ["pf_scope", "pf_f_region", "pf_f_city", "pf_f_store",
                   "pf_f_brand", "pf_f_gd"]:
            st.session_state.pop(_k, None)
        st.rerun()

    st.sidebar.markdown("---")
    st.sidebar.caption(f"Portfolio data loaded {pf_at:%d %b %Y, %I:%M %p} IST")
    if st.sidebar.button("🔄 Refresh portfolio data"):
        _load_portfolio_cached.clear()
        # Report TD reads the VFL feed from this mode (South's last year lives
        # only there), so refreshing here has to clear that cache too — it is
        # the only refresh control this mode offers, and a button that silently
        # leaves half the data stale is worse than no button.
        _load_cached.clear()
        _clear_quick_caches()
        st.rerun()

    # ---- Apply category filters ----
    pf = _pool
    if sel_city:
        pf = pf[pf["city"].isin(sel_city)]
    if sel_store:
        pf = pf[pf["location"].isin(sel_store)]
    if sel_brand:
        pf = pf[pf["brand"].isin(sel_brand)]
    if sel_gd:
        _yoy = PL.store_yoy(pf, kind="YTD", asof=pd.Timestamp(end_d))
        keep = set()
        if "Growing" in sel_gd:
            keep |= set(_yoy.loc[_yoy["growth"] > 0, "code"])
        if "De-Growing" in sel_gd:
            keep |= set(_yoy.loc[_yoy["growth"] < 0, "code"])
        pf = pf[pf["code"].isin(keep)]

    asof = pd.Timestamp(end_d)

    # ---- Header + nav ----
    st.markdown(
        f"### 🌐 Whole-Portfolio View "
        f"<span style='font-size:.7em;color:#8a8a8a;'>· sales across all brands</span>",
        unsafe_allow_html=True)
    if "pf_active_nav" not in st.session_state:
        st.session_state["pf_active_nav"] = _PF_TABS[0]
    nav = st.segmented_control(
        "Section", _PF_TABS, key="pf_active_nav", label_visibility="collapsed")
    nav = nav or st.session_state["pf_active_nav"] or _PF_TABS[0]

    # ★ before the empty-filter check: the afternoon tab reads its own sheet, not the portfolio filters
    if nav == "🕒 Afternoon Sales":
        _afternoon_tab()
        return
    # ★ 2 Nov 2026: the social media manager page (socials_tab.py). It reads the social queue from GitHub, not the sales feed.
    if nav == "📣 Socials":
        import socials_tab
        socials_tab.render()
        return

    if nav == __import__("staff_today").LABEL:       # its own feed (Peanuts HR), behind its own passcode
        __import__("staff_today").render()
        return

    if pf.empty:
        st.info("No stores match the current filters.")
        return

    _money = ["Day Sales", "MTD LY", "MTD TY", "GD MTD Value",
              "YTD LY", "YTD TY", "GD YTD Value"]
    _pct = ["GD MTD %", "GD YTD %"]
    _sign = ["GD MTD Value", "GD MTD %", "GD YTD Value", "GD YTD %"]

    # ================= Samir Report ================= #
    if nav == "🧾 Samir Report":
        st.subheader("Samir report")
        st.caption(
            "The month in one card, per region — the workbook block, built from "
            "the feed and rebuilt every day. **East reads the portfolio, South "
            "reads the VFL feed**: South opened this April and has no last year "
            "in the portfolio sheet, so its comparison exists only there.")
        import month_brief as MB
        try:
            _both = MB.build(L, PL, get_data(), pf_all)
            _east = MB.build(L, PL, get_data(), pf_all, only="East")
            _south = MB.build(L, PL, get_data(), pf_all, only="South")
        except Exception as e:
            st.error(f"Could not build the card: {e}")
        else:
            st.image(_both[1], use_container_width=True)
            c1, c2 = st.columns(2)
            # ★ ONE BUILD, THREE IMAGES. Each download comes from the same call
            # that drew what is on screen, so a region card cannot disagree with
            # the pair above it.
            c1.download_button("⬇ East & NE  (PNG)", _east[1],
                               file_name=RN.plain("Samir card, the month, East & NE", PL.as_of(pf_all), ".png"),
                               mime="image/png", use_container_width=True)
            c2.download_button("⬇ South  (PNG)", _south[1],
                               file_name=RN.plain("Samir card, the month, South", PL.as_of(pf_all), ".png"),
                               mime="image/png", use_container_width=True)
            st.caption(
                "ℹ️ **Mtd G/D compares the same days**, not this month against "
                "the whole of last — two days of September against thirty would "
                "read South at -94.87% where it is up 14.13%. "
                "**Yesterday** is the feed's latest day; early in a month that "
                "day may still be the night fill, with takings in and bills not "
                "yet.")

        # ---- the same block, counted over a festival run-up --------------- #
        # ★ ONE CARD PER RUN-UP THAT HAS STARTED, not one card. The windows
        # OVERLAP: Durga Puja 45 runs 6 Sep -> 20 Oct and Diwali 45 opens
        # 25 Sep, so from 10-20 Oct all four (both festivals x 45 and 30) are
        # live at once. Picking one and dropping the rest would silently hide
        # a season that is already trading. Enumerated the same way the REPORTS
        # PDF tab enumerates them, so there is one mental model for both.
        st.divider()
        st.markdown("**Festive run-ups**")
        try:
            # ★ grace=0 (Manav, 10 Nov 2026: "take them off now too"): a run-up
            # leaves this page the day after it closes, not FINISHED_GRACE_DAYS later.
            _wins = MB.festive_windows_started(PL.as_of(pf_all), grace=0)
            _cards = [(w,
                       MB.build_festive(L, PL, get_data(), pf_all, window=w),
                       MB.build_festive(L, PL, get_data(), pf_all, window=w,
                                        only="East"),
                       MB.build_festive(L, PL, get_data(), pf_all, window=w,
                                        only="South"))
                      for w in _wins]
        except Exception as e:
            st.error(f"Could not build the run-up cards: {e}")
        else:
            if not _cards:
                # A window that has not opened has no till-date, no average and
                # no trend. Saying so beats drawing a card of zeros that reads
                # like a reading. See [[feedback-silent-failure-must-speak]].
                import festive as _F
                _why = _F.last_problem()
                st.info(
                    "No festive run-up is open today. "
                    + (f"({_why})" if _why else
                       "The next one appears here the day it starts."))
            else:
                if len(_cards) > 1:
                    # ★ THE WINDOWS SHARE DAYS, SO THE CARDS MUST NOT BE ADDED.
                    # From 25 Sep a day's trading counts toward the Puja run-up
                    # AND the Diwali one, on both years' sides. Each card is a
                    # separate question about the same trade.
                    st.warning(
                        f"**{len(_cards)} run-ups are open at once, and they "
                        "share days** — from 25 Sep a day's sales count toward "
                        "Durga Puja and Diwali both, last year as well as this. "
                        "Each card answers its own question about the same "
                        "trade; **they cannot be added together**. The 30-day "
                        "card of a festival sits INSIDE its 45-day card — same "
                        "end date, shorter run-up — so the two should agree on "
                        "direction and differ only in size.")
                for _w, _all, _e, _s in _cards:
                    st.markdown(f"**{_w.festival} · {_w.tenure} days** — {_w.basis()}")
                    st.image(_all[1], use_container_width=True)
                    f1, f2 = st.columns(2)
                    _k = f"{_w.festival}{_w.tenure}".replace(" ", "")
                    f1.download_button("⬇ East & NE  (PNG)", _e[1],
                                       file_name=RN.plain(f"Samir card, {_w.festival} {_w.tenure}, East & NE",
                                                          PL.as_of(pf_all), ".png"), mime="image/png",
                                       key=f"dl_e_{_k}", use_container_width=True)
                    f2.download_button("⬇ South  (PNG)", _s[1],
                                       file_name=RN.plain(f"Samir card, {_w.festival} {_w.tenure}, South",
                                                          PL.as_of(pf_all), ".png"), mime="image/png",
                                       key=f"dl_s_{_k}", use_container_width=True)
                st.caption(
                    "ℹ️ **G/D is like to like** — this year's days so far "
                    "against the same days of last year's window, and only "
                    "over the span each store has BOTH years. A store opened "
                    "since last Puja, or one that has closed, would otherwise "
                    "move the number without either being growth. "
                    "**Trending** extrapolates the daily average across the "
                    "full tenure, as the workbook does; early in a run-up it "
                    "reads low, because a season builds toward the festival "
                    "and a flat average cannot know that. The G/D line is the "
                    "honest read until the window matures.")

    # ================= Day calendar ================= #
    if nav == "🗓️ Day calendar":
        st.subheader("Last year, day by day")
        st.caption(
            "What the rest of this month looked like a year ago, so you know "
            "what is coming. Pick a store; the calendar shows every day of "
            "that month."
        )
        import daycal as _dc
        _p = pf[["brand", "location", "code"]].dropna().drop_duplicates()
        _ident = _dc.store_identity(_p, ("brand", "location"))
        _code_of = {}
        for _lab, _c in zip(_ident, _p["code"]):
            _code_of.setdefault(_lab, []).append(_c)
        _live, _shut = _dc.live_labels(_ident, _code_of, PL.closed_map(), asof)
        render_day_calendar(
            pf, date_col="date", value_col="sales", store_col="location",
            asof=asof, key="pf_cal", label="store", live=_live, shut=_shut,
            id_cols=("brand", "location"))
        return

    # ================= Excel Builder ================= #
    if nav == "🧮 Excel Builder":
        # ★ 28 Oct 2026 (Manav: "push this … make the team test this live. keep the old one also in case we need a
        # revert, but hide it"): the pivot drawn as Excel's own PivotTable (pivot_pane). REVERT = swap the two calls
        # below. The 13 Oct builder (pivot_ui) is kept, just not mounted; the 22-Sep one before it:
        # render_pivot_builder(pf, feed="portfolio", key="pf_pivot", asof=asof)
        import pivot_pane
        # ★ 10 Nov 2026 (Manav): the alteration and parking books here too, as on the VFL builder.
        _px_src = st.segmented_control("Data", ["Sales", "Alterations & parking"], key="pf_px_src",
                                       default="Sales", label_visibility="collapsed") or "Sales"
        if _px_src == "Sales":
            pivot_pane.render(pf, feed="portfolio", key="pf_pxx", asof=asof)
        else:
            with st.spinner("Reading the store workbooks…"):
                _tlf, _tln, _, _ = _tailoring()
            if _tlf.empty:
                st.error("**No alteration or parking data could be read.** "
                         + (_tln[0] if _tln else "No store workbook returned any rows."))
            else:
                st.caption(f"The stores' own alteration and parking books, read from Drive hourly — "
                           f"{len(_tlf):,} jobs, {_tlf['date'].min():%d %b %Y} to {_tlf['date'].max():%d %b %Y}. "
                           "A figure is only as current as the last time the store typed in its book.")
                pivot_pane.render(_tlf, feed="tailoring", key="pf_tlpx", asof=asof)
        # import pivot_ui; pivot_ui.render(pf, feed="portfolio", key="pf_pvx", asof=asof)
        return

    # ===================== Executive ===================== #
    if nav == "📊 Executive":
        st.caption(
            f"**As of {end_d:%d %b %Y}** · MTD / YTD (fiscal Apr–Mar) vs same "
            "period last year. Matches the Growth-Degrowth sheet: only stores "
            "active this year, closed stores' last year capped to their span, "
            "new stores (South) have no last-year compare.")
        ex = PL.exec_yoy(pf, asof=asof)
        cols = st.columns(2)
        for col, key in zip(cols, ["MTD", "YTD"]):
            v = ex[key]
            col.markdown(
                kpi_card(f"{key} Sales", _cr(v["ty"]), delta_pct=v["growth"]),
                unsafe_allow_html=True)
        st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

        # VFL vs non-VFL split (YTD)
        c1, c2 = st.columns(2)
        for col, (frame, title) in zip(
                (c1, c2), [(pf[pf["is_vfl"]], "VFL (Manyavar / Mohey)"),
                           (pf[~pf["is_vfl"]], "Non-VFL brands")]):
            if frame.empty:
                col.markdown(stat_card(title, [("YTD", "—", "#6b6b6b")]),
                             unsafe_allow_html=True)
                continue
            e = PL.exec_yoy(frame, asof=asof)["YTD"]
            g = e["growth"]
            gcol = GRN_TXT if (g is None or g >= 0) else RED_TXT
            gtxt = "new" if g is None else f"{g:+.1f}%"
            col.markdown(stat_card(title, [
                ("YTD This Year", _cr(e["ty"]), MAROON),
                ("YTD Last Year", _cr(e["ly"]), "#6b6b6b"),
                ("Growth YoY", gtxt, gcol),
            ]), unsafe_allow_html=True)

        st.markdown("#### Region YoY (YTD)")
        rg = PL.region_yoy(pf, "YTD", asof=asof)
        rg_disp = rg.rename(columns={"region": "Region", "ty": "This Year",
                                     "ly": "Last Year"})
        rg_disp["GD Value"] = rg_disp["This Year"] - rg_disp["Last Year"]
        rg_disp["GD %"] = rg["growth"]
        html = styled_report_html(
            rg_disp[["Region", "Last Year", "This Year", "GD Value", "GD %"]],
            money_cols=["Last Year", "This Year", "GD Value"], pct_cols=["GD %"],
            sign_cols=["GD Value", "GD %"])
        st.markdown(html, unsafe_allow_html=True)

    # ===================== MTD / YTD Report ===================== #
    elif nav == "📋 MTD / YTD Report":
        st.caption(
            f"**As of {end_d:%d %b %Y}** · region × store, year-on-year. "
            "MTD = month to date · YTD = fiscal (Apr–Mar) to date · "
            "TY/LY = this/last year · Red = degrowth.")
        rep, rtypes = PL.region_store_report(pf, asof=asof)
        if rep.empty:
            st.info("No stores match the current filters.")
            return
        st.markdown(
            styled_report_html(rep, money_cols=_money, pct_cols=_pct,
                               sign_cols=_sign, row_types=rtypes),
            unsafe_allow_html=True)

    # ===================== Degrowth ===================== #
    elif nav == "📉 Degrowth":
        kind = st.radio("Period", ["YTD", "MTD"], horizontal=True, key="pf_dg_kind")
        st.caption(f"Stores in {kind} degrowth (this year < last year), "
                   f"biggest ₹ shortfall first. As of {end_d:%d %b %Y}.")
        dg = PL.degrowth_report(pf, asof=asof, kind=kind)
        if dg.empty:
            st.success("No stores in degrowth for the current scope. 🎉")
            return
        disp = dg.rename(columns={
            "region": "Region", "code": "Code", "city": "City",
            "location": "Location", "brand": "Brand", "prior": "LY",
            "cur": "TY", "shortfall": "Shortfall", "growth": "Degrowth %"})
        disp["Code"] = disp["Code"].astype(int)
        html = styled_report_html(
            disp, money_cols=["LY", "TY", "Shortfall"], pct_cols=["Degrowth %"],
            sign_cols=["Shortfall", "Degrowth %"])
        _south = (dg["region"] == "South").sum()
        st.markdown(f"**{len(dg)} stores** in {kind} degrowth · total shortfall "
                    f"**{_cr(dg['shortfall'].sum())}**"
                    + (f" · incl. **{_south} South**" if _south else ""))
        st.markdown(html, unsafe_allow_html=True)

    # ===================== Contribution ===================== #
    elif nav == "🥧 Contribution":
        dim = st.radio("Break down by", ["Brand", "City", "Region", "Store"],
                       horizontal=True, key="pf_contrib_dim")
        st.caption(f"Sales contribution over **{start_d:%d %b %Y} – "
                   f"{end_d:%d %b %Y}**, largest first.")
        c = PL.contribution(pf, dim.lower(), window=(pd.Timestamp(start_d), asof))
        keycol = {"Brand": "brand", "City": "city", "Region": "region",
                  "Store": "location"}[dim]
        c = c.rename(columns={keycol: dim, "sales": "Sales", "share": "Share %"})
        fig = px.bar(c.head(20), x="Sales", y=dim, orientation="h",
                     text=c.head(20)["Share %"].map(lambda v: f"{v:.1f}%"))
        fig.update_layout(yaxis=dict(autorange="reversed"), height=460,
                          margin=dict(l=8, r=8, t=8, b=8),
                          plot_bgcolor="#fff", paper_bgcolor="#fff")
        fig.update_traces(marker_color=MAROON, textposition="outside")
        st.plotly_chart(fig, use_container_width=True)
        disp = c.copy()
        html = styled_report_html(disp, money_cols=["Sales"], pct_cols=["Share %"])
        st.markdown(html, unsafe_allow_html=True)

    # ===================== Weekday vs Weekend ===================== #
    # Manav, 22 Oct: how much each store does Mon–Thu against Fri–Sun (he
    # dropped the Mon–Fri / Sat–Sun cut). See `weekend` for why the default
    # windows end on a Sunday.
    elif nav == "📆 Weekday vs Weekend":
        import weekend as WK
        _per = st.radio("Period", WK.PERIODS + ["Sidebar dates"],
                        horizontal=True, key="pf_wk_period")
        if _per == "Sidebar dates":
            wk_start, wk_end = pd.Timestamp(start_d), asof
        else:
            wk_start, wk_end = WK.window(_per, asof)
        rows = WK.report(pf, wk_start, wk_end)
        if not rows:
            st.info("No store in the current filters sold anything in this "
                    "window.")
        else:
            g = rows[-1][1]
            st.caption(
                f"**{wk_start:%d %b %Y} – {wk_end:%d %b %Y}** · {g['mt_days']} "
                f"Mon–Thu days, {g['fs_days']} Fri–Sun days · {g['stores']} "
                f"stores that sold in the window. "
                + ("The 4- and 13-week views run Monday to Sunday and end on "
                   "the last complete Sunday. " if "weeks" in _per else
                   "Last 12 months is the dashboard's TTM: 365 days to the "
                   "latest day. " if _per == "Last 12 months" else "")
                + "A festival on a Mon–Thu day still counts as Mon–Thu.")
            _late = WK.late_starts(rows, wk_start)
            if _late:
                st.caption(f"**{_late}** — counted from its takeover, "
                           f"not from {wk_start:%d %b %Y}.")
            k1, k2, k3 = st.columns(3)
            k1.metric("Mon–Thu share", f"{g['mt_pct']:.1f}%",
                      help=_cr(g["mt"]))
            k2.metric("Fri–Sun share", f"{g['fs_pct']:.1f}%",
                      help=f"{_cr(g['fs'])} · an even week would put "
                           f"{WK.EVEN_FRI_SUN:.1f}% here")
            k3.metric("Avg Mon–Thu / Fri–Sun day",
                      f"₹{g['avg_mt'] / 1e5:,.1f} L / "
                      f"₹{g['avg_fs'] / 1e5:,.1f} L")

            stores = pd.DataFrame([r for k, r in rows if k == "store"])
            stores["label"] = stores["name"] + " · " + stores["brand"].str.title()
            stores = stores.sort_values("fs_pct")
            fig = px.bar(
                stores.melt(id_vars="label", value_vars=["mt_pct", "fs_pct"],
                            var_name="part", value_name="share"),
                x="share", y="label", orientation="h", color="part",
                color_discrete_map={"mt_pct": GOLD, "fs_pct": MAROON},
                labels={"share": "% of the store's sales", "label": ""})
            fig.for_each_trace(lambda t: t.update(
                name={"mt_pct": "Mon–Thu", "fs_pct": "Fri–Sun"}[t.name]))
            fig.add_vline(x=100 - WK.EVEN_FRI_SUN, line_dash="dot",
                          line_color="#555",
                          annotation_text="even week", annotation_position="top")
            fig.update_layout(barmode="stack",
                              height=max(360, 18 * len(stores) + 80),
                              margin=dict(l=8, r=8, t=24, b=8),
                              legend=dict(orientation="h", y=1.02, x=0,
                                          title=None),
                              plot_bgcolor="#fff", paper_bgcolor="#fff")
            st.plotly_chart(fig, use_container_width=True)

            _lbl = {"store": None, "citytotal": "subtotal",
                    "subtotal": "subtotal", "grand": "grand"}
            disp = pd.DataFrame([{
                "City": r["city"],
                "Store": (r["name"] if k == "store"
                          else f"{r['name']} · {r['stores']} stores"),
                "Brand": r["brand"],
                "Mon–Thu sale": r["mt"], "Fri–Sun sale": r["fs"],
                "Total sale": r["total"],
                "Mon–Thu %": r["mt_pct"], "Fri–Sun %": r["fs_pct"],
                "Avg Mon–Thu day": r["avg_mt"], "Avg Fri–Sun day": r["avg_fs"],
                "Share of all Mon–Thu %": r["mt_share"],
                "Share of all Fri–Sun %": r["fs_share"],
            } for k, r in rows])
            st.markdown(styled_report_html(
                disp,
                money_cols=["Mon–Thu sale", "Fri–Sun sale", "Total sale",
                            "Avg Mon–Thu day", "Avg Fri–Sun day"],
                pct_cols=["Mon–Thu %", "Fri–Sun %", "Share of all Mon–Thu %",
                          "Share of all Fri–Sun %"],
                row_types=[_lbl[k] for k, _ in rows]),
                unsafe_allow_html=True)

        # ---- Manager images: one PNG per region, for the WhatsApp groups ----
        # Manav, 22 Oct: East (every store), East VFL, South — last 12 months,
        # percentages only, ranked by Mon–Thu %. Whole estate whatever the
        # sidebar says: a group's image must not depend on someone's filters.
        st.markdown("---")
        st.markdown("**📲 Manager images** · last 12 months to "
                    f"{asof:%d %b %Y} · percentages only, no sales figures")
        st.caption("One image each for East & NE, East & NE VFL and South, "
                   "stores ranked by Mon–Thu %, shut stores left out. Ignores "
                   "the sidebar filters; the date is the sidebar's To date.")
        if st.button("Build the images", key="pf_wk_snap_go"):
            with st.spinner("Drawing…"):
                try:
                    st.session_state["pf_wk_snaps"] = (asof,
                                                       WK.snaps(pf_all, asof))
                except Exception as e:            # surface, don't crash tab
                    st.session_state["pf_wk_snaps"] = None
                    st.error(f"Could not build the images: {e}")
        _built = st.session_state.get("pf_wk_snaps")
        if _built and _built[0] == asof:
            _imgs = _built[1]
            for _c, (_label, _name, _png) in zip(st.columns(len(_imgs) + 1),
                                                 _imgs):
                _c.download_button(f"⬇ {_label}", _png,
                                   file_name=RN.plain(f"Manager image Mon-Thu vs Fri-Sun, {_label}", asof, ".png"),
                                   mime="image/png", use_container_width=True,
                                   key=f"pf_wk_snap_{_label}")
            import report_td as _RTD
            _zn, _zb, _zm = _RTD.bundle(
                [(RN.plain(f"Manager image Mon-Thu vs Fri-Sun, {lb}", asof, ".png"), b) for lb, n, b in _imgs],
                zip_name=RN.plain("Manager images Mon-Thu vs Fri-Sun", asof, ".zip"))
            st.columns(len(_imgs) + 1)[-1].download_button(
                "⬇ All three (zip)", _zb, file_name=_zn, mime=_zm,
                use_container_width=True, key="pf_wk_snap_zip")
            with st.expander("Preview"):
                for _label, _, _png in _imgs:
                    st.image(_png, caption=_label, use_container_width=True)

    # ===================== City-wise G/D ===================== #
    elif nav == "🏙️ City-wise G/D":
        kind = st.radio("Period", ["YTD", "MTD"], horizontal=True, key="pf_city_kind")
        st.caption(f"City-wise growth/degrowth, {kind} year-on-year. "
                   f"As of {end_d:%d %b %Y}.")
        cg = PL.city_gd(pf, kind=kind, asof=asof)
        disp = cg.rename(columns={"region": "Region", "city": "City",
                                  "prior": "LY", "cur": "TY", "gd": "GD Value",
                                  "growth": "GD %"})[
            ["Region", "City", "LY", "TY", "GD Value", "GD %"]]
        html = styled_report_html(
            disp, money_cols=["LY", "TY", "GD Value"], pct_cols=["GD %"],
            sign_cols=["GD Value", "GD %"])
        st.markdown(html, unsafe_allow_html=True)

    # ===================== Stores ===================== #
    elif nav == "🏬 Stores":
        st.caption("Every store in scope with total sales and active span.")
        sl = PL.store_list(pf)
        disp = sl.rename(columns={
            "code": "Code", "region": "Region", "city": "City",
            "location": "Location", "brand": "Brand", "is_vfl": "VFL",
            "first_sale": "First sale", "last_sale": "Last sale",
            "sales": "Total sales"})
        disp["Code"] = disp["Code"].astype(int)
        disp["VFL"] = disp["VFL"].map({True: "✓", False: ""})
        disp["First sale"] = pd.to_datetime(disp["First sale"]).dt.strftime("%d %b %y")
        disp["Last sale"] = pd.to_datetime(disp["Last sale"]).dt.strftime("%d %b %y")
        html = styled_report_html(
            disp[["Region", "Code", "City", "Location", "Brand", "VFL",
                  "First sale", "Last sale", "Total sales"]],
            money_cols=["Total sales"])
        st.markdown(f"**{len(sl)} stores** · total **{_cr(sl['sales'].sum())}**")
        st.markdown(html, unsafe_allow_html=True)

    # ===================== Monthly ===================== #
    elif nav == "📅 Monthly":
        st.caption("Sales by fiscal month with same-month-last-year comparison "
                   "(reflects the current scope/filters).")
        mo = PL.monthly(pf)
        fig = go.Figure()
        fig.add_bar(x=mo["label"], y=mo["ly_sales"] / 1e7, name="Last Year",
                    marker_color="#D9C7A6")
        fig.add_bar(x=mo["label"], y=mo["sales"] / 1e7, name="This Year",
                    marker_color=MAROON)
        fig.update_layout(barmode="group", height=420, bargap=0.25,
                          margin=dict(l=8, r=8, t=8, b=8), plot_bgcolor="#fff",
                          paper_bgcolor="#fff", yaxis_title="₹ Cr",
                          legend=dict(orientation="h", y=1.08))
        st.plotly_chart(fig, use_container_width=True)
        disp = mo.rename(columns={"label": "Month", "sales": "This Year",
                                  "ly_sales": "Last Year", "growth": "Growth %"})
        html = styled_report_html(
            disp[["Month", "Last Year", "This Year", "Growth %"]],
            money_cols=["Last Year", "This Year"], pct_cols=["Growth %"],
            sign_cols=["Growth %"])
        st.markdown(html, unsafe_allow_html=True)

    # ===================== Day Targets (historical day sales) ===================== #
    elif nav == "🎯 Day Targets":
        _dmin, _dmax = pf["date"].min().date(), pf["date"].max().date()
        day = pd.Timestamp(st.date_input(
            "Day", value=_dmax, min_value=_dmin, max_value=_dmax, key="pf_dayt_day"))
        sd_d = day - pd.Timedelta(days=364)
        dt_d = day - pd.DateOffset(years=1)
        st.caption(
            f"**{day:%A %d %b %Y}** · **Same Day LY** = {sd_d:%A %d %b %Y} "
            f"(same weekday, −52 weeks) · **Same Date LY** = {dt_d:%A %d %b %Y} "
            "(same calendar date). Per-store last-year day sales, for setting day "
            "targets. New stores (e.g. South) have no last year in the portfolio "
            "sheet — use the VFL view for their history.")
        rep, rtypes = PL.day_sales_ly_report(pf, day)
        if rep.empty:
            st.info("No stores match the current filters.")
            return
        st.markdown(
            styled_report_html(rep, money_cols=["Same Day LY", "Same Date LY"],
                               row_types=rtypes),
            unsafe_allow_html=True)

    # ===================== GD Sheet (exact workbook layout) ===================== #
    elif nav == "🧾 GD Sheet":
        _dmin, _dmax = pf["date"].min().date(), pf["date"].max().date()
        asof_d = pd.Timestamp(st.date_input(
            "As of", value=_dmax, min_value=_dmin, max_value=_dmax, key="pf_gd_asof"))
        ly_d = asof_d - pd.DateOffset(years=1)
        st.markdown(
            f"**CURRENT YEAR DATE:** {asof_d:%d-%m-%Y} ({asof_d:%A})  ·  "
            f"**LAST YEAR DATE:** {ly_d:%d-%m-%Y} ({ly_d:%A})")
        rep, rtypes = PL.gd_sheet_report(pf, asof=asof_d)
        if rep.empty:
            st.info("No stores match the current filters.")
            return

        # Block 2 — region summary
        _tot = rep.loc[[t in ("block", "grand") for t in rtypes]].copy()
        _tot["Region"] = _tot["Region"].str.replace(" Total", "", regex=False)
        # ★ 17 Dec 2026: the year-end view (on by default since 11 Sep, 0c2d499) renames PROJECTED YTD — ask
        # yearend for the column names the report actually carries, or the page crashes (KeyError).
        import yearend as _YE
        _sum_cols = _YE.swap_cols(["Sum of MTD_TY", "Sum of PROJECTED MTD", "Sum of MONTH SALE LY",
                                   "Sum of YTD_TY", "Sum of PROJECTED YTD", "Sum of LY FULL SALES"])
        st.markdown("##### Region summary")
        st.markdown(styled_report_html(_tot[["Region"] + _sum_cols],
                                       money_cols=_sum_cols), unsafe_allow_html=True)

        # Block 3 — GROWTH DEGROWTH SHEET (the full 18-column table)
        st.markdown("##### GROWTH DEGROWTH SHEET")
        disp = rep.copy()
        for c in ["Sum of GD_YTD_%", "Sum of GD_MTD_%"]:
            disp[c] = pd.to_numeric(disp[c], errors="coerce") * 100
        _money = ["Sum of YTD_LY", "Sum of YTD_TY", "Sum of MTD_LY", "Sum of MTD_TY",
                  "Sum of DAY SALE FIGURE", "Sum of MONTH SALE LY",
                  "Sum of PROJECTED MTD", "Sum of LY FULL SALES", "Sum of PROJECTED YTD"]
        _money = _YE.swap_cols(_money)
        _pct = ["Sum of GD_YTD_%", "Sum of GD_MTD_%"]
        st.markdown(
            styled_report_html(disp, money_cols=_money, pct_cols=_pct,
                               sign_cols=_pct, row_types=rtypes, compact=True),
            unsafe_allow_html=True)

    # ===================== Brand-wise GD (grouped by parent company) ===================== #
    elif nav == "🏷️ Brand-wise GD":
        _dmin, _dmax = pf["date"].min().date(), pf["date"].max().date()
        asof_d = pd.Timestamp(st.date_input(
            "As of", value=_dmax, min_value=_dmin, max_value=_dmax, key="pf_brand_asof"))
        ly_d = asof_d - pd.DateOffset(years=1)
        st.markdown(
            f"**CURRENT YEAR DATE:** {asof_d:%d-%m-%Y} ({asof_d:%A})  ·  "
            f"**LAST YEAR DATE:** {ly_d:%d-%m-%Y} ({ly_d:%A})")

        # Region summary (same block as GD Sheet)
        _gdrep, _gdtypes = PL.gd_sheet_report(pf, asof=asof_d)
        _tot = _gdrep.loc[[t in ("block", "grand") for t in _gdtypes]].copy()
        _tot["Region"] = _tot["Region"].str.replace(" Total", "", regex=False)
        import yearend as _YE                  # ★ 17 Dec 2026: PROJECTED YTD is renamed under the year-end view
        _sum_cols = _YE.swap_cols(["Sum of MTD_TY", "Sum of PROJECTED MTD", "Sum of MONTH SALE LY",
                                   "Sum of YTD_TY", "Sum of PROJECTED YTD", "Sum of LY FULL SALES"])
        st.markdown("##### Region summary")
        st.markdown(styled_report_html(_tot[["Region"] + _sum_cols],
                                       money_cols=_sum_cols), unsafe_allow_html=True)

        # Main table grouped by PARENT
        st.markdown("##### BRAND WISE GROWTH DEGROWTH")
        rep, rtypes = PL.brand_wise_gd_report(pf, asof=asof_d)
        disp = rep.copy()
        for c in ["Sum of GD_YTD_%", "Sum of GD_MTD_%"]:
            disp[c] = pd.to_numeric(disp[c], errors="coerce") * 100
        _money = ["Sum of YTD_LY", "Sum of YTD_TY", "Sum of MTD_LY", "Sum of MTD_TY",
                  "Sum of DAY SALE FIGURE", "Sum of MONTH SALE LY",
                  "Sum of PROJECTED MTD", "Sum of LY FULL SALES", "Sum of PROJECTED YTD"]
        _money = _YE.swap_cols(_money)
        _pct = ["Sum of GD_YTD_%", "Sum of GD_MTD_%"]
        st.markdown(
            styled_report_html(disp, money_cols=_money, pct_cols=_pct,
                               sign_cols=_pct, row_types=rtypes, compact=True),
            unsafe_allow_html=True)

    # ===================== Loc-wise GD (grouped by Location TL) ===================== #
    elif nav == "🗺️ Loc-wise GD":
        _dmin, _dmax = pf["date"].min().date(), pf["date"].max().date()
        asof_d = pd.Timestamp(st.date_input(
            "As of", value=_dmax, min_value=_dmin, max_value=_dmax, key="pf_loc_asof"))
        ly_d = asof_d - pd.DateOffset(years=1)
        st.markdown(
            f"**CURRENT YEAR DATE:** {asof_d:%d-%m-%Y} ({asof_d:%A})  ·  "
            f"**LAST YEAR DATE:** {ly_d:%d-%m-%Y} ({ly_d:%A})")

        _gdrep, _gdtypes = PL.gd_sheet_report(pf, asof=asof_d)
        _tot = _gdrep.loc[[t in ("block", "grand") for t in _gdtypes]].copy()
        _tot["Region"] = _tot["Region"].str.replace(" Total", "", regex=False)
        import yearend as _YE                  # ★ 17 Dec 2026: PROJECTED YTD is renamed under the year-end view
        _sum_cols = _YE.swap_cols(["Sum of MTD_TY", "Sum of PROJECTED MTD", "Sum of MONTH SALE LY",
                                   "Sum of YTD_TY", "Sum of PROJECTED YTD", "Sum of LY FULL SALES"])
        st.markdown("##### Region summary")
        st.markdown(styled_report_html(_tot[["Region"] + _sum_cols],
                                       money_cols=_sum_cols), unsafe_allow_html=True)

        st.markdown("##### LOCATION WISE GROWTH DEGROWTH")
        rep, rtypes = PL.loc_wise_gd_report(pf, asof=asof_d)
        disp = rep.copy()
        for c in ["Sum of GD_YTD_%", "Sum of GD_MTD_%"]:
            disp[c] = pd.to_numeric(disp[c], errors="coerce") * 100
        _money = ["Sum of YTD_LY", "Sum of YTD_TY", "Sum of MTD_LY", "Sum of MTD_TY",
                  "Sum of MONTH SALE LY", "Sum of PROJECTED MTD", "Sum of LY FULL SALES",
                  "Sum of PROJECTED YTD", "Sum of DAY SALE FIGURE"]
        _money = _YE.swap_cols(_money)
        _pct = ["Sum of GD_YTD_%", "Sum of GD_MTD_%"]
        st.markdown(
            styled_report_html(disp, money_cols=_money, pct_cols=_pct,
                               sign_cols=_pct, row_types=rtypes, compact=True),
            unsafe_allow_html=True)

    # ===================== Average (store productivity) ===================== #
    elif nav == "📐 Average":
        _dmin, _dmax = pf["date"].min().date(), pf["date"].max().date()
        asof_d = pd.Timestamp(st.date_input(
            "As of", value=_dmax, min_value=_dmin, max_value=_dmax, key="pf_avg_asof"))
        ly_d = asof_d - pd.DateOffset(years=1)
        st.markdown(
            f"**CURRENT YEAR DATE:** {asof_d:%d-%m-%Y} ({asof_d:%A})  ·  "
            f"**LAST YEAR DATE:** {ly_d:%d-%m-%Y} ({ly_d:%A})")
        st.caption(
            "Store productivity by parent company, one row per store. Operation "
            "days = days traded this FY; **AVG DAY SALE = YTD_TY ÷ operation days** "
            "(a clean run-rate — the workbook's own formula is unreliable); AVG "
            "MONTH = ×30; PSFPD = AVG DAY SALE ÷ CA.")

        _gdrep, _gdtypes = PL.gd_sheet_report(pf, asof=asof_d)
        _tot = _gdrep.loc[[t in ("block", "grand") for t in _gdtypes]].copy()
        _tot["Region"] = _tot["Region"].str.replace(" Total", "", regex=False)
        import yearend as _YE                  # ★ 17 Dec 2026: PROJECTED YTD is renamed under the year-end view
        _sum_cols = _YE.swap_cols(["Sum of MTD_TY", "Sum of PROJECTED MTD", "Sum of MONTH SALE LY",
                                   "Sum of YTD_TY", "Sum of PROJECTED YTD", "Sum of LY FULL SALES"])
        st.markdown("##### Region summary")
        st.markdown(styled_report_html(_tot[["Region"] + _sum_cols],
                                       money_cols=_sum_cols), unsafe_allow_html=True)

        st.markdown("##### AVG BRAND WISE SHEET")
        rep, rtypes = PL.average_report(pf, asof=asof_d)
        disp = rep.copy()
        disp["Sum of GD_YTD_%"] = pd.to_numeric(disp["Sum of GD_YTD_%"], errors="coerce") * 100
        _money = ["SBA", "CA", "Sum of YTD_LY", "Sum of YTD_TY", "Average of OPERATION",
                  "Sum of AVG DAY SALE", "Sum of AVG MONTH SALE", "Sum of PSFPD"]
        _pct = ["Sum of GD_YTD_%"]
        for _c in _money:  # blanks in total rows -> NaN so money formatting shows "—"
            disp[_c] = pd.to_numeric(disp[_c], errors="coerce")
        st.markdown(
            styled_report_html(disp, money_cols=_money, pct_cols=_pct,
                               sign_cols=_pct, row_types=rtypes),
            unsafe_allow_html=True)

    # ===================== MW Data (monthly contribution grid) ===================== #
    elif nav == "📈 MW Data":
        st.caption(
            "Monthly contribution by fiscal year (whole portfolio, all brands — "
            "ignores the sidebar filters). Years the **sales data** reaches back "
            "to are live (the current FY updates daily); **earlier years** come "
            "from the workbook. The current FY shows the East & NE / South split.")
        st.markdown(PL.mw_data_html(PL.mw_data(pf_all)), unsafe_allow_html=True)

    elif nav == "📄 REPORTS PDF":
        import portfolio_pdf as PPDF
        import report_td as RTD
        import festive as FEST
        st.subheader("📄 Reports (PDF)")
        st.caption("Everything this view can put in a PDF. Tick what you need — "
                   "one file, or a zip if you tick several.")

        _dmin, _dmax = pf["date"].min().date(), pf["date"].max().date()
        pdf_asof = pd.Timestamp(st.date_input(
            "As of", value=_dmax, min_value=_dmin, max_value=_dmax,
            key="pf_pdf_asof"))
        basis = f"Live to {pdf_asof:%d %b %Y}"
        if pf_provisional is not None and pd.Timestamp(pdf_asof) >= pf_provisional:
            basis += f" · {pf_provisional:%d %b} provisional (night fill)"

        picked = {}
        c1, c2 = st.columns(2)
        with c1:
            # ★ ONE HEADER, as on the VFL side (Manav, 27 Sep). "The pack" and
            # "Report TD" were two headings over one list of tickboxes, a shape
            # left over from when they were two tabs.
            st.markdown("**THE PORTFOLIO PACK**")
            # ★★ AND A MASTER TICK. It SETS the boxes below rather than
            # standing beside them, so what is ticked is always what will be
            # built — a master that silently overrode them would make the page
            # lie about its own state.
            _RP_KEYS = ("rp_pack", "rp_sl", "rp_el", "rp_mw", "rp_ns",
                        "rp_tva", "rp_rv", "rp_wk")
            _rp_all = st.checkbox(
                "**Everything in the pack**", key="rp_all",
                help="Ticks every report below. The festive run-ups are "
                     "separate — a different question, and usually wanted one "
                     "at a time.")
            # Seeded rather than passed as `value=`: Streamlit objects when a
            # widget is given a default AND has its state written before it is
            # drawn, which is exactly what a master tick must do.
            st.session_state.setdefault("rp_pack", True)
            if _rp_all and not st.session_state.get("_rp_all_was"):
                for _k in _RP_KEYS:
                    st.session_state[_k] = True
            st.session_state["_rp_all_was"] = _rp_all

            picked["pack"] = st.checkbox(
                "Portfolio report  ·  MW Data, GD Sheet, Brand-wise, Loc-wise, "
                "Average, and the executive snapshot", key="rp_pack")
            picked["south_ltol"] = st.checkbox(
                "South L-to-L  ·  day by day, month by month", key="rp_sl")
            picked["east_ltol"] = st.checkbox(
                "East & NE L-to-L  ·  all brands", key="rp_el")
            picked["mw"] = st.checkbox(
                "Month-wise total sale  ·  East overall, East VFL, South",
                key="rp_mw")
            picked["night_sms"] = st.checkbox(
                "Night sale SMS  ·  every store, city by city, with the KPI table",
                key="rp_ns")
            picked["tva"] = st.checkbox(
                "Target vs achievement  ·  MTD and YTD against the Targets tab",
                key="rp_tva")
            picked["reviews"] = st.checkbox(
                "Google reviews  ·  reviews against bills, day / month / "
                "quarter / year", key="rp_rv")
            picked["weekend"] = st.checkbox(
                "Weekday vs weekend  ·  every store, Mon–Thu against Fri–Sun, "
                "last 4 weeks and last 12 months", key="rp_wk")
        with c2:
            st.markdown("**Festive run-ups**")
            # ★ Re-dated to the picked day, so a back-dated pack stops there.
            _fw = [FEST.at(_w, pdf_asof) for _w in _festive_windows()]
            if FEST.last_problem():
                st.caption(f"⚠️ Festive dates: {FEST.last_problem()}")
            for _i, _w in enumerate(_fw):
                picked[f"festive_{_i}"] = st.checkbox(
                    f"{_w.festival} {_w.tenure}-day  ·  {_w.basis()}",
                    key=f"rp_f{_i}")

        chosen = [k for k, v in picked.items() if v]
        # A target that fails to arrive looks exactly like a target nobody set,
        # which is how twelve month columns stayed missing for days. Say it.
        if {"night_sms", "tva"} & set(chosen):
            import targets as _TG
            _TG.load()
            if _TG.last_problem():
                st.warning(f"⚠️ Targets: {_TG.last_problem()}.")
        _sms_day = None
        if "night_sms" in chosen:
            st.caption("ℹ️ Night SMS: target columns are **blank until targets "
                       "exist**. Everything else is live.")
            # ★ ANY NIGHT, NOT JUST THE LAST (Manav, 26 Sep). Leave it on the
            # latest and nothing changes; pick a date and the night is rebuilt
            # from the portfolio sheet, with the brand split off the bill feed
            # — the tab that used to hold it is overwritten every evening.
            _sms_latest = pf_all["date"].max().date()
            _sms_pick = st.date_input(
                "Night SMS — which night", value=_sms_latest,
                min_value=pf_all["date"].min().date(), max_value=_sms_latest,
                key="rp_sms_day",
                help="Defaults to the latest night in the sheet. Any earlier "
                     "night is rebuilt from the sheet's own history.")
            if _sms_pick != _sms_latest:
                _sms_day = _sms_pick
        if "east_ltol" in chosen:
            st.caption("ℹ️ East L-to-L: new/old is fixed for the year against "
                       "1 April of the previous year, so **June and July read a "
                       "few points higher** than the old workbook, which decided "
                       "it month by month.")
        if "mw" in chosen:
            st.caption("⚠️ Month-wise: last-year **store counts, store averages "
                       "and carpet area** are computed from the data and will "
                       "differ from the workbook, which uses a hand-kept "
                       "comparable-store list. All sales figures match.")
        if "reviews" in chosen:
            st.caption("ℹ️ Google reviews: reviews are counted as the **daily "
                       "change in each store's running Google total**, so the "
                       "figure is net of any deletions and carries no staff "
                       "name. The report prints which source it used and how "
                       "many stores it covers.")
        if "tva" in chosen:
            st.caption("ℹ️ Target vs achievement: the year-to-date target is the "
                       "**sum of the months elapsed**, not the full year — a store "
                       "taken over this year (South: 19 April 2026) starts at "
                       "its takeover, which is where its targets start too.")

        if st.button("🧾 Generate", key="rp_gen", type="primary",
                     use_container_width=True, disabled=not chosen):
            _prog = _ReportProgress(len(chosen))
            with st.spinner("Building…"):
                try:
                    # Portfolio mode never loads the VFL frame, so pull it here
                    # through the same cache the VFL side uses — South's last
                    # year exists only in that feed.
                    vdf = get_data()
                    v_asof = L.as_of(vdf)
                    tdb = f"Live to {v_asof:%d %b %Y}"
                    built = []
                    if "pack" in chosen:
                        _prog.step("Portfolio pack")
                        built.append((
                            RN.name("portfolio_pack", pdf_asof, ".pdf"),
                            PPDF.build(pf, pf_all, pdf_asof, basis,
                                       vfl_df=vdf, on_step=_prog.sub)))
                    if "south_ltol" in chosen:
                        _prog.step("South L-to-L")
                        built.append(RN.named("south_ltol", RTD.build_south_ltol(vdf, v_asof, tdb), pdf_asof))
                    if "east_ltol" in chosen:
                        _prog.step("East L-to-L")
                        built.append(RN.named("east_ltol", RTD.build_east_ltol(pf_all, v_asof, tdb), pdf_asof))
                    if "mw" in chosen:
                        _prog.step("Month-wise")
                        built.append(RN.named("month_wise",
                            RTD.build_month_wise(pf_all, vdf, v_asof, tdb), pdf_asof))
                    if "night_sms" in chosen:
                        _prog.step("Night SMS")
                        # ★ ANY NIGHT, NOT JUST THE LAST ONE (26 Sep). The tab
                        # it used to read is overwritten every evening, so a
                        # night could never be reproduced; the sheet keeps the
                        # figures and the bill feed keeps the brand split.
                        #
                        # ★★ AND IT IS INSIDE THE `if` — my own 26 Sep edit
                        # dedented this call by one level, so the night SMS was
                        # built on EVERY generate whatever was ticked. Tick
                        # Google reviews, get the night SMS.
                        built.append(RN.named("night_sms", RTD.build_night_sms(
                            pf_all, basis_label=tdb,
                            day=(None if _sms_day is None
                                 else pd.Timestamp(_sms_day)),
                            vfl_df=get_data()),
                            pdf_asof if _sms_day is None else pd.Timestamp(_sms_day)))
                    if "reviews" in chosen:
                        _prog.step("Google reviews")
                        import reviews as RV
                        rv, src = RV.load_best()
                        if rv is None or rv.empty:
                            st.warning(f"Google review report skipped: {src}")
                        else:
                            _b = vdf[vdf[L.COL_BILL_UID].notna()]
                            _bills = (_b.groupby([L.COL_STORE_LABEL, "date"])
                                      [L.COL_BILL_UID].nunique().reset_index())
                            _bills.columns = ["store", "date", "bills"]
                            # the last day with BOTH a reading and bills —
                            # see `reviews.settled_day`
                            _asof = RV.settled_day(rv, _bills, pdf_asof)
                        # ★★ THE TEST WAS INVERTED. The report was appended
                        # only when `_asof is None` — the one case where it
                        # must be SKIPPED — so a good day produced no review
                        # PDF at all, and a bad day warned and then formatted
                        # None into a filename. Ticking Google reviews gave
                        # you whatever else was in the zip.
                        if rv is not None and not rv.empty and _asof is None:
                            st.warning("Google review report skipped: no day "
                                       "has both a review reading and bills "
                                       "yet.")
                        elif rv is not None and not rv.empty:
                            # ★ ONE PER REGION (Manav, 23 Oct 2026: "split it in the 2 regions").
                            for _lt, (_n, _pdf, _tag) in zip(RN.letters(26), RV.region_pdfs(rv, _bills, vdf, _asof, src)):
                                built.append(RN.named("reviews", (_n, _pdf), _asof, letter=_lt,
                                                      label=RN.REGION.get(_tag, str(_tag))))
                    if "tva" in chosen:
                        _prog.step("Target vs achievement")
                        built.append(RN.named("target_vs_ach", RTD.build_target_vs_ach(pf_all, pdf_asof,
                                                             basis), pdf_asof))
                    if "weekend" in chosen:
                        _prog.step("Weekday vs weekend")
                        import weekend as WK
                        built.append(RN.named("weekday_weekend", WK.build_pdf(pf_all, pdf_asof, basis), pdf_asof))
                    _fsel = RN.festive_order([_w for _i, _w in enumerate(_fw) if f"festive_{_i}" in chosen])
                    _flet = {id(_w): _l for _w, _l in zip(_fsel, RN.letters(len(_fsel)))}
                    for _i, _w in enumerate(_fw):
                        if f"festive_{_i}" in chosen:
                            _prog.step(f"Festive — {_w.label}"
                                       if hasattr(_w, "label") else "Festive")
                            # ★ THE ADMIN PACK IS THE FESTIVE REPORT
                            # (Manav, 7 Sep). Seven pages instead of four
                            # grids: the season drawn, the day ladder split
                            # TOTAL / COMPARABLE / NON COMPARABLE on each side,
                            # and store, brand, location and region all in that
                            # same format with the comparable columns shaded.
                            #
                            # ★ BOTH REPORT ZIPS DRAW THIS SAME PACK. It was
                            # portfolio-only until 16 Sep (`2846324`), because
                            # it classifies on `code` and `region` and the VFL
                            # frame carries neither; `_vfl_as_portfolio` now
                            # supplies them, and NAMES any store the master
                            # does not know rather than dropping it into a
                            # total unannounced.
                            #
                            # ⚠️ The 🪔 Festive tab is the one exception and
                            # still builds the workbook-format sheets through
                            # `festive.build_festive_pdf` — a different report
                            # from this one, not an older version of it.
                            import festive_admin as FADM
                            built.append(RN.named("festive", FADM.build(
                                pf_all, _w, basis_label=basis), pdf_asof,
                                letter=_flet[id(_w)], label=f"{_w.festival} {_w.tenure}"))
                    _prog.done("Packaging…")
                    name, payload, mime = RTD.bundle(
                        built, zip_name=RN.bucket_zip("overall", pdf_asof))
                    st.session_state["rp_out"] = (name, payload, mime)
                except Exception as e:                    # surface, don't crash tab
                    _prog.done()                          # never leave a bar mid-way
                    st.session_state["rp_out"] = None
                    st.error(f"Could not build: {e}")

        if st.session_state.get("rp_out"):
            name, payload, mime = st.session_state["rp_out"]
            st.success(f"Ready — {name}")
            st.download_button(f"⬇ Download {name}", payload, file_name=name,
                               mime=mime, use_container_width=True)


# --------------------------------------------------------------------------- #
# The two single-table images. Kept as functions because REPORTS IMAGES builds
# them while the tables themselves are read on their own tabs — one source for
# the figures, one for the picture, so the two cannot drift apart.
# --------------------------------------------------------------------------- #
def _png_mtd_ytd(df, asof):
    rep, rtypes = L.region_store_report(df, asof=pd.Timestamp(asof))
    if rep.empty:
        return None
    sdf = rep.copy()
    _money = [c for c in ["Day Sales", "MTD LY", "MTD TY", "GD MTD Value",
                          "YTD LY", "YTD TY", "GD YTD Value"] if c in sdf.columns]
    _pct = [c for c in ["GD MTD %", "GD YTD %"] if c in sdf.columns]
    for c in _money:
        sdf[c] = sdf[c].map(_fmt_cell_money)
    for c in _pct:
        sdf[c] = sdf[c].map(_fmt_cell_pct)
    sdf = sdf.astype(str)
    row_bg = []
    for _k, _t in enumerate(rtypes):
        row_bg.append("#F6D9D5" if _t == "subtotal"
                      else "#CDE8CF" if _t == "grand"
                      # A store's comparable / non-comparable halves, and the
                      # report's own LIKE TO LIKE line — not zebra rows.
                      else "#EDF6F9" if _t == "split"
                      else "#DAEEF3" if _t == "summary"
                      else ("#FFFFFF" if _k % 2 == 0 else "#FAF6EF"))
    return table_to_png(sdf, "", row_bg=row_bg, signed_cols=_money + _pct)


def _png_degrowth(df, asof, kind):
    dg = L.degrowth_report(df, asof=pd.Timestamp(asof), kind=kind)
    if dg.empty:
        return None
    disp = dg.copy()
    disp.insert(0, "DATE", f"{pd.Timestamp(asof):%d-%m-%Y}")
    disp = disp.rename(columns={
        "region": "Region", "code": "STORE CODE", "location": "LOCATION",
        "prior": f"{kind} LY", "cur": f"{kind} TY",
        "shortfall": "Shortfall", "growth": "Degrowth %"})
    for _drop in ("brand", "city"):
        if _drop in disp.columns:
            disp = disp.drop(columns=[_drop])
    disp["STORE CODE"] = disp["STORE CODE"].astype(int)
    for c in [f"{kind} LY", f"{kind} TY", "Shortfall"]:
        disp[c] = disp[c].map(_fmt_cell_money)
    disp["Degrowth %"] = disp["Degrowth %"].map(_fmt_cell_pct)
    disp = disp.astype(str)
    bg = ["#FFFFFF" if k % 2 == 0 else "#FAF6EF" for k in range(len(disp))]
    return table_to_png(disp, "", row_bg=bg,
                        signed_cols=["Shortfall", "Degrowth %"])



def render_day_calendar(df, *, date_col, value_col, store_col, asof,
                        stores=None, key="cal", label="store",
                        live=None, shut=(), id_cols=None):
    """Last year's version of the month we are in, day by day.

    Shared by both data views so the two cannot drift apart. See `daycal` for
    why it is a calendar rather than a line.

    ★ THE HEADLINE IS WHAT IS STILL TO COME. Everything else in this dashboard
    reports what has happened; the reason to open a calendar mid-month is the
    part that has not. So the days already traded are shaded flat and the days
    still ahead are ringed, and the metric row leads with what last year took
    across exactly those remaining days.
    """
    import daycal

    asof = pd.Timestamp(asof)
    c1, c2, c3 = st.columns([2.4, 1.3, 1.3])
    opts = ["All stores"] + (stores if stores is not None
                             else sorted(df[store_col].dropna().unique()))
    store = c1.selectbox(f"Which {label}", opts, key=f"{key}_store")
    month = c2.selectbox(
        "Month", list(range(1, 13)), index=asof.month - 1, key=f"{key}_m",
        format_func=lambda m: pd.Timestamp(2000, m, 1).strftime("%B"))
    which = c3.selectbox("Show", ["Last year", "This year so far"], key=f"{key}_yr")

    # ★ THE MONTH IS PLACED IN THE FISCAL YEAR, NOT THE CALENDAR ONE (Manav,
    # 29 Aug: October showed "Nothing recorded ... in October 2024"). This
    # dashboard's year runs April to March, so with an as-of in Aug 2026 the
    # October of THIS year is Oct 2026 and its last year is Oct 2025 — while
    # February of this year is Feb 2027, in the next calendar year entirely.
    #
    # The old rule read the calendar instead: it moved any month later than the
    # current one back a year, and `month_window(ref, 1)` then took off a
    # second. October landed on 2024, which the feed has never covered. It was
    # wrong for SEVEN of the twelve — Sep to Dec by that double step, and Jan to
    # Mar by being put in 2026 when this fiscal year's are in 2027. Only the
    # five months already traded this year, April to August, came out right.
    fy = asof.year if asof.month >= 4 else asof.year - 1
    ref = pd.Timestamp(fy if month >= 4 else fy + 1, month, 1)
    is_current = (month == asof.month and ref.year == asof.year)

    ly_start, ly_end = daycal.month_window(ref, 1)
    ty_start, ty_end = daycal.month_window(ref, 0)
    ly = daycal.daily_series(df, date_col, value_col, ly_start, ly_end, store_col, store)
    ty = daycal.daily_series(df, date_col, value_col, ty_start, ty_end, store_col, store)

    if ly.sum() == 0 and ty.sum() == 0:
        st.info(f"Nothing recorded for {store} in {ly_start:%B %Y} "
                f"or {ty_start:%B %Y}.")
        return

    upto = asof.day if is_current else None
    show_ly = which == "Last year"
    series = ly if show_ly else ty
    if series.sum() == 0:
        st.info(f"Nothing recorded for {store} in {series.index[0]:%B %Y}.")
        return

    # ---- the numbers, led by what is still ahead
    stats = []
    if is_current and upto:
        done_ly, done_ty = ly.iloc[:upto].sum(), ty.iloc[:upto].sum()
        left_ly = ly.iloc[upto:].sum()
        days_left = len(ly) - upto
        delta = (done_ty / done_ly - 1) * 100 if done_ly else None
        stats = [
            (f"Still to come · {days_left} days",
             inr(left_ly), f"what last year took after the {upto}th"),
            (f"1–{upto} {ly_start:%b} this year", inr(done_ty),
             (f"{delta:+.1f}% vs last year" if delta is not None else None)),
            (f"1–{upto} {ly_start:%b} last year", inr(done_ly), "same days only"),
            (f"All of {ly_start:%b} last year", inr(ly.sum()),
             f"{int((ly > 0).sum())} trading days"),
        ]
    else:
        sm = daycal.summary(series)
        stats = [
            (f"{series.index[0]:%b %Y} total", inr(sm["total"]), None),
            ("Trading days", f"{sm['days']}", None),
            ("Weekend share",
             f"{sm['weekend']/sm['total']*100:.0f}%" if sm["total"] else "—",
             "Sat + Sun"),
            ("Best day",
             f"{sm['best_day']:%a %d}" if sm["best_day"] is not None else "—",
             inr(sm["best_val"])),
        ]
    st.markdown(daycal.stat_row(stats), unsafe_allow_html=True)

    compare = ly if (not show_ly and is_current) else None
    st.markdown(
        daycal.calendar_html(series, compare=compare,
                             upto=upto if show_ly else None),
        unsafe_allow_html=True)

    legend = (f"**{series.index[0]:%B %Y}** for **{store}**. Darker is a bigger day · "
              f"a dash is a day it took nothing")
    if show_ly and upto:
        legend += " · **ringed days are the ones still ahead of you this month**"
    if compare is not None:
        legend += " · the small figure is that day against the same date last year"
    st.caption(legend + ".")

    with st.expander("Day by day, as a list"):
        t = pd.DataFrame({"Date": series.index.strftime("%a %d %b"),
                          "Sales": series.values})
        if is_current:
            other = ly if not show_ly else ty
            # Same DAY OF THE MONTH, not the same index position: February has
            # 28 days and the two series are different lengths.
            other_by_day = pd.Series(other.values, index=other.index.day)
            t["Same day, other year"] = [
                other_by_day.get(d, float("nan")) for d in series.index.day]
            base = t["Same day, other year"]
            # A day the other year took nothing gives no percentage, not an
            # infinity.
            t["Change"] = (t["Sales"] / base.where(base > 0) - 1) * 100
        st.dataframe(
            t.style.format({"Sales": lambda v: inr(v),
                            "Same day, other year": lambda v: inr(v),
                            "Change": "{:+.0f}%"}, na_rep="—"),
            use_container_width=True, hide_index=True, height=300)

    _calendar_png_download(
        df, date_col=date_col, value_col=value_col, store_col=store_col,
        id_cols=id_cols, live=live, shut=shut, selected=store, key=key,
        label=label, windows=(ly_start, ly_end, ty_start, ty_end),
        show_ly=show_ly, upto=upto, is_current=is_current)
    _monthly_sales_download(df, date_col=date_col, value_col=value_col,
                            store_col=store_col, asof=asof, live=live,
                            shut=shut, selected=store, key=key, label=label,
                            id_cols=id_cols)


def _cal_legend(series, store, show_ly, upto, compare):
    """The line under the calendar, worded as the screen words it."""
    t = (f"{series.index[0]:%B %Y} for {store}. Darker is a bigger day · "
         f"a dash is a day it took nothing")
    if show_ly and upto:
        t += " · ringed days are the ones still ahead of you this month"
    if compare is not None:
        t += " · the small figure is that day against the same date last year"
    return t + "."


def _calendar_png_download(df, *, date_col, value_col, store_col, id_cols,
                           live, shut, selected, key, label, windows,
                           show_ly, upto, is_current):
    """The calendar on screen, as a PNG per store — one click for the estate.

    Manav, 22 Sep: *"i want to download pngs like this, with the calendar and
    the tabs above it."*

    ★ IT FOLLOWS THE CONTROLS ABOVE IT. Month, and Last year vs This year so
    far, are read off the same selections the page is showing, so an image in
    a WhatsApp thread cannot be a different month from the one the sender was
    looking at.

    ★ AND IT DRAWS FROM `daycal`, the same series, ramp, cap and ring as the
    screen — not a second copy of the arithmetic.
    """
    import daycal
    import io
    import zipfile

    ly_start, ly_end, ty_start, ty_end = windows
    # the file's date (10 Nov 2026, the house name): the window's last day, never past the data
    _cal_day = min(pd.Timestamp(ly_end if show_ly else ty_end), pd.to_datetime(df[date_col]).max())

    with st.expander("🖼️ Download calendars (PNG)"):
        work = df[[date_col, value_col]].copy()
        work["_id"] = daycal.store_identity(df, id_cols or store_col)
        if live is None:
            live, shut = sorted({str(x) for x in work["_id"].dropna()}), []

        ALL = "All stores together"
        c1, c2 = st.columns([1.7, 1])
        opt_live = f"Every live {label} ({len(live)})"
        opt_pick = f"Pick {label}s"
        scope = c1.radio("Which", [ALL, opt_live, opt_pick],
                         key=f"{key}_png_scope", horizontal=True)
        # ★ QUALITY IS PIXEL DENSITY, not a bigger layout. Everything —
        # padding, cells, strokes and type — scales together, so the image
        # looks the same and simply has more pixels in it.
        # See [[feedback-print-quality-is-pixels-per-page]].
        _Q = {"Standard": 2, "High": 3, "Maximum": 4}
        qual = c2.select_slider("Quality", list(_Q), value="High",
                                key=f"{key}_png_q")
        wide, k = 2000, _Q[qual]

        if scope == ALL:
            chosen = ["All stores"]
        elif scope == opt_live:
            chosen = live
        else:
            chosen = st.multiselect(f"Which {label}s", live + shut,
                                    default=[selected] if selected in (live + shut) else [],
                                    key=f"{key}_png_pick")
            if not chosen:
                st.info(f"Pick at least one {label}.")
                return

        st.caption(
            f"{len(chosen)} image{'s' if len(chosen) != 1 else ''} · "
            f"{'last year' if show_ly else 'this year'}, "
            f"{(ly_start if show_ly else ty_start):%B %Y} · the month and year "
            f"follow the two pickers at the top of this tab. "
            f"{wide * k:,}px wide."
            + (f" {len(shut)} closed {label}s are left out."
               if scope == opt_live and shut else ""))

        if not st.button("Build the images", key=f"{key}_png_go", type="primary"):
            return

        built, empty = [], []
        bar = st.progress(0.0)
        for i, name in enumerate(chosen, 1):
            ly = daycal.daily_series(work, date_col, value_col, ly_start, ly_end,
                                     "_id", name)
            ty = daycal.daily_series(work, date_col, value_col, ty_start, ty_end,
                                     "_id", name)
            series = ly if show_ly else ty
            if series.sum() == 0:
                empty.append(name)          # said out loud, never dropped quietly
                bar.progress(i / len(chosen))
                continue
            compare = ly if (not show_ly and is_current) else None
            stats = daycal.month_stats(series, ly, ty,
                                       upto=upto if is_current else None, fmt=inr)
            img = daycal.calendar_png(
                series, stats=stats, compare=compare,
                upto=upto if show_ly else None, width=wide, scale=k,
                legend=_cal_legend(series, name, show_ly, upto, compare))
            buf = io.BytesIO()
            img.save(buf, "PNG")
            safe = re.sub(r"[^\w \-—&]", "-", str(name)).strip()
            built.append((RN.plain(f"Day calendar, {safe}, {series.index[0]:%b %Y}", _cal_day, ".png"),
                          buf.getvalue()))
            bar.progress(i / len(chosen))
        bar.empty()

        if empty:
            st.warning(f"Nothing recorded in that month for: {', '.join(empty)}. "
                       f"No image was made for them.")
        if not built:
            st.info("No image to download.")
            return

        stamp = f"{(ly_start if show_ly else ty_start):%b %Y}"
        if len(built) == 1:
            st.image(built[0][1], use_container_width=True)
            st.download_button("⬇ Download (PNG)", built[0][1],
                               file_name=built[0][0], mime="image/png",
                               use_container_width=True, key=f"{key}_png_one")
        else:
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
                for fn, data in built:
                    z.writestr(fn, data)
            st.download_button(
                f"⬇ Download {len(built)} calendars (ZIP)", zbuf.getvalue(),
                file_name=RN.plain(f"Day calendars, {stamp}", _cal_day, ".zip"), mime="application/zip",
                use_container_width=True, key=f"{key}_png_zip")
            st.image(built[0][1], use_container_width=True)
            st.caption(f"Showing the first of {len(built)}.")


def _monthly_sales_download(df, *, date_col, value_col, store_col, asof,
                            live, shut, selected, key, label, id_cols=None):
    """Store-wise monthly sales, taken off this tab in one click.

    Manav, 22 Sep: *"one click, and we can download all the current live stores
    monthly sales, or we can select our preferred store."*

    ★ IT DEFAULTS TO THE STORES THAT STILL EXIST. A closed shop's months of
    zeros dragged into a grid read as a collapse rather than as a closure, and
    the estate is the thing people total. The closed ones are one radio away
    and their count is always on screen, so nothing is hidden — only kept out
    of the default. See [[feedback-same-estate]].
    """
    import daycal

    with st.expander("⬇️ Download store-wise monthly sales"):
        # ★ KEYED ON THE STORE, NOT ON THE PICKER ABOVE. That selector is
        # LOCATION-grained, and in the portfolio a location is not a store —
        # `City Centre` is a Siliguri mall holding eleven brands. So the grid
        # is built on `brand + location`, which separates all 63 codes, and
        # the note below says how many stores that is.
        work = df[[date_col, value_col]].copy()
        work["Store"] = daycal.store_identity(df, id_cols or store_col)
        if live is None:                    # a caller that cannot say
            live, shut = sorted({str(x) for x in work["Store"].dropna()}), []

        c1, c2 = st.columns([1.7, 1])
        opt_live = f"Live {label}s ({len(live)})"
        opt_all = f"Everything, incl. {len(shut)} closed"
        opt_pick = f"Pick {label}s"
        scope = c1.radio("Which stores", [opt_live, opt_all, opt_pick],
                         key=f"{key}_dl_scope", horizontal=True)

        # ★ THE YEARS COME OFF THE DATA, not off a literal. A hard-coded list
        # freezes on 1 Apr. See [[feedback-silent-failure-must-speak]].
        _d = pd.to_datetime(work[date_col], errors="coerce").dt
        _fy = _d.year.where(_d.month >= 4, _d.year - 1).dropna()
        years = sorted({int(y) for y in _fy.unique()}, reverse=True)
        ALL = "Everything the feed holds"
        choice = c2.selectbox("Period", [daycal.fiscal_label(y) for y in years] + [ALL],
                              key=f"{key}_dl_fy")
        fy = None if choice == ALL else int(choice.split("-")[0])

        if scope == opt_pick:
            chosen = st.multiselect(
                f"Which {label}s", live + shut,
                default=[selected] if selected in (live + shut) else [],
                key=f"{key}_dl_pick")
            if not chosen:
                st.info(f"Pick at least one {label}, or switch to "
                        f"“{opt_live}”.")
                return
        else:
            chosen = live if scope == opt_live else live + shut

        frame, note = daycal.monthly_matrix(
            work, date_col, value_col, "Store", stores=chosen, fy=fy, asof=asof)
        if frame.empty:
            st.info(f"Nothing recorded for that selection — {note}.")
            return

        st.caption(f"{note}. Every figure is a month's total sales in ₹.")
        money_cols = [c for c in frame.columns if c != "Store"]
        st.dataframe(frame.style.format({c: (lambda v: inr(v)) for c in money_cols}),
                     use_container_width=True, hide_index=True, height=320)

        tag = ("live" if scope == opt_live else
               "all" if scope == opt_all else f"{len(chosen)} {label}s")
        stem = (f"Monthly sales, {tag}, "
                f"{choice if fy else 'all years'}")

        import io
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as xl:
            frame.to_excel(xl, index=False, sheet_name="Monthly sales")
        d1, d2 = st.columns(2)
        d1.download_button("⬇ Download (Excel)", buf.getvalue(),
                           file_name=RN.plain(stem, asof, ".xlsx"), use_container_width=True,
                           mime=("application/vnd.openxmlformats-officedocument"
                                 ".spreadsheetml.sheet"),
                           key=f"{key}_dl_xlsx")
        d2.download_button("⬇ Download (CSV)", frame.to_csv(index=False).encode(),
                           file_name=RN.plain(stem, asof, ".csv"), mime="text/csv",
                           use_container_width=True, key=f"{key}_dl_csv")


_PIVOT_PRESETS = {
    "vfl": {
        "Store × Month sales": (["Store"], "Month", ["Sales (₹)", "Bills", "Avg Bill Value / ATV (₹)"]),
        "Division × gender": (["Division", "Men/Women/Child"], None, ["Sales (₹)", "Units", "Bills"]),
        "Salesperson": (["Salesperson", "Store"], None, ["Sales (₹)", "Bills", "Avg Bill Value / ATV (₹)"]),
        "Category mix by store": (["Store", "Division"], None, ["Sales (₹)", "Units"]),
        "Size and colour": (["Division", "Size", "Color"], None, ["Units", "Sales (₹)"]),
        "Daily sales by store": (["Day", "Store"], None, ["Sales (₹)", "Bills"]),
    },
    "portfolio": {
        "Store × Month sales": (["Store"], "Month", ["Sales (₹)"]),
        "Brand × Month": (["Brand"], "Month", ["Sales (₹)"]),
        "City × Month": (["City"], "Month", ["Sales (₹)"]),
        "Region summary": (["Region", "Brand"], None, ["Sales (₹)", "Active stores"]),
        "Daily sales by store": (["Day", "Store"], None, ["Sales (₹)"]),
    },
}


def render_pivot_builder(df, *, feed, key, asof):
    """Pick the table you need off the raw feed and take it as Excel.

    Manav, 22 Sep: *"all the different divisions in the company need different
    types of datapoints from this raw feed."*

    ★ IT DOES NOT RESTATE THE ARITHMETIC. `pivot` aggregates through the same
    primitives the rest of the app uses, so a figure exported here and the same
    figure on a sheet come from one definition.
    """
    import pivot as PV

    F = PV.fields(feed)
    dims = F["time"] + F["cats"]

    st.subheader("Build an Excel")
    st.caption(
        "Pick what goes down the side, optionally what goes across the top, "
        "and which measures. The file comes out formatted, with real numbers "
        "you can pivot again, a total row, and a sheet saying how it was built."
    )

    pre = _PIVOT_PRESETS.get(feed, {})
    st.write("**Start from**")
    cols_p = st.columns(len(pre))
    for i, (name, spec) in enumerate(pre.items()):
        if cols_p[i].button(name, key=f"{key}_pre{i}", use_container_width=True):
            st.session_state[f"{key}_rows"] = spec[0]
            st.session_state[f"{key}_cols"] = spec[1] or "(none)"
            st.session_state[f"{key}_meas"] = spec[2]
            st.rerun()

    c1, c2, c3 = st.columns([2, 1.2, 2])
    rows = c1.multiselect("Down the side (rows)", dims,
                          default=st.session_state.get(f"{key}_rows", ["Store"]),
                          key=f"{key}_rows")
    across = c2.selectbox("Across the top", ["(none)"] + dims,
                          key=f"{key}_cols")
    meas = c3.multiselect("Measures", F["measures"],
                          default=st.session_state.get(f"{key}_meas", ["Sales (₹)"]),
                          key=f"{key}_meas")

    d = pd.to_datetime(df["date"], errors="coerce")
    lo, hi = d.min().date(), d.max().date()
    fy_start = pd.Timestamp(asof).replace(month=4, day=1)
    if pd.Timestamp(asof).month < 4:
        fy_start = fy_start.replace(year=fy_start.year - 1)
    c4, c5, c6 = st.columns([1, 1, 1])
    f_from = c4.date_input("From", value=max(fy_start.date(), lo),
                           min_value=lo, max_value=hi, key=f"{key}_from")
    f_to = c5.date_input("To", value=hi, min_value=lo, max_value=hi,
                         key=f"{key}_to")
    top = c6.number_input("Keep only the top N rows (0 = all)", 0, 5000, 0,
                          step=25, key=f"{key}_top")

    filters = {}
    with st.expander("Narrow it down (optional)"):
        pick = st.multiselect("Filter on", F["cats"], key=f"{key}_fdims")
        for dim in pick:
            import pivot as _PV
            tmp = (_PV._pf_prepare(df) if feed == "portfolio" else df.copy())
            col, _o = _PV._dim(tmp, dim, "_x")
            vals = sorted({str(v) for v in tmp[col].dropna().unique()})
            got = st.multiselect(dim, vals, key=f"{key}_f_{dim}")
            if got:
                filters[dim] = got

    if feed == "vfl" and "Discount %" in meas:
        st.warning(
            "**Discount % is a flag here, not a depth.** `Promotion Amount` has "
            "equalled the bill amount since June and menswear has never carried "
            "one, so read it as *whether* a promotion was recorded, not how deep "
            "it was.")
    cov = PV.coverage(df, feed)
    thin = [m for m in meas if cov.get(m, 1) < 0.5]
    if thin:
        st.info("Sparsely recorded in this feed, so a small total is probably "
                "missing data rather than a small number: "
                + ", ".join(f"**{m}** ({cov[m]:.0%} of rows)" for m in thin))

    if not rows or not meas:
        st.info("Pick at least one row field and one measure.")
        return

    try:
        frame, meta = PV.build(
            df, feed=feed, rows=rows, cols=None if across == "(none)" else across,
            measures=meas, date_from=f_from, date_to=f_to, filters=filters,
            top=int(top) or None)
    except Exception as e:                       # surface, never crash the tab
        st.error(f"Could not build that table: {e}")
        return
    if frame.empty:
        st.info(meta.get("note", "Nothing matches that selection."))
        return

    st.caption(f"**{len(frame):,} rows × {len(frame.columns)} columns** · "
               f"{meta['span']} · built from {meta['rows_out']:,} source rows"
               + (" · " + " · ".join(meta["filters"]) if meta["filters"] else ""))
    st.dataframe(frame, use_container_width=True, hide_index=True, height=420)

    name = " by ".join([", ".join(rows)] + ([across] if across != "(none)" else []))
    title = f"{'VFL' if feed == 'vfl' else 'Portfolio'} — {name}"
    meta["about"] = {
        "Feed": "VFL (bill lines)" if feed == "vfl" else "Portfolio (day x store)",
        "Rows": ", ".join(rows),
        "Across the top": across if across != "(none)" else "(none)",
        "Measures": ", ".join(meas),
        "Period": meta["span"],
        "Filters": "; ".join(meta["filters"]) or "(none)",
        "Source rows used": f"{meta['rows_out']:,} of {meta['rows_in']:,}",
        "Built": f"{pd.Timestamp.now():%d %b %Y %H:%M}",
        "Note": ("Ratios are re-derived at every level, so a total is not the "
                 "sum of the ratios above it."),
    }
    payload = PV.to_excel(frame, meta, title=title,
                          subtitle=f"Measures: {', '.join(meas)}")
    st.download_button(
        "⬇ Download (Excel)", payload, use_container_width=True, type="primary",
        file_name=RN.plain(title, asof, ".xlsx"),
        mime=("application/vnd.openxmlformats-officedocument"
              ".spreadsheetml.sheet"),
        key=f"{key}_dl")


# ---- Top-level data mode: whole-Portfolio breadth vs VFL depth ----
_MODE_VFL, _MODE_PORTFOLIO = "🔷 VFL", "🌐 Portfolio"
_mode = st.sidebar.radio(
    "Data view", [_MODE_VFL, _MODE_PORTFOLIO], key="data_mode", horizontal=True,
    label_visibility="collapsed",
    help="VFL = deep Manyavar/Mohey analytics. Portfolio = all stores, sales-only.")
if _mode == _MODE_PORTFOLIO:
    render_portfolio()
    st.stop()

try:
    df_all = get_data()
except FileNotFoundError as e:
    st.error(str(e))
    st.info(
        "**To get started:** drop the sales export at `data/sales.xlsx`, or set "
        "`SHEET_CSV_URL` in Streamlit secrets to a published Google Sheet."
    )
    st.stop()
except Exception as e:
    # Everything else that can go wrong with a sheet — revoked link, sharing
    # changed, a sign-in page served instead of CSV. `feed.py` names the cause;
    # this used to escape as a red traceback with a message about a connection
    # reset, whatever had actually happened.
    st.error(f"**The sales data could not be loaded.** {e}")
    st.info("Every figure on this page comes from that sheet, so the page "
            "stops here rather than showing part of one. Fix the source and "
            "press R to reload.")
    st.stop()

_gate(df_all, "vfl", date_col="date", store_col=L.COL_STORE_LABEL,
      value_col=L.COL_AMOUNT)

fresh = L.data_freshness(df_all)

# --------------------------------------------------------------------------- #
# Sidebar — exhaustive, cascading filters + view settings
# --------------------------------------------------------------------------- #
n_stores_all = df_all[L.COL_STORE_LABEL].nunique()
_regions_txt = ", ".join(
    r for r in PL.REGION_ORDER
    if r in set(df_all[L.COL_REGION].dropna().unique())) or "—"
st.sidebar.markdown(
    f'<div style="display:flex;align-items:center;gap:10px;margin:0 0 2px;">'
    f'<div style="width:38px;height:38px;border-radius:9px;background:{MAROON};'
    f'color:#fff;font-weight:800;font-size:23px;font-family:Georgia,serif;'
    f'display:flex;align-items:center;justify-content:center;flex:0 0 auto;">M</div>'
    f'<div style="font-size:19px;font-weight:800;color:{MAROON};line-height:1.12;">'
    f'VFL <span style="color:{GOLD};">×</span> Peanuts Retail</div></div>',
    unsafe_allow_html=True)
st.sidebar.caption(f"Store Count {n_stores_all} · {_regions_txt}")

min_d, max_d = fresh["min_date"].date(), fresh["max_date"].date()

# ---- Date: separate From / To pickers (one calendar each) ----
st.sidebar.markdown("#### 📅 Date")
start_d = st.sidebar.date_input("From", value=min_d, min_value=min_d,
                                max_value=max_d, key="f_from")
end_d = st.sidebar.date_input("To", value=max_d, min_value=min_d,
                              max_value=max_d, key="f_to")
if start_d > end_d:                     # tolerate an inverted pick, don't blank out
    st.sidebar.warning("From is after To — showing the range flipped.")
    start_d, end_d = end_d, start_d


def _msel(container, label, options, key):
    return container.multiselect(label, options, default=[], key=key)


# ---- Region (same dropdown format as the other filters) ----
with st.sidebar.expander("🧭 Region", expanded=False):
    sel_region = _msel(st, "Region",
                       sorted(df_all[L.COL_REGION].dropna().unique()), "f_region")
_rpool = df_all[df_all[L.COL_REGION].isin(sel_region)] if sel_region else df_all

# ---- Store (cascading: state → city → store) ----
with st.sidebar.expander("🏬 Store", expanded=False):
    sel_state = _msel(st, "State",
                      sorted(_rpool[L.COL_STATE].dropna().unique()), "f_state")
    pool = _rpool[_rpool[L.COL_STATE].isin(sel_state)] if sel_state else _rpool
    sel_city = _msel(st, "City",
                     sorted(pool[L.COL_CITY].dropna().unique()), "f_city")
    pool = pool[pool[L.COL_CITY].isin(sel_city)] if sel_city else pool
    sel_store = _msel(st, "Store",
                      sorted(pool[L.COL_STORE_LABEL].dropna().unique()), "f_store")

# ---- Product (cascading: brand → division → section → department) ----
with st.sidebar.expander("👕 Product", expanded=False):
    sel_brand = _msel(st, "Brand",
                      sorted(df_all[L.COL_BRAND].dropna().unique()), "f_brand")
    _bpool = df_all[df_all[L.COL_BRAND].isin(sel_brand)] if sel_brand else df_all
    sel_div = _msel(st, "Division",
                    sorted(_bpool[L.COL_DIVISION].dropna().unique()), "f_div")
    ppool = _bpool[_bpool[L.COL_DIVISION].isin(sel_div)] if sel_div else _bpool
    sel_sec = _msel(st, "Section",
                    sorted(ppool[L.COL_SECTION].dropna().unique()), "f_sec")
    ppool = ppool[ppool[L.COL_SECTION].isin(sel_sec)] if sel_sec else ppool
    sel_dep = _msel(st, "Department",
                    sorted(ppool[L.COL_DEPARTMENT].dropna().unique()), "f_dep")
    sel_mwc = _msel(st, "Men / Women / Child",
                    sorted(df_all[L.COL_MWC].dropna().unique()), "f_mwc")
    sel_size = _msel(st, "Size",
                     sorted(df_all[L.COL_SIZE].dropna().unique()), "f_size")
    sel_color = _msel(st, "Color",
                      sorted(df_all[L.COL_COLOR].dropna().unique()), "f_color")
    sel_style = _msel(st, "Style code",
                      sorted(df_all[L.COL_STYLE].dropna().unique()), "f_style")

# ---- People ----
with st.sidebar.expander("🧑‍💼 People", expanded=False):
    sel_sp = _msel(st, "Salesperson",
                   sorted(df_all[L.COL_SALESPERSON].dropna().unique()), "f_sp")

# ---- Growth / Degrowth (stores by YTD YoY — same dropdown format) ----
with st.sidebar.expander("🌱 Growth / Degrowth", expanded=False):
    sel_gd = _msel(st, "Growth / Degrowth", ["Growing", "De-Growing"], "f_gd")
    st.caption("Stores whose YTD sales are up / down vs last year "
               "(takeover-anchored, as of the date picker).")

gd_stores = None
if sel_gd:
    _yoy = L.store_yoy(df_all, kind="YTD", asof=pd.Timestamp(end_d))
    gd_stores = set()
    if "Growing" in sel_gd:
        gd_stores |= set(_yoy.loc[_yoy["growth"] > 0, L.COL_STORE_LABEL])
    if "De-Growing" in sel_gd:
        gd_stores |= set(_yoy.loc[_yoy["growth"] < 0, L.COL_STORE_LABEL])

_GRAN_OPTS = ["Day", "Week", "Month", "Quarter", "Year"]


def gran_control(key, label="Time granularity"):
    """Per-tab time-granularity picker (was a global sidebar setting).

    Lives with the charts it drives so the sidebar stays filters-only. Each
    caller keeps its own selection; Month is the default everywhere.
    """
    return st.radio(key=key, label=label, options=_GRAN_OPTS, index=2,
                    horizontal=True)


_FILTER_KEYS = ["f_region", "f_state", "f_city", "f_store", "f_brand",
                "f_div", "f_sec", "f_dep", "f_mwc", "f_size", "f_color", "f_style",
                "f_sp", "f_gd"]
if st.sidebar.button("↺ Reset all filters"):
    for _k in _FILTER_KEYS:
        st.session_state.pop(_k, None)
    st.rerun()

# ---- Apply filters ----
_CAT_FILTERS = [
    ("Region", L.COL_REGION, sel_region), ("State", L.COL_STATE, sel_state),
    ("City", L.COL_CITY, sel_city), ("Store", L.COL_STORE_LABEL, sel_store),
    ("Brand", L.COL_BRAND, sel_brand), ("Division", L.COL_DIVISION, sel_div),
    ("Section", L.COL_SECTION, sel_sec), ("Department", L.COL_DEPARTMENT, sel_dep),
    ("M/W/C", L.COL_MWC, sel_mwc), ("Size", L.COL_SIZE, sel_size),
    ("Color", L.COL_COLOR, sel_color), ("Style", L.COL_STYLE, sel_style),
    ("Salesperson", L.COL_SALESPERSON, sel_sp),
]


def _cat_mask(frame):
    m = pd.Series(True, index=frame.index)
    for _lbl, col, sel in _CAT_FILTERS:
        if sel and col in frame.columns:
            m &= frame[col].isin(sel)
    if gd_stores is not None:                       # growth/degrowth store filter
        m &= frame[L.COL_STORE_LABEL].isin(gd_stores)
    return m


cat_mask = _cat_mask(df_all)
date_mask = (df_all["date"].dt.date >= start_d) & (df_all["date"].dt.date <= end_d)
df = df_all[cat_mask & date_mask].copy()
# Executive / report YoY need full history — apply all filters EXCEPT date range.
df_exec = df_all[cat_mask].copy()

active_filters = [(lbl, sel) for lbl, _col, sel in _CAT_FILTERS if sel]
if sel_gd:
    active_filters.append(("Growth/Degrowth", sel_gd))

st.sidebar.markdown("---")
st.sidebar.caption(
    f"**Data through:** {fresh['max_date']:%d %b %Y}  \n**Rows:** {fresh['rows']:,}  \n"
    f"**Loaded:** {data_loaded_at():%d %b, %I:%M %p} IST")
_vfl_prov = vfl_provisional_date()
if _vfl_prov is not None:
    # The latest day came from the night fill, before it reached this sheet.
    # It carries sales, brand line, gender and units but no bill-level detail,
    # so say so rather than let a coarse day pass for a settled one.
    _pfrom, _pest = _load_cached()[3], _load_cached()[4]
    _span = (f"{_pfrom:%d %b} – {_vfl_prov:%d %b}** are"
             if _pfrom is not None and _pfrom < _vfl_prov
             else f"{_vfl_prov:%d %b}** is")
    # ★ 13 Nov 2026: with the intake form discontinued EVERY store would be listed here every night,
    # so the note is off with the form (Manav: no replacement line). Returns with intake_brands.IN_USE.
    _est = (f" Brand split **estimated** from the last 4 weeks for store "
            f"{', '.join(str(c) for c in _pest)} (intake form not filed)."
            if _pest and __import__("intake_brands").in_use() else "")
    st.sidebar.warning(
        f"**{_span} provisional — typed into Peanuts Total, not yet in the "
        f"VFL sheet. Its "
        f"**sales and units are counted**; it carries no bill numbers, so "
        f"**bills and average ticket stop at the day before** and the division, "
        f"category and salesperson breakdowns do not have it yet.{_est}")
if st.sidebar.button("🔄 Refresh data now"):
    _load_cached.clear()
    _load_portfolio_cached.clear()
    _clear_quick_caches()
    st.rerun()

if df.empty:
    st.warning("No data for the selected filters.")
    st.stop()


# --------------------------------------------------------------------------- #
# Generic chart renderer (shared by Build-your-view and curated tabs)
# --------------------------------------------------------------------------- #
CHART_TYPES = ["Bar", "Horizontal bar", "Line", "Area", "Pie / Donut",
               "Treemap", "Heatmap (pivot)", "Table"]


def draw_view(cfg: dict, height: int = 360):
    """Render one configured view as a numbers table (charts removed — numbers only)."""
    view = L.build_view(
        df, cfg["metric"], cfg["group_dim"],
        split_dim=cfg.get("split_dim"), top=cfg.get("top"),
    )
    data = view["data"].copy()
    is_money = view["is_money"]
    order = view["order"]
    has_split = view["split_dim"] is not None

    if data.empty:
        st.info("No data for this view.")
        return

    # Keep categorical/time order consistent.
    data["group"] = pd.Categorical(data["group"], categories=order, ordered=True)
    data = data.sort_values("group")

    if has_split:
        pivot = data.pivot_table(index="group", columns="split", values="value",
                                 aggfunc="sum", observed=True).reset_index()
        pivot = pivot.rename(columns={"group": cfg["group_dim"]})
        if is_money:
            for c in pivot.columns[1:]:
                pivot[c] = pivot[c].map(lambda v: fmt_in(v, 2))
        _safe_dataframe(pivot, use_container_width=True, hide_index=True)
    else:
        t = data[["group", "value"]].rename(columns={"group": cfg["group_dim"]})
        if is_money:
            t[view["metric"]] = t.pop("value").map(lambda v: fmt_in(v, 2))
            _safe_dataframe(t, use_container_width=True, hide_index=True)
        else:
            t = t.rename(columns={"value": view["metric"]})
            _safe_dataframe(
                t, use_container_width=True, hide_index=True,
                column_config={view["metric"]:
                               st.column_config.NumberColumn(format="%.2f")},
            )


def exec_window_row(title, r):
    """One executive window (MTD/QTD/YTD…) as YoY KPI cards, from a result dict."""
    cs, ce = r["cur_window"]
    ps, pe = r["prior_window"]
    rng = (f"`{cs:%d %b %Y} → {ce:%d %b %Y}` &nbsp;·&nbsp; "
           f"vs LY `{ps:%d %b %Y} → {pe:%d %b %Y}`") if cs is not None else ""
    st.markdown(f"**{title}** &nbsp; {rng}")
    cols = st.columns(4)
    specs = [
        ("Sales", inr(r["cur"]["sales"]), r["growth"]["sales"]),
        ("Bills", f'{r["cur"]["bills"]:,}', r["growth"]["bills"]),
        ("Units", f'{r["cur"]["units"]:,}', r["growth"]["units"]),
        ("Avg Bill", inr(r["cur"]["atv"]), r["growth"]["atv"]),
    ]
    for col, (lbl, val, g) in zip(cols, specs):
        col.markdown(kpi_card(lbl, val, g), unsafe_allow_html=True)


# --------------------------------------------------------------------------- #
# Header + tabs
# --------------------------------------------------------------------------- #
st.title("Sales Dashboard")
scope = f"{len(sel_store)} store(s)" if sel_store else f"all {n_stores_all} stores"
_dlabel = (f"{start_d:%d %b %Y}" if start_d == end_d
           else f"{start_d:%d %b %Y} → {end_d:%d %b %Y}")
st.caption(f"VFL × Peanuts Retail · {scope} · {_dlabel}")

# Store & value movement (MTD / YTD, YoY) — respects filters + as-of date.
_mv = L.movement_summary(df_exec, asof=pd.Timestamp(end_d))
_m, _y = _mv["MTD"], _mv["YTD"]
GRN, RED = "#137a3a", "#C0143C"
_c = st.columns(4)
_c[0].markdown(stat_card("MTD · Stores", [
    ("Total Stores", f"{_m['total']}", INK),
    ("Growing", f"{_m['growing']}", GRN),
    ("De-Growing", f"{_m['degrowing']}", RED)]), unsafe_allow_html=True)
_c[1].markdown(stat_card("YTD · Stores", [
    ("Total Stores", f"{_y['total']}", INK),
    ("Growing", f"{_y['growing']}", GRN),
    ("De-Growing", f"{_y['degrowing']}", RED)]), unsafe_allow_html=True)
_c[2].markdown(stat_card("MTD · Growth / Degrowth Value", [
    ("Total (Net)", inr(_m["net_value"]), GRN if _m["net_value"] >= 0 else RED),
    ("Growth Value", inr(_m["growth_value"]), GRN),
    ("Degrowth Value", inr(_m["degrowth_value"]), RED)]), unsafe_allow_html=True)
_c[3].markdown(stat_card("YTD · Growth / Degrowth Value", [
    ("Total (Net)", inr(_y["net_value"]), GRN if _y["net_value"] >= 0 else RED),
    ("Growth Value", inr(_y["growth_value"]), GRN),
    ("Degrowth Value", inr(_y["degrowth_value"]), RED)]), unsafe_allow_html=True)

# Active-filter chips.
if active_filters:
    chips = " ".join(
        f'<span style="background:#F1E9DA;color:#7A1F2B;border-radius:10px;'
        f'padding:2px 9px;margin:2px;font-size:.74rem;font-weight:600;'
        f'display:inline-block;">{lbl}: {", ".join(map(str, sel[:3]))}'
        f'{f" +{len(sel) - 3}" if len(sel) > 3 else ""}</span>'
        for lbl, sel in active_filters)
    st.markdown("**Filters:** " + chips, unsafe_allow_html=True)

# --------------------------------------------------------------------------- #
# Gender / Brand growth-degrowth rendering helpers
# --------------------------------------------------------------------------- #
GD_MONEY = ["YTD LY", "YTD TY", "MTD LY", "MTD TY", "Day Sales", "Month Sale LY",
            "Projected MTD", "LY Full Sales", "Projected YTD"]
GD_PCT = ["GD YTD %", "GD MTD %"]
GD_ORDER = ["YTD LY", "YTD TY", "GD YTD %", "MTD LY", "MTD TY", "GD MTD %",
            "Day Sales", "Month Sale LY", "Projected MTD", "LY Full Sales",
            "Projected YTD"]


def _gd_total(rows_df, label_cols, label):
    """A totals row: sum money cols, recompute GD% from the summed LY/TY."""
    r = {c: "" for c in rows_df.columns}
    for c in label_cols:
        r[c] = ""
    r[label_cols[0]] = label
    for c in GD_MONEY:
        if c in rows_df.columns:
            r[c] = pd.to_numeric(rows_df[c], errors="coerce").sum()
    r["GD YTD %"] = ((r["YTD TY"] - r["YTD LY"]) / r["YTD LY"] * 100
                     if r.get("YTD LY") else None)
    r["GD MTD %"] = ((r["MTD TY"] - r["MTD LY"]) / r["MTD LY"] * 100
                     if r.get("MTD LY") else None)
    return r


def render_gd_table(disp, label_cols, key, region_grouped=False):
    """Render a growth/degrowth DataFrame styled like the source sheet: money
    columns, red/green GD%, region subtotals (optional) + grand total, CSV/PNG."""
    cols = list(label_cols) + [c for c in GD_ORDER if c in disp.columns]
    disp = disp[cols].copy()
    rows, rtypes = [], []
    if region_grouped and "Region" in disp.columns:
        for reg in [r for r in PL.REGION_ORDER if r in disp["Region"].unique()]:
            sub = disp[disp["Region"] == reg]
            for _, rr in sub.iterrows():
                rows.append(rr.to_dict())
                rtypes.append("store")
            rows.append(_gd_total(sub, label_cols, f"{reg} Total"))
            rtypes.append("subtotal")
    else:
        for _, rr in disp.iterrows():
            rows.append(rr.to_dict())
            rtypes.append("store")
    rows.append(_gd_total(disp, label_cols, "Grand Total"))
    rtypes.append("grand")
    table = pd.DataFrame(rows)[cols]

    money = [c for c in GD_MONEY if c in cols]
    st.markdown(
        styled_report_html(table, money_cols=money, pct_cols=GD_PCT,
                           sign_cols=GD_PCT, row_types=rtypes),
        unsafe_allow_html=True)
    st.write("")
    st.download_button("⬇ Download (CSV)", table.to_csv(index=False).encode(),
                       file_name=RN.from_key(key, ".csv"), mime="text/csv",
                       key=f"{key}_csv", use_container_width=True)
    return table


def gd_asof_note(picker_date):
    """As-of date for the G/D tabs — always live to the date picker.

    These used to carry a Live/Month-end toggle, with the VFL tabs defaulting to
    month-end so they reproduced the monthly review sheet. Live-to-date is now
    the only basis: the reports are read as a current view of trading, not as a
    reconstruction of a past review, and two bases meant two sets of numbers to
    explain. A month-end view is still reachable by setting the sidebar To date
    to a month end.
    """
    asof = pd.Timestamp(picker_date)
    st.caption(f"Live to **{asof:%d %b %Y}** (follows the date picker). "
               "Stores counted from their takeover date.")
    return asof


def _grouped_gd_rows(detail, sum_cols, pct_fill, label_cols):
    """Region → Store → row grouping shared by the detailed pages-10-15 views.
    Emits data rows + a per-store total (only when a store has >1 sub-row),
    region subtotals, and a grand total. `sum_cols` are summed on total rows;
    `pct_fill(total_dict, sub_df)` sets the %/derived columns. Returns
    (rows, row_types)."""
    def total_row(sub, put_col, label):
        r = {c: "" for c in detail.columns}
        r[put_col] = label
        for c in sum_cols:
            r[c] = pd.to_numeric(sub[c], errors="coerce").sum()
        pct_fill(r, sub)
        return r

    rows, rtypes = [], []
    for reg in [r for r in PL.REGION_ORDER if r in detail["Region"].unique()]:
        rsub = detail[detail["Region"] == reg]
        for code in pd.unique(rsub["Store Code"]):
            ssub = rsub[rsub["Store Code"] == code]
            for _, rr in ssub.iterrows():
                rows.append(rr.to_dict())
                rtypes.append("store")
            if len(ssub) > 1:                      # per-store total, gender-split
                tr = total_row(ssub, "Gender", "Total")
                tr["Store Code"] = code
                tr["Location"] = ssub["Location"].iloc[0]
                rows.append(tr)
                rtypes.append("storetotal")
        rows.append(total_row(rsub, "Region", f"{reg} Total"))
        rtypes.append("subtotal")
    rows.append(total_row(detail, "Region", "Grand Total"))
    rtypes.append("grand")
    return rows, rtypes


def render_gd_grouped(detail, key):
    """Store × gender growth/degrowth, PDF pages 10-12 format: Region → Store →
    Gender, per-store totals, region subtotals, grand total; full GD columns.
    Rendered compact (wrapped headers, tight columns, whole-rupee) so all 16
    columns fit on one screen without horizontal scrolling."""
    label_cols = ["Region", "Master Location", "Store Code", "Location", "Gender"]
    cols = label_cols + [c for c in GD_ORDER if c in detail.columns]
    detail = detail[cols].copy()

    def pct_fill(r, _sub):
        r["GD YTD %"] = ((r["YTD TY"] - r["YTD LY"]) / r["YTD LY"] * 100
                         if r.get("YTD LY") else None)
        r["GD MTD %"] = ((r["MTD TY"] - r["MTD LY"]) / r["MTD LY"] * 100
                         if r.get("MTD LY") else None)

    rows, rtypes = _grouped_gd_rows(
        detail, [c for c in GD_MONEY if c in cols], pct_fill, label_cols)
    table = pd.DataFrame(rows)[cols]
    money = [c for c in GD_MONEY if c in cols]
    st.markdown(
        styled_report_html(table, money_cols=money, pct_cols=GD_PCT,
                           sign_cols=GD_PCT, row_types=rtypes, compact=True),
        unsafe_allow_html=True)
    st.write("")
    st.download_button("⬇ Download (CSV)", table.to_csv(index=False).encode(),
                       file_name=RN.from_key(key, ".csv"), mime="text/csv",
                       key=f"{key}_csv", use_container_width=True)
    return table


def render_gender_mix_grouped(detail, key):
    """Store × gender contribution %, PDF pages 13-15 format: Region → Store →
    Gender, per-store totals (=100%), region subtotals, grand total."""
    cols = ["Region", "Master Location", "Store Code", "Location", "Gender",
            "MTD TY", "Contrib MTD %", "YTD TY", "Contrib YTD %"]
    cols = [c for c in cols if c in detail.columns]
    detail = detail[cols].copy()

    def pct_fill(r, _sub):
        r["Contrib MTD %"] = 100.0
        r["Contrib YTD %"] = 100.0

    rows, rtypes = _grouped_gd_rows(
        detail, ["MTD TY", "YTD TY"], pct_fill, cols)
    table = pd.DataFrame(rows)[cols]
    st.markdown(
        styled_report_html(table, money_cols=["MTD TY", "YTD TY"],
                           pct_cols=["Contrib MTD %", "Contrib YTD %"],
                           row_types=rtypes),
        unsafe_allow_html=True)
    st.write("")
    st.download_button("⬇ Download (CSV)", table.to_csv(index=False).encode(),
                       file_name=RN.from_key(key, ".csv"), mime="text/csv",
                       key=f"{key}_csv", use_container_width=True)
    return table


def build_store_brand_gd(detail):
    """Store × brand-line G/D grouped for display: per store, MEN brand-lines +
    MEN Total (peach), WOMEN brand-lines + WOMEN Total (peach), a store total
    (blue block), then region subtotals (pink) and a grand total (green).
    Returns (table, cols, rtypes)."""
    label_cols = ["Region", "Master Location", "Store Code", "Location", "Brand"]
    val_order = [c for c in GD_ORDER if c in detail.columns]
    out_cols = label_cols + val_order

    def total_row(sub, put_col, label):
        r = {c: "" for c in out_cols}
        r[put_col] = label
        for c in GD_MONEY:
            if c in val_order:
                r[c] = pd.to_numeric(sub[c], errors="coerce").sum()
        r["GD YTD %"] = ((r["YTD TY"] - r["YTD LY"]) / r["YTD LY"] * 100
                         if r.get("YTD LY") else None)
        r["GD MTD %"] = ((r["MTD TY"] - r["MTD LY"]) / r["MTD LY"] * 100
                         if r.get("MTD LY") else None)
        return r

    rows, rtypes = [], []
    for reg in [r for r in PL.REGION_ORDER if r in detail["Region"].unique()]:
        rsub = detail[detail["Region"] == reg]
        for code in pd.unique(rsub["Store Code"]):
            ssub = rsub[rsub["Store Code"] == code]
            loc = ssub["Location"].iloc[0]
            for gender in ["MEN", "WOMEN"]:
                gsub = ssub[ssub["Gender"] == gender]
                if gsub.empty:
                    continue
                for _, rr in gsub.iterrows():
                    rows.append({c: rr[c] for c in out_cols})
                    rtypes.append("store")
                gt = total_row(gsub, "Brand", f"{gender} Total")
                gt["Location"], gt["Store Code"] = loc, code
                rows.append(gt)
                rtypes.append("storetotal")            # peach gender subtotal
            stt = total_row(ssub, "Brand", "Store Total")
            stt["Location"], stt["Store Code"] = loc, code
            rows.append(stt)
            rtypes.append("block")                     # blue store total
        rows.append(total_row(rsub, "Region", f"{reg} Total"))
        rtypes.append("subtotal")                      # pink region subtotal
    rows.append(total_row(detail, "Region", "Grand Total"))
    rtypes.append("grand")                             # green grand total
    return pd.DataFrame(rows)[out_cols], out_cols, rtypes


def render_store_brand_gd(detail, key):
    """Render the store × brand-line G/D table (widest sheet → compact)."""
    table, cols, rtypes = build_store_brand_gd(detail)
    money = [c for c in GD_MONEY if c in cols]
    st.markdown(
        styled_report_html(table, money_cols=money, pct_cols=GD_PCT,
                           sign_cols=GD_PCT, row_types=rtypes, compact=True),
        unsafe_allow_html=True)
    st.write("")
    st.download_button("⬇ Download (CSV)", table.to_csv(index=False).encode(),
                       file_name=RN.from_key(key, ".csv"), mime="text/csv",
                       key=f"{key}_csv", use_container_width=True)
    return table


def render_loc_gd(detail, key):
    """City / location-wise G/D: stores grouped by city with per-city subtotals
    and a grand total (mirrors the source LOC_WISE_GD sheet)."""
    label_cols = ["City", "Region", "Store Code", "Location"]
    cols = label_cols + [c for c in GD_ORDER if c in detail.columns]
    disp = detail[cols].copy()
    rows, rtypes = [], []
    for city in [c for c in pd.unique(disp["City"]) if pd.notna(c)]:
        sub = disp[disp["City"] == city]
        for _, rr in sub.iterrows():
            rows.append(rr.to_dict())
            rtypes.append("store")
        rows.append(_gd_total(sub, label_cols, f"{city} Total"))
        rtypes.append("subtotal")
    rows.append(_gd_total(disp, label_cols, "Grand Total"))
    rtypes.append("grand")
    table = pd.DataFrame(rows)[cols]
    money = [c for c in GD_MONEY if c in cols]
    st.markdown(
        styled_report_html(table, money_cols=money, pct_cols=GD_PCT,
                           sign_cols=GD_PCT, row_types=rtypes, compact=True),
        unsafe_allow_html=True)
    st.write("")
    st.download_button("⬇ Download (CSV)", table.to_csv(index=False).encode(),
                       file_name=RN.from_key(key, ".csv"), mime="text/csv",
                       key=f"{key}_csv", use_container_width=True)
    return table


def render_monthly_contrib(mc, key):
    """Monthly-contribution table + a grand-total row."""
    grand = mc["Total Sale"].sum()
    tot = {"Month": "Grand Total", "East & NE": mc["East & NE"].sum(),
           "South": mc["South"].sum(), "Total Sale": grand,
           "Month Contrib %": 100.0,
           "East & NE %": (mc["East & NE"].sum() / grand * 100) if grand else None,
           "South %": (mc["South"].sum() / grand * 100) if grand else None}
    disp = pd.concat([mc, pd.DataFrame([tot])], ignore_index=True)
    rtypes = ["store"] * len(mc) + ["grand"]
    st.markdown(
        styled_report_html(disp, money_cols=["East & NE", "South", "Total Sale"],
                           pct_cols=["Month Contrib %", "East & NE %", "South %"],
                           row_types=rtypes),
        unsafe_allow_html=True)
    st.write("")
    st.download_button("⬇ Download (CSV)", disp.to_csv(index=False).encode(),
                       file_name=RN.from_key(key, ".csv"), mime="text/csv",
                       key=f"{key}_csv", use_container_width=True)
    return disp


def render_productivity(pr, key):
    """Store productivity table (SBA/CA area, YTD, GD%, op days, avg day/month
    sale, PSFPD), region-grouped with subtotals where ratios are recomputed."""
    cols = ["Region", "Store Code", "Location", "City", "SBA", "CA", "YTD LY",
            "YTD TY", "GD YTD %", "Op Days", "Avg Day Sale", "Avg Month Sale", "PSFPD"]
    money = ["YTD LY", "YTD TY", "Avg Day Sale", "Avg Month Sale", "PSFPD"]
    intcols = ["SBA", "CA", "Op Days"]

    def total(sub, label):
        ca = pd.to_numeric(sub["CA"], errors="coerce").sum()
        ly = pd.to_numeric(sub["YTD LY"], errors="coerce").sum()
        ty = pd.to_numeric(sub["YTD TY"], errors="coerce").sum()
        opd = pd.to_numeric(sub["Op Days"], errors="coerce").mean()
        return {"Region": label, "Store Code": "", "Location": "", "City": "",
                "SBA": pd.to_numeric(sub["SBA"], errors="coerce").sum(), "CA": ca,
                "YTD LY": ly, "YTD TY": ty,
                "GD YTD %": ((ty - ly) / ly * 100) if ly else None,
                "Op Days": opd,
                "Avg Day Sale": ty / opd if opd else None,
                "Avg Month Sale": (ty / opd * 30) if opd else None,
                "PSFPD": (ty / opd / ca) if ca and opd else None}

    rows, rtypes = [], []
    for reg in [r for r in PL.REGION_ORDER if r in pr["Region"].unique()]:
        sub = pr[pr["Region"] == reg]
        for _, r in sub.iterrows():
            rows.append(r.to_dict())
            rtypes.append("store")
        rows.append(total(sub, f"{reg} Total"))
        rtypes.append("subtotal")
    rows.append(total(pr, "Grand Total"))
    rtypes.append("grand")
    table = pd.DataFrame(rows)[cols]

    def _intfmt(v):
        try:
            return f"{float(v):,.0f}" if pd.notna(v) and str(v) != "" else ""
        except (TypeError, ValueError):
            return str(v)
    for c in intcols:
        table[c] = table[c].map(_intfmt)

    st.markdown(
        styled_report_html(table, money_cols=money, pct_cols=["GD YTD %"],
                           sign_cols=["GD YTD %"], row_types=rtypes),
        unsafe_allow_html=True)
    st.write("")
    st.download_button("⬇ Download (CSV)", table.to_csv(index=False).encode(),
                       file_name=RN.from_key(key, ".csv"), mime="text/csv",
                       key=f"{key}_csv", use_container_width=True)
    return table


# Top-level navigation (NOT st.tabs, which snaps back to the first tab on every
# rerun). EVERY section is a pill, wrapped over as many rows as it takes.
# Selection lives in session_state (active_nav), so it PERSISTS on rerun.
_TAB_LABELS = [
    "🧮 Excel Builder",                  # ★ 6 Nov 2026: the landing page (active_nav starts at _PILL_TABS[0])
    "🧾 VFL G/D", "🧾 VFL Gender", "📄 REPORTS PDF", "🖼️ REPORTS IMAGES",
    # ★ 13 Nov 2026: hidden, the intake form is discontinued; returns with intake_brands.IN_USE.
    *(["📝 Intake vs Tableau"] if __import__("intake_brands").in_use() else []),
    "📋 MTD / YTD Report", "📉 Degrowth", "🔎 Degrowth Drivers",
    "💸 DB REPORTS", "🌸 VFL 10 · Menswear & Womenswear Area Vs Sales %",
    "🎁 VFL 13 · Loyalty", "📦 VFL 14 · Online orders, transfers & stock out", "⭐ Google Reviews", "🗓️ Day calendar",
    "🧑‍🤝‍🧑 Gender G/D", "🏷️ Brand G/D", "🏬 Store × Brand G/D",
    "⚖️ Gender Mix",
    "📊 Executive", "🎯 Day Targets", "🏙️ City-wise G/D", "📅 Monthly Contribution",
    "📐 Store Productivity", "Overview", "🏬 Stores",
    "✂️ Alterations", "↩️ GRT", "🏢 B2B", "🖥️ Stores", "🔧 Build your view", "Trends",
    "Category mix", "Salespeople",
    "Customers", "Colors & sizes", "🎨 Brand Studio",
]
# ★ ALL OF THEM ON SCREEN (21 Aug). Twelve sections used to sit behind a "More"
# popover, which is where a report goes to be forgotten. The pills wrap; nothing
# is hidden.
_PILL_TABS = _TAB_LABELS

if st.session_state.get("active_nav") not in _PILL_TABS:   # e.g. a section that has been switched off
    st.session_state["active_nav"] = _PILL_TABS[0]
    st.session_state["nav_pills"] = _PILL_TABS[0]


def _on_pills():                      # a pill was clicked → it becomes the section
    v = st.session_state.get("nav_pills")
    if v:
        st.session_state["active_nav"] = v


nav = st.session_state["active_nav"]

# A section chosen before this change may have left `nav_pills` empty; without
# this the whole strip would render with nothing selected and the page would
# look like it had lost its place.
if st.session_state.get("nav_pills") is None and nav in _PILL_TABS:
    st.session_state["nav_pills"] = nav

st.segmented_control("Section", _PILL_TABS, key="nav_pills",
                     on_change=_on_pills, label_visibility="collapsed")

# =========================================================================== #
# DAY CALENDAR — last year's version of this month, day by day
# =========================================================================== #
if nav == "🗓️ Day calendar":
    st.subheader("Last year, day by day")
    st.caption(
        "What the rest of this month looked like a year ago, so you know what "
        "is coming. Pick a store; the calendar shows every day of that month."
    )
    import daycal as _dc
    _mst = L.load_store_master()
    _code_of = {}
    for _n, _c in zip(_mst["tableau_name"], _mst["code"]):
        _code_of.setdefault(str(_n), []).append(_c)
    _live, _shut = _dc.live_labels(
        df_all[L.COL_STORE_LABEL].dropna().unique(), _code_of,
        L.closed_map(), pd.Timestamp(end_d))
    render_day_calendar(
        df_all, date_col="date", value_col=L.COL_AMOUNT,
        store_col=L.COL_STORE_LABEL, asof=pd.Timestamp(end_d),
        key="vfl_cal", label="store", live=_live, shut=_shut)


# =========================================================================== #
# BRAND STUDIO — Manav 19 Dec (#70): a drag-and-drop studio with every brand element; build a card, letterhead,
# greeting or post, download PNG / print-ready PDF. Runs entirely in the browser (brand_studio/dist, built by
# brand_studio/build.mjs); nothing typed into it is sent to this server. Designs + details stay in that browser.
# =========================================================================== #
if nav == "🎨 Brand Studio":
    _bs = __import__("pathlib").Path(__file__).with_name("brand_studio") / "dist" / "brand-studio.html"
    st.caption("Pick what you're making, start from a template, drag things around, then download a PNG or a "
               "print-ready PDF. Everything stays in your browser — nothing you type is uploaded.")
    if _bs.exists():
        _html = _bs.read_text(encoding="utf-8")
        components.html(_html, height=880, scrolling=False)
        st.download_button("⬇ Keep the studio on this computer (works offline)", _html.encode("utf-8"),
                           file_name="Peanuts Brand Studio.html", mime="text/html", key="bs_dl")
    else:
        st.error("Brand Studio files are missing from this build (brand_studio/dist/brand-studio.html).")


# =========================================================================== #
# ALTERATIONS & PARKING — the store-kept workbooks in Drive
# =========================================================================== #


def rupees(x) -> str:
    """Whole rupees, Indian grouping: ₹28,66,749. The alterations tab reads like
    the books it summarises (Manav, 4 Oct), not in lakhs."""
    return "—" if x is None or pd.isna(x) else "₹" + fmt_in(x, 0)


# =========================================================================== #
# INTAKE vs TABLEAU — what the managers typed at night, against the till
# =========================================================================== #
@st.cache_data(ttl=600, show_spinner=False)
def _intake_filings():
    """The form, read every ten minutes: managers file through the evening."""
    import intake_brands as IB
    import intake_check as IC
    try:
        return IC.filings(IB.read_responses(), IB.mail_map()), None
    except Exception as e:                       # say why, never a blank tab
        return pd.DataFrame(), f"{type(e).__name__}: {e}"


if nav == "📝 Intake vs Tableau" and __import__("intake_brands").in_use():
    import intake_check as IC
    st.subheader("Intake vs Tableau")
    st.caption(
        "What each store manager typed in the night intake form, against the same day "
        "in Tableau once the VFL sheet is updated in the morning. **Tableau is the "
        "truth**: a difference is typed minus Tableau, so a positive number means the "
        "store over-reported. Differences of ₹5 or less are rounding and count as a "
        "match. Only settled Tableau days are used, never the provisional night figure.")
    _fil, _ferr = _intake_filings()
    if _ferr:
        st.error(f"The intake form could not be read: {_ferr}")
    _tab = IC.tableau(get_data(), L)
    _m = L.load_store_master()
    _names = {int(c): n for c, n in zip(pd.to_numeric(_m["code"], errors="coerce"),
                                        _m["tableau_name"]) if pd.notna(c)}
    if _fil.empty or _tab.empty:
        st.info("Nothing to compare yet: " + ("no filings in the intake form." if _fil.empty
                                              else "no settled Tableau days."))
    else:
        _both = sorted(set(_fil["date"]) & set(_tab["date"]))
        _last_t = _tab["date"].max()
        _default = (_both[-1] if _both else _last_t).date()
        _day = pd.Timestamp(st.date_input(
            "Day", value=_default, min_value=_fil["date"].min().date(),
            max_value=max(_fil["date"].max(), _last_t).date(), key="ivt_day",
            help="Defaults to the latest day that has both filings and Tableau."))
        _cmp = IC.compare(_day, _fil, _tab, _names)
        _exp = IC.expected(_fil, _day)
        _off = _cmp[(_cmp["status"] == "Not filed") & ~_cmp["code"].isin(_exp)]
        _cmp = _cmp[~((_cmp["status"] == "Not filed") & ~_cmp["code"].isin(_exp))]
        _n = _cmp["status"].value_counts()
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Filed", int(sum(_n.get(k, 0) for k in ("Matches", "Differs", "Waiting for Tableau"))))
        c2.metric("Match Tableau", int(_n.get("Matches", 0)))
        c3.metric("Differ", int(_n.get("Differs", 0)))
        c4.metric("Expected, not filed", int(_n.get("Not filed", 0)),
                  help=f"Stores that filed at least once in the last {IC.EXPECT_DAYS} days.")
        if _day > _last_t:
            st.warning(f"Tableau runs to {_last_t:%d %b %Y}; {_day:%d %b} is not in it yet.")
        if _cmp.empty:
            st.info(f"No filings and no expected stores for {_day:%d %b %Y}.")
        else:
            def _pair(r, k, money=True):
                t, b = r.get(f"{k}_typed"), r.get(f"{k}_tableau")
                f = (lambda x: "—" if x is None or pd.isna(x) else (fmt_in(x, 0) if money else f"{int(x)}"))
                return f"{f(t)} / {f(b)}"

            def _delta(x, money=True):
                if x is None or pd.isna(x):
                    return ""
                if abs(x) < 0.5:
                    return "0"
                return ("+" if x > 0 else "−") + (fmt_in(abs(x), 0) if money else f"{int(abs(x))}")

            _view = pd.DataFrame({
                "Store": _cmp["store"],
                "Status": _cmp["status"],
                "Day sales: typed / Tableau": [_pair(r, "sales") for _, r in _cmp.iterrows()],
                "Difference": [_delta(x) for x in _cmp["sales_diff"]],
                "Manyavar ±": [_delta(x) for x in _cmp["manyavar_diff"]],
                "Mohey ±": [_delta(x) for x in _cmp["mohey_diff"]],
                "Twamev ±": [_delta(x) for x in _cmp["twamev_diff"]],
                "Bills: typed / Tableau": [_pair(r, "bills", False) for _, r in _cmp.iterrows()],
                "Pieces: typed / Tableau": [_pair(r, "units", False) for _, r in _cmp.iterrows()],
                "Note": _cmp["hint"].fillna(""),
            })

            def _row_style(row):
                col = {"Differs": "color:#a3342a", "Not filed": "color:#8a6216"}.get(row["Status"], "")
                return [col] * len(row)
            st.dataframe(_view.style.apply(_row_style, axis=1), hide_index=True,
                         width="stretch")
        if len(_off):
            st.caption("Not on the form yet (no filing in the last "
                       f"{IC.EXPECT_DAYS} days, though Tableau shows sales): "
                       + ", ".join(_off["store"].tolist()) + ".")
        with st.expander("Each store's record, last 30 days"):
            _tr = IC.track_record(_fil, _tab, _names, _day - pd.Timedelta(days=29), _day)
            if _tr.empty:
                st.caption("No filings in this window.")
            else:
                st.dataframe(pd.DataFrame({
                    "Store": _tr["store"], "Filings": _tr["filings"],
                    "Checked against Tableau": _tr["checked"], "Matched": _tr["matched"],
                    "Match rate": [("" if v is None or pd.isna(v) else f"{v:.0f}%") for v in _tr["match_rate"]],
                    "Typical sales gap": [("" if v is None or pd.isna(v) else "₹" + fmt_in(v, 0)) for v in _tr["typical_gap"]],
                }), hide_index=True, width="stretch")


@st.cache_data(ttl=3600, show_spinner=False)
def _grt_data():
    """Every store's newest GoodsReturn_FY export, hourly at most (grt.py). Nightly files, so an hour is plenty."""
    import grt as G
    df, status = G.load()
    return df, status, G.last_problem()


# =========================================================================== #
# GRT — goods returned to VFL, every store (Manav, 19 Nov 2026)
# =========================================================================== #
if nav == "↩️ GRT":
    import grt as G
    st.subheader("GRT · goods returned to VFL")
    st.caption("Every GRT the stores raise, from each store's own nightly POS export in its Drive folder "
               "(GoodsReturn_FY). Value is the GRT invoice total **including GST**. Updates by itself when the "
               "stores' nightly reports land; nothing is typed.")
    with st.spinner("Reading the stores' GRT exports…"):
        _gdf, _gst, _gprob = _grt_data()
    if _gdf.empty:
        st.error("**No GRT data could be read.** " + (_gprob or "no store has a GoodsReturn_FY export."))
    else:
        _today = pd.Timestamp(end_d).date()
        _c1, _c2, _c3 = st.columns([2, 2, 3])
        with _c1:
            _rng = st.date_input("Dates", value=(_today.replace(day=1), max(_gdf["Date"])),
                                 min_value=min(_gdf["Date"]), max_value=max(max(_gdf["Date"]), _today), key="grt_dates")
        with _c2:
            _regs = st.multiselect("Region", PL.REGION_ORDER, default=PL.REGION_ORDER, key="grt_reg")
        with _c3:
            _all_st = sorted(_gdf["Store Name"].unique())
            _sts = st.multiselect("Stores", _all_st, default=[], placeholder="All stores", key="grt_st")
        _d0, _d1 = (_rng if isinstance(_rng, (list, tuple)) and len(_rng) == 2 else (_rng, _rng))
        _f = _gdf[(_gdf["Date"] >= _d0) & (_gdf["Date"] <= _d1) & (_gdf["Region"].isin(_regs))]
        if _sts:
            _f = _f[_f["Store Name"].isin(_sts)]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("GRTs", f"{len(_f):,}")
        m2.metric("Pieces", f"{_f['Qty'].sum():,.0f}")
        m3.metric("Value incl. GST", rupees(_f["Value"].sum()))
        m4.metric("Stores", f"{_f['Store Code'].nunique()}")
        _sum = G.by_store(_f)
        st.markdown(f"**Store-wise · {_d0:%d %b %Y} – {_d1:%d %b %Y}**")
        st.dataframe(_sum.drop(columns=["Region"]).style.format({"Value": lambda v: rupees(v), "Qty": "{:,.0f}",
                                                                 "GRTs": "{:,.0f}"}),
                     use_container_width=True, hide_index=True)
        st.download_button("⬇ Download Excel (GRT + store totals)",
                           G.to_excel(_f, _sum, "GRT"), key="grt_xlsx", use_container_width=True,
                           file_name=f"GRT {_d0:%d-%m-%Y} to {_d1:%d-%m-%Y}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        st.markdown(f"**Every GRT · {len(_f):,} rows**")
        _show = _f.drop(columns=["Region"]).copy()
        _show["Date"] = pd.to_datetime(_show["Date"]).dt.strftime("%d-%m-%Y")
        st.dataframe(_show.style.format({"Value": lambda v: rupees(v) if abs(v - round(v)) < 1e-9 else "₹" + fmt_in(v, 2),
                                         "Qty": "{:,.0f}"}), use_container_width=True, hide_index=True, height=480)
        with st.expander("Whose export is in"):
            _s = _gst.copy()
            _s["Export up to"] = _s["Export up to"].map(lambda d: d.strftime("%d %b %Y") if d else "no export found")
            st.dataframe(_s.sort_values(["Region", "Store Name"]), use_container_width=True, hide_index=True)
            _late = [r["Store Name"] for _, r in _gst.iterrows() if r["Export up to"] and r["Export up to"] < _today - pd.Timedelta(days=1).to_pytimedelta()]
            if _late:
                st.caption("⚠️ Older than yesterday: " + ", ".join(_late) + ". Their newest GRTs are not here yet.")

@st.cache_data(ttl=3600, show_spinner=False)
def _b2b_data():
    """Every store's newest Tax_BillWise_FY export, hourly at most (b2b.py)."""
    import b2b as B2
    bills, lines, status = B2.load()
    return bills, lines, status, B2.last_problem()


# =========================================================================== #
# B2B — every sale billed to a customer's GST number, every store (Manav, 23 Nov 2026)
# =========================================================================== #
if nav == "🏢 B2B":
    import b2b as B2
    st.subheader("B2B · sales billed to a GST number")
    st.caption("Every bill where the customer gave a GSTIN, from each store's own POS export in its Drive folder "
               "(Tax_BillWise_FY). One row per bill; returns are negative, so totals are net. Amounts **include GST**. "
               "The export carries no customer name — the GSTIN's first two digits give the buyer's state. "
               "Updates by itself when the stores' reports land; nothing is typed.")
    with st.spinner("Reading the stores' tax exports…"):
        _bdf, _bln, _bst, _bprob = _b2b_data()
    if _bdf.empty:
        st.error("**No B2B data could be read.** " + (_bprob or "no store has a Tax_BillWise_FY export with a customer GSTIN."))
    else:
        _today = pd.Timestamp(end_d).date()
        _c1, _c2, _c3, _c4 = st.columns([2, 2, 3, 2])
        with _c1:
            _rng = st.date_input("Dates", value=(_today.replace(day=1), max(_bdf["Date"])),
                                 min_value=min(_bdf["Date"]), max_value=max(max(_bdf["Date"]), _today), key="b2b_dates")
        with _c2:
            _regs = st.multiselect("Region", PL.REGION_ORDER, default=PL.REGION_ORDER, key="b2b_reg")
        with _c3:
            _sts = st.multiselect("Stores", sorted(_bdf["Store Name"].unique()), default=[], placeholder="All stores", key="b2b_st")
        with _c4:
            _gq = st.text_input("GSTIN contains", key="b2b_gstin").strip().upper()
        _d0, _d1 = (_rng if isinstance(_rng, (list, tuple)) and len(_rng) == 2 else (_rng, _rng))
        _f = _bdf[(_bdf["Date"] >= _d0) & (_bdf["Date"] <= _d1) & (_bdf["Region"].isin(_regs))]
        if _sts:
            _f = _f[_f["Store Name"].isin(_sts)]
        if _gq:
            _f = _f[_f["Customer GSTIN"].str.contains(_gq, regex=False)]
        _l = _bln.merge(_f[["Store Code", "GST Doc No"]], on=["Store Code", "GST Doc No"])
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Bills", f"{len(_f):,}")
        m2.metric("Customers (GSTINs)", f"{_f['Customer GSTIN'].nunique():,}")
        m3.metric("Taxable", rupees(_f["Taxable"].sum()))
        m4.metric("GST", rupees(_f[["CGST", "SGST", "IGST"]].sum().sum()))
        m5.metric("Total incl. GST", rupees(_f["Total incl. GST"].sum()))
        _sum = B2.by_store(_f)
        _money = lambda v: "₹" + fmt_in(v, 2)
        st.markdown(f"**Store-wise · {_d0:%d %b %Y} – {_d1:%d %b %Y}**")
        st.dataframe(_sum.style.format({**{c: _money for c in B2.MONEY}, "Qty": "{:,.0f}", "Bills": "{:,.0f}",
                                        "Customers": "{:,.0f}"}), use_container_width=True, hide_index=True)
        st.download_button("⬇ Download Excel (B2B bills + HSN lines + store totals)",
                           B2.to_excel(_f, _l, _sum), key="b2b_xlsx", use_container_width=True,
                           file_name=f"B2B {_d0:%d-%m-%Y} to {_d1:%d-%m-%Y}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        st.markdown(f"**Every B2B bill · {len(_f):,} rows**")
        _show = _f.drop(columns=["Region"]).copy()
        _show["Date"] = pd.to_datetime(_show["Date"]).dt.strftime("%d-%m-%Y")
        st.dataframe(_show.style.format({**{c: _money for c in B2.MONEY}, "Qty": "{:,.0f}"}),
                     use_container_width=True, hide_index=True, height=480)
        with st.expander("Whose export is in"):
            _s = _bst.copy()
            _s["Export up to"] = _s["Export up to"].map(lambda d: d.strftime("%d %b %Y") if d else "no export found")
            st.dataframe(_s.sort_values(["Region", "Store Name"]), use_container_width=True, hide_index=True)
            _late = [r["Store Name"] for _, r in _bst.iterrows() if r["Export up to"] and r["Export up to"] < _today - pd.Timedelta(days=1).to_pytimedelta()]
            if _late:
                st.caption("⚠️ Older than yesterday: " + ", ".join(_late) + ". Their newest bills are not here yet.")

@st.cache_data(ttl=300, show_spinner=False)
def _stores_health():
    import stores_health as SH
    return SH.load()


# =========================================================================== #
# Stores — is every store PC sending its files? (Store Data Agent head-office view, Manav 23 Nov 2026)
# =========================================================================== #
if nav == "🖥️ Stores":
    st.subheader("Stores · are the PCs sending their files?")
    st.caption("For every store: today's hourly sales file, the last close-of-day export, and — once a store runs the "
               "Store Data Agent — its own check-in (version, POS and Drive reachable, last error). Read from the "
               "stores' Drive folders; refreshes every 5 minutes. A store with no bill yet today has no hourly file "
               "yet, so an empty hourly column in the morning is not a fault on its own.")
    with st.spinner("Reading the stores' Drive folders…"):
        _sh, _shp = _stores_health()
    if _shp:
        st.error("**Store status could not be read.** " + _shp)
    elif _sh.empty:
        st.warning("No stores found in the store master.")
    else:
        # ★ Region, then store code (Manav, 25 Nov 2026); closed stores in their own table beneath, not in the list.
        _sh = _sh.assign(_c=pd.to_numeric(_sh["Code"], errors="coerce")).sort_values(["Region", "_c"]).drop(columns="_c")
        _isclosed = _sh["Status"].str.startswith("closed")
        _open, _closed = _sh[~_isclosed], _sh[_isclosed]
        _bad = _open[_open["Status"] != "OK"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Stores OK", f"{len(_open) - len(_bad)} of {len(_open)}")
        c2.metric("Need a look", f"{len(_bad)}")
        c3.metric("On the agent", f"{int(_open['Exports by'].str.startswith('Agent').sum())}")
        st.dataframe(_open, use_container_width=True, hide_index=True, height=min(38 * (len(_open) + 1), 900))
        if len(_closed):
            st.markdown("**Closed stores**")
            st.dataframe(_closed[["Store", "Code", "Region", "Status"]], use_container_width=True, hide_index=True,
                         height=38 * (len(_closed) + 1))

    # ★ 21 Dec 2026 (Manav: "i want a tab in the dashboard to reflect these, so i know whos on test, who went live and
    # all that. widen the scope of the stores tab"): the rollout view — one row per store, plain words, no customer data.
    st.markdown("---")
    st.subheader("Rollout · who is on what")
    import rollout_view as ROLL
    try:
        try:                                     # the names the morning reports use (store master)
            _sm = L.load_store_master()
            _rnames = dict(zip(_sm["code"].astype(str), _sm["tableau_name"].astype(str)))
        except Exception:
            _rnames = {}
        _rv, _rn, _ras = ROLL.table(ROLL.load(), _rnames)
    except Exception as _e:                      # a view that cannot run says why on the page
        _rv, _rn, _ras = ROLL.pd.DataFrame(), {}, f"rollout view not drawn: {type(_e).__name__}: {_e}"
    if _rv.empty:
        st.warning("**Rollout view could not be read.** " + _ras)
    else:
        st.caption(f"From the data platform's rollout file, {_ras}. Store PC = version · pilot or stable · last seen. "
                   "Alterations counter: Off / Practice (test bills) / Live. Waiting for = what each store needs next.")
        r1, r2, r3, r4, r5 = st.columns(5)
        r1.metric("On the pilot (of all stores)", f"{_rn['pilot']} of {_rn['stores']}")
        r2.metric("Counter practising", f"{_rn['alt_practice']}")
        r3.metric("Counter live", f"{_rn['alt_live']}")
        r4.metric("Customer orders on", f"{_rn['orders_on']}")
        r5.metric("PC needs a look", f"{_rn['needs']}")
        for _reg, _g in _rv.groupby("_region", sort=True):
            st.markdown(f"**{_reg or 'Other'}**")
            st.dataframe(_g[ROLL.COLS], use_container_width=True, hide_index=True, height=min(38 * (len(_g) + 1), 900))

if nav == "✂️ Alterations":
    import tailoring as TLR
    st.subheader("Alterations & parking")
    st.caption(
        "Each store keeps its own workbook in the Store Ops drive and types "
        "into it as alterations are booked. This reads all of them. **A figure "
        "here is only as current as the last person to open that file** — which "
        "is why the first table is when each store last recorded, not how much "
        "it collected."
    )
    with st.spinner("Reading the store workbooks…"):
        _tf, _tnotes, _tfolders, _tsources = _tailoring()

    if _tf.empty:
        # A feed that cannot run must say why, on the page.
        st.error("**No alteration data could be read.** "
                 + (TLR.last_problem() or "no workbooks returned any rows."))
        for _n in _tnotes:
            st.caption("· " + _n)
    else:
        _names = TLR.store_names(_tfolders)
        _asof = pd.Timestamp(end_d)
        _alt = _tf[_tf["kind"] == "alter"]
        _park = _tf[_tf["kind"] == "parking"]
        _fr = TLR.freshness(_tf, _asof)
        _stale = int((_fr[_fr.kind == "alter"]["days_since"] > 7).sum())

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Alterations, year to date", rupees(_alt["total"].sum()))
        c2.metric("Parking", rupees(_park["total"].sum()))
        c3.metric("Stores recording", f"{_fr['store_code'].nunique()} of "
                                      f"{len({f['store_code'] for f in _tfolders})}")
        c4.metric("Not recorded in a week", f"{_stale}",
                  help="A store that stopped typing reads exactly like a store "
                       "that stopped selling. Only one is worth acting on.")

        st.markdown("**When each store last recorded**")
        _f1 = _fr.sort_values("days_since", ascending=False).copy()
        _f1["Store"] = _f1["store_code"].map(lambda c: _names.get(c, str(c)))
        _f1["Last recorded"] = _f1["last_bill"].dt.strftime("%d %b %Y")
        _f1["Ago"] = _f1["days_since"].map(
            lambda d: "today" if d == 0 else ("1 day" if d == 1 else f"{int(d)} days"))
        _disp = _f1[["Store", "kind", "Last recorded", "Ago", "rows", "total"]]
        _disp.columns = ["Store", "Book", "Last recorded", "Ago", "Bills", "Collected"]
        st.dataframe(_disp.style.format({"Collected": lambda v: rupees(v),
                                         "Bills": "{:,.0f}"}),
                     use_container_width=True, hide_index=True)
        if _stale:
            st.caption(f"⚠️ {_stale} store(s) have recorded nothing for over a "
                       f"week. Their figures below are not wrong — they are "
                       f"simply not being kept.")

        def _book_summary(book, label, paid):
            """Month by month, then how it was paid — one store a row. The
            SAME two tables for each book (Manav, 10 Nov 2026: parking "also
            to have something like that"), so the two can never drift apart."""
            if book.empty:
                st.markdown(f"**{label}**")
                st.caption(f"No store has recorded any {label.lower()} yet.")
                return
            st.markdown(f"**{label}, month by month**")
            _m = TLR.by_month(book)
            _m.columns = [pd.Timestamp(c).strftime("%b %Y") for c in _m.columns]
            _m.index = [_names.get(i, str(i)) for i in _m.index]
            _m["Total"] = _m.sum(axis=1)
            _m = _m.sort_values("Total", ascending=False)
            _m.loc["TOTAL"] = _m.sum()
            st.dataframe(_m.style.format(lambda v: rupees(v)),
                         use_container_width=True)

            st.markdown(f"**{paid}**")
            _sp = book.groupby("store_code")[["cash", "card_upi", "total"]].sum()
            _sp["Card %"] = (_sp.card_upi / _sp.total.where(_sp.total != 0) * 100)
            _sp.index = [_names.get(i, str(i)) for i in _sp.index]
            _sp.columns = ["Cash", "Card / UPI", "Total", "Card %"]
            _sp = _sp.sort_values("Total", ascending=False)
            # ★ the TOTAL row recomputes Card % from the summed pair, never an
            # average of the store percentages ([[feedback-aggregate-ratios-in-pairs]])
            _tot = _sp[["Cash", "Card / UPI", "Total"]].sum()
            _sp.loc["TOTAL"] = [_tot["Cash"], _tot["Card / UPI"], _tot["Total"],
                                _tot["Card / UPI"] / _tot["Total"] * 100 if _tot["Total"] else float("nan")]
            st.dataframe(_sp.style.format(
                {"Cash": lambda v: rupees(v), "Card / UPI": lambda v: rupees(v),
                 "Total": lambda v: rupees(v), "Card %": "{:.1f}%"}),
                use_container_width=True)

        _book_summary(_alt, "Alterations", "How alterations were paid")
        _book_summary(_park, "Parking", "How parking was paid")

        _probs = TLR.check(_tf)
        if _probs:
            st.warning("**The read found:**\n\n" + "\n".join("· " + p for p in _probs))
        else:
            st.success("Every bill satisfies Total = Billed − Due + Due Paid, and "
                       "Cash + Card/Upi = Total. No repeated bill numbers.")
        if _tnotes:
            with st.expander(f"Files and folders ({len(_tnotes)} notes)"):
                for _n in _tnotes:
                    st.write("· " + _n)

        st.divider()
        _b1, _b2, _b3 = st.columns([2, 2, 1.4])
        if _b1.button("🧾 Build the one-page PDF", key="tlr_pdf",
                      type="primary", use_container_width=True):
            with st.spinner("Building…"):
                try:
                    import tailoring_pdf as TLRPDF
                    st.session_state["tlr_out"] = RN.named("alterations", TLRPDF.build(
                        _tf, _tfolders, _tnotes, asof=_asof)[:2], _asof)
                except Exception as e:                 # surface, don't crash
                    st.session_state["tlr_out"] = None
                    st.error(f"Could not build: {e}")
        # ★ THE BOOKS PACK HAS ITS OWN DATE (Manav, 24 Sep): *"if i want this
        # for a particular date, something historical, then i should be able to
        # select that day on the date picker and it should only show records of
        # that day."* It defaults to the sidebar's end date, so the ordinary
        # click needs no thought, and moving it rebuilds the pack as it read on
        # that day — which stores were written in, and what they took.
        # A window that cannot be empty: if the sidebar's end date sits before
        # the first bill ever typed, min > max and the widget raises.
        _bk_lo = min(_tf["date"].min().date(), _asof.date())
        _bk_day = _b3.date_input(
            "Books for", value=_asof.date(),
            min_value=_bk_lo, max_value=max(_asof.date(), _bk_lo),
            key="tlr_book_day",
            help="The pack covers the last day any book was written in on or "
                 "before this date, and only the books that recorded then.")
        if _b2.button("📒 Build the collection books", key="tlr_book",
                      use_container_width=True,
                      help="A page for every book written in on that day, laid "
                           "out like the store's own sheet: Today, Yesterday, "
                           "the twelve months of the year, the total, and that "
                           "day's bills. Page one lists every book, month to "
                           "date and year to date. For the accounts desk."):
            with st.spinner("Building…"):
                try:
                    import tailoring_ledger as TLRBK
                    st.session_state["tlr_out"] = RN.named("books", TLRBK.build(
                        _tf, _tfolders, _tsources,
                        asof=pd.Timestamp(_bk_day))[:2], pd.Timestamp(_bk_day))
                except Exception as e:                 # surface, don't crash
                    st.session_state["tlr_out"] = None
                    st.error(f"Could not build: {e}")
        _out = st.session_state.get("tlr_out")
        if _out:
            st.download_button("⬇ Download", _out[1], file_name=_out[0],
                               mime="application/pdf", use_container_width=True)


# =========================================================================== #
# EXCEL BUILDER — the raw feed, pivoted into whatever a division needs
# =========================================================================== #
if nav == "🧮 Excel Builder":
    # ★ 28 Oct 2026: Excel's own PivotTable (pivot_pane). REVERT = swap the two calls below; the 13 Oct builder
    # (pivot_ui) is kept, just not mounted. The 22-Sep one before it:
    # render_pivot_builder(df_all, feed="vfl", key="vfl_pivot", asof=pd.Timestamp(end_d))
    import pivot_pane
    # ★ 10 Nov 2026 (Manav: "pull the alterations and parking in the excel builder too"): a second data
    # source — the stores' own alteration and parking books, the same read as the ✂️ Alterations tab.
    _px_src = st.segmented_control("Data", ["Sales", "Alterations & parking"], key="vfl_px_src",
                                   default="Sales", label_visibility="collapsed") or "Sales"
    if _px_src == "Sales":
        pivot_pane.render(df_all, feed="vfl", key="vfl_pxx", asof=pd.Timestamp(end_d))
    else:
        with st.spinner("Reading the store workbooks…"):
            _tlf, _tln, _, _ = _tailoring()
        if _tlf.empty:
            # A source that cannot run says why, on the page ([[feedback-silent-failure-must-speak]]).
            st.error("**No alteration or parking data could be read.** "
                     + (_tln[0] if _tln else "No store workbook returned any rows."))
        else:
            st.caption(f"The stores' own alteration and parking books, read from Drive hourly — "
                       f"{len(_tlf):,} jobs, {_tlf['date'].min():%d %b %Y} to {_tlf['date'].max():%d %b %Y}. "
                       "A figure is only as current as the last time the store typed in its book; "
                       "the ✂️ Alterations tab shows when each one last did.")
            pivot_pane.render(_tlf, feed="tailoring", key="vfl_tlpx", asof=pd.Timestamp(end_d))
    # import pivot_ui; pivot_ui.render(df_all, feed="vfl", key="vfl_pvx", asof=pd.Timestamp(end_d))


# =========================================================================== #
# MTD / YTD REPORT — region × store, year-on-year (the executive table)
# =========================================================================== #
if nav == "📋 MTD / YTD Report":
    st.subheader("Store-wise MTD / YTD — Year on Year")
    st.caption(
        f"**As of {end_d:%d %b %Y}** (follows the date picker). "
        "MTD = month to date · YTD = financial year (Apr–Mar) to date · "
        "LY = same period last year · TY = this year · GD = growth/degrowth. "
        "All values in ₹, 2 decimals. Red = degrowth."
    )
    rep, rtypes = L.region_store_report(df_exec, asof=pd.Timestamp(end_d))
    if rep.empty:
        st.info("No stores match the current filters.")
        st.stop()

    _t1, _t2 = st.columns(2)
    compact = _t1.toggle(
        "📱 Compact view (best on mobile)", value=False,
        help="Shows the key columns only — easier to read on a phone.")
    fullscreen = _t2.toggle(
        "🖥️ Full-screen fit view (for screenshots)", value=False,
        help="Scales the whole table to fit one screen — no scrolling — so a "
             "single screenshot captures every row and column.")
    if compact:
        show_cols = ["Region", "DATE", "STORE CODE", "LOCATION",
                     "MTD TY", "GD MTD %", "Day Sales", "YTD TY", "GD YTD %"]
    else:
        show_cols = list(rep.columns)
    rep_show = rep[show_cols]

    val_cols = [c for c in ["Day Sales", "MTD LY", "MTD TY", "GD MTD Value",
                            "YTD LY", "YTD TY", "GD YTD Value"] if c in show_cols]
    pct_cols = [c for c in ["GD MTD %", "GD YTD %"] if c in show_cols]
    sign_cols = [c for c in ["GD MTD Value", "GD MTD %",
                             "GD YTD Value", "GD YTD %"] if c in show_cols]

    if fullscreen:
        st.caption("Opens the whole table in full screen, scaled to fit — nothing "
                   "cut off. Screenshot it, then press Esc to exit.")
        render_fit_to_screen(
            styled_report_html(rep_show, money_cols=val_cols, pct_cols=pct_cols,
                               sign_cols=sign_cols, row_types=rtypes,
                               full_width=False))
    else:
        st.markdown(
            styled_report_html(rep_show, money_cols=val_cols, pct_cols=pct_cols,
                               sign_cols=sign_cols, row_types=rtypes),
            unsafe_allow_html=True)
    st.write("")

    _c1, _c2 = st.columns(2)
    _c1.download_button(
        "⬇ Download report (CSV)",
        rep.to_csv(index=False).encode(),
        file_name=RN.plain("MTD-YTD report", end_d, ".csv"),
        mime="text/csv", use_container_width=True,
    )
    _c2.caption("🖼️ The shareable picture of this table is under "
                "**Reports (images)**.")

# =========================================================================== #
# DEGROWTH — stores below last year (watchlist)
# =========================================================================== #
if nav == "🖼️ REPORTS IMAGES":
    # ★ ONE TAB FOR EVERY PICTURE (Manav, 18 Aug). The morning ZIP and the two
    # single tables were spread over three tabs. The tables are still read on
    # their own tabs — only the "make me a PNG" button moved here.
    _img_what = st.radio(
        "What to build",
        ["Morning set (ZIP)", "MTD / YTD report (PNG)", "Degrowth watchlist (PNG)"],
        horizontal=True, key="img_what")

if nav == "🖼️ REPORTS IMAGES" and _img_what == "MTD / YTD report (PNG)":
    st.subheader("MTD / YTD report — image")
    st.caption("The same table as its own tab, as one picture for the group.")
    if st.button("🖼️ Generate", key="img_rep", type="primary",
                 use_container_width=True):
        st.session_state["rep_png"] = _png_mtd_ytd(df_exec, end_d)
    if st.session_state.get("rep_png"):
        st.download_button(
            "⬇ Download image", st.session_state["rep_png"],
            file_name=RN.plain("MTD-YTD report", end_d, ".png"),
            mime="image/png", use_container_width=True)
        st.image(st.session_state["rep_png"],
                 caption="Preview — share this picture in the group")

if nav == "🖼️ REPORTS IMAGES" and _img_what == "Degrowth watchlist (PNG)":
    st.subheader("Degrowth watchlist — image")
    _ik = st.radio("Period", ["YTD", "MTD"], horizontal=True, key="img_dg_kind")
    if st.button("🖼️ Generate", key="img_dg", type="primary",
                 use_container_width=True):
        st.session_state["dg_png"] = _png_degrowth(df_exec, end_d, _ik)
    if st.session_state.get("dg_png"):
        st.download_button(
            "⬇ Download image", st.session_state["dg_png"],
            file_name=RN.plain(f"Degrowth watchlist {_ik}", end_d, ".png"),
            mime="image/png", use_container_width=True)
        st.image(st.session_state["dg_png"],
                 caption="Preview — share this picture in the group")

if nav == "🖼️ REPORTS IMAGES" and _img_what == "Morning set (ZIP)":
    import io as _io
    import zipfile
    import snapshots as SN

    st.subheader("Morning snapshots")
    st.caption(
        "The set that goes into the WhatsApp group each morning, as one ZIP of "
        "PNGs. **Sidebar filters are ignored** — these are always the full "
        f"estate, as of **{end_d:%d %b %Y}**. Per-store files are for sending "
        "to that store's manager, so each shows only their own store.")

    _asof = pd.Timestamp(end_d)
    _master = L.load_store_master().set_index("tableau_name")
    _closed = L.closed_map()
    # Unfiltered on purpose: a morning broadcast filtered by whatever was left
    # in the sidebar would be quietly wrong, and nobody receiving it could tell.
    _src = df_all

    _stores = [st_ for st_ in sorted(_src[L.COL_STORE_LABEL].dropna().unique())
               if not (st_ in _master.index
                       and int(_master.loc[st_, "code"]) in _closed)]

    c1, c2 = st.columns(2)
    want_store_wise = c1.checkbox("Store-wise MTD / YTD", value=True,
                                  help="One image, both periods, year on year.")
    want_degrowth = c2.checkbox("Degrowth by region", value=True,
                                help="MTD and YTD × South and East & NE = 4.")
    # One document per store now carries BOTH periods, so it is no longer one
    # file per period. `is_consolidated` is what says so — see snapshots.PANEL.
    _one_doc = SN.is_consolidated()
    _per_store = 1          # the A4 sheet is one image per store, always
    # ★ PER-STORE DRIVERS WITHDRAWN FROM THE TAB (Manav, 27 Sep), not deleted.
    # It is the twenty-two-image half of this ZIP and the slow one to build;
    # the code below still handles it, so restoring it is a checkbox.
    want_drivers = False

    _n = (1 if want_store_wise else 0) + (4 if want_degrowth else 0) \
        + (len(_stores) * _per_store if want_drivers else 0)
    # ★ THE CAPTION FOLLOWS WHAT IS ACTUALLY IN THE ZIP. With the per-store
    # sheets withdrawn there is no `by-store/` folder, and promising one would
    # send somebody looking for it.
    st.caption(f"**{_n} image(s)** — `shared/` for the group."
               + ("  `by-store/` for individual managers." if want_drivers
                  else ""))

    if st.button("📦 Build the ZIP", type="primary", disabled=_n == 0,
                 use_container_width=True):
        bar = st.progress(0.0, text="Starting…")
        buf, failed = _io.BytesIO(), []
        # A list rather than an int: this block runs at module scope, where a
        # closure cannot rebind a plain counter.
        done = [0]
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            def _add(folder, made):
                if made:
                    z.writestr(f"{folder}/{made[0]}", made[1])
                done[0] += 1
                bar.progress(min(done[0] / max(_n, 1), 1.0),
                             text=f"{done[0]} of {_n} — "
                                  f"{made[0] if made else 'skipped'}")

            try:
                # ★ THE BOT'S NAMES (10 Nov 2026): this ZIP is the WhatsApp "VFL IMG" bucket, so each picture is
                # named as it arrives there — "VFL IMG 3 · Degrowth watchlist, East & NE YTD · 09-11-2026.png".
                if want_store_wise:
                    _add("shared", RN.named("vfl_images", SN.store_wise(L, _src, _asof), _asof, n=5))
                if want_degrowth:
                    for _k in ("MTD", "YTD"):
                        for _r in ("South", "East & NE"):
                            _add("shared",
                                 RN.named("vfl_images", SN.degrowth_region(L, _src, _asof, _k, _r), _asof,
                                          n=RN.IMAGE_NO[(_k, _r)]))
                if want_drivers:
                    # Footfall rides on the portfolio feed, not this one, and
                    # conversion is blank without it.
                    try:
                        _ff = SN.footfall_map(_load_portfolio_cached()[0])
                    except Exception:
                        _ff = {}
                    # ★ THE PER-STORE IMAGE IS NOW THE A4 SHEET (Manav, 28 Aug):
                    # same layout and look as the printable driver sheet, still
                    # delivered as a PNG. One layout, two containers — they
                    # cannot drift, because `snapshots_a4` composes the page once
                    # and only saves it differently.
                    import snapshots_a4 as A4
                    _tg = SN._targets_for(_asof)
                    for _st in _stores:
                        _code = (int(_master.loc[_st, "code"])
                                 if _st in _master.index else None)
                        try:
                            _made = A4.store_sheet(L, _src, _asof, _st, _code,
                                                   ff=_ff, targets=_tg, fmt="png")
                            _add("by-store", (_made[0], _made[1]))
                        except Exception as e:          # one store must not
                            failed.append(f"{_st}: {e}")  # sink the run
                            done[0] += 1
            except Exception as e:
                st.error(f"Could not finish the ZIP: {e}")
                bar.empty()
                st.stop()
        bar.empty()
        st.session_state["snap_zip"] = buf.getvalue()
        st.session_state["snap_name"] = RN.bucket_zip("vfl_images", _asof)
        if failed:
            st.warning(f"{len(failed)} snapshot(s) failed: " + "; ".join(failed[:5]))
        st.success(f"{done[0]} image(s) · "
                   f"{len(st.session_state['snap_zip']) / 1e6:.1f} MB")

    if st.session_state.get("snap_zip"):
        st.download_button("⬇ Download the ZIP", st.session_state["snap_zip"],
                           file_name=st.session_state.get("snap_name",
                                                          "snapshots.zip"),
                           mime="application/zip", use_container_width=True)
        st.caption("Send these as **documents** in WhatsApp, not photos — "
                   "photos get recompressed and the detail is lost.")

if nav == "🔎 Degrowth Drivers":
    st.subheader("Degrowth drivers")
    dd_kind = st.radio("Period", list(L.DRIVERS_PERIODS), horizontal=True,
                       key="dd_kind",
                       help="YTD is the year's story; MTD says whether the "
                            "decline is still happening this month.")
    st.caption(
        f"Why each declining store is down on **{dd_kind}**, not just that it "
        "is. Every store's shortfall is decomposed into **rupees** by brand, "
        "then into the worst products beneath the brand doing most of the "
        "damage. The brand rows sum to the store's shortfall, so the "
        f"attribution is complete. As of **{end_d:%d %b %Y}** — respects all "
        "filters.")
    dd_depth = st.radio(
        "Product detail", ["Every brand", "Every declining brand",
                           "Worst brand only"],
        horizontal=True, key="dd_depth",
        help="How far to break brands down into products. 'Every brand' also "
             "breaks out brands that GREW, which is how you see what is "
             "offsetting a decline.")
    dd_n = st.slider("Products shown per brand", 1, 6, 3, key="dd_n")
    dd_level = st.radio(
        "Detail level", ["Division", "Section", "Department"],
        horizontal=True, key="dd_level",
        help="Division (31) is the readable level; Section (160) and "
             "Department (612) narrow it further. The level decides what the "
             "worst lines are ranked at, not how many rows are shown.")

    drv, drv_types = L.degrowth_drivers(
        df_exec, asof=pd.Timestamp(end_d), kind=dd_kind, top_products=dd_n,
        products_under={"Every brand": "every",
                        "Every declining brand": "all",
                        "Worst brand only": "worst"}[dd_depth],
        level=dd_level.lower())

    if drv.empty:
        st.success("🎉 No stores in degrowth for this selection.")
    else:
        _stores = drv_types.count("block")
        _short = float(drv.loc[[t == "block" for t in drv_types], "Shortfall"].sum())
        c1, c2, c3 = st.columns(3)
        c1.metric("Stores degrowing", f"{_stores}")
        c2.metric("Total shortfall", inr(_short))
        c3.metric("Rows", f"{len(drv)}")
        # A store can be masking a large decline with a large gain elsewhere;
        # that is the case worth pointing at, since a store total hides it.
        _off = [str(drv.iloc[i]["Brand"])
                for i, t in enumerate(drv_types)
                if t == "subtotal" and drv.iloc[i]["Shortfall"] > 0]
        if _off:
            st.info("Some declining stores have a **growing** brand offsetting "
                    "the fall — the store total hides it: "
                    + ", ".join(sorted(set(_off))))
        st.markdown(
            styled_report_html(drv, money_cols=L.drivers_money(dd_kind),
                               pct_cols=L.DRIVERS_PCT,
                               sign_cols=["Shortfall"] + L.DRIVERS_PCT,
                               row_types=drv_types),
            unsafe_allow_html=True)
        st.download_button("⬇ Download (CSV)", drv.to_csv(index=False).encode(),
                           file_name=RN.plain(f"Degrowth drivers {dd_kind}", end_d, ".csv"),
                           mime="text/csv")

if nav == "📉 Degrowth":
    st.subheader("Degrowth watchlist")
    dg_kind = st.radio("Period", ["YTD", "MTD"], horizontal=True, key="dg_kind")
    st.caption(
        f"Stores where **{dg_kind} This Year < Last Year**, as of "
        f"**{end_d:%d %b %Y}** — sorted by store code. Respects all filters.")
    dg = L.degrowth_report(df_exec, asof=pd.Timestamp(end_d), kind=dg_kind)

    if dg.empty:
        st.success("🎉 No stores in degrowth for this selection.")
    else:
        _tot = dg["shortfall"].sum()
        _ly = dg["prior"].sum()
        _pct = (_tot / _ly * 100) if _ly else 0
        c1, c2, c3 = st.columns(3)
        c1.metric("Stores degrowing", f"{len(dg)}")
        c2.metric("Total shortfall", inr(_tot))
        c3.metric("Degrowth %", f"{_pct:.2f}%")

        disp = dg.copy()
        disp.insert(0, "DATE", f"{end_d:%d-%m-%Y}")
        disp = disp.rename(columns={
            "region": "Region", "code": "STORE CODE", "location": "LOCATION",
            "prior": f"{dg_kind} LY", "cur": f"{dg_kind} TY",
            "shortfall": "Shortfall", "growth": "Degrowth %"})

        val_cols = [f"{dg_kind} LY", f"{dg_kind} TY", "Shortfall"]
        st.markdown(
            styled_report_html(disp, money_cols=val_cols, pct_cols=["Degrowth %"],
                               sign_cols=["Shortfall", "Degrowth %"]),
            unsafe_allow_html=True)
        st.write("")
        _d1, _d2 = st.columns(2)
        _d1.download_button(
            "⬇ Download degrowth list (CSV)", disp.to_csv(index=False).encode(),
            file_name=RN.plain(f"Degrowth watchlist {dg_kind}", end_d, ".csv"),
            mime="text/csv", use_container_width=True)
        _d2.caption("🖼️ The shareable picture of this list is under "
                    "**Reports (images)**.")

# =========================================================================== #
# GENDER-WISE GROWTH / DEGROWTH  (Region → Gender, FY YoY)
# =========================================================================== #
if nav == "🧑‍🤝‍🧑 Gender G/D":
    st.subheader("Gender-wise Growth / Degrowth")
    st.caption("Store × gender, MTD & YTD this year vs last (fiscal Apr–Mar). "
               "Red = degrowth. Gender follows the brand line "
               "(Mohey / Twamev-Women / Mebaz = Women).")
    c1, c2 = st.columns(2)
    with c1:
        view = st.radio("View", ["Store detail", "Region summary"], horizontal=True,
                        key="gender_gd_view", label_visibility="collapsed")
    with c2:
        gd_asof = gd_asof_note(end_d)
    if view == "Store detail":
        g = L.gender_store_gd(df_exec, asof=gd_asof)
        if g.empty:
            st.info("No data for the current filters.")
        else:
            render_gd_grouped(g, f"gender_gd_store_{gd_asof:%Y%m%d}")
    else:
        g = L.gender_wise_gd(df_exec, asof=gd_asof)
        if g.empty:
            st.info("No data for the current filters.")
        else:
            render_gd_table(g, ["Region", "Gender"], f"gender_gd_{gd_asof:%Y%m%d}",
                            region_grouped=True)

# =========================================================================== #
# BRAND-WISE GROWTH / DEGROWTH  (Manyavar / Mohey / Twamev / …, FY YoY)
# =========================================================================== #
if nav == "🏷️ Brand G/D":
    st.subheader("Brand-wise Growth / Degrowth")
    st.caption("MTD & YTD YoY by brand. Scope = the Manyavar-group brands in "
               "the sales feed.")
    gd_asof = gd_asof_note(end_d)
    b = L.brand_wise_gd(df_exec, asof=gd_asof)
    if b.empty:
        st.info("No data for the current filters.")
    else:
        render_gd_table(b, ["Brand"], f"brand_gd_{gd_asof:%Y%m%d}")

# =========================================================================== #
# STORE × BRAND G/D — brand-line detail within each store (deepest VFL level)
# =========================================================================== #
if nav == "🏬 Store × Brand G/D":
    st.subheader("Store × Brand-line Growth / Degrowth")
    st.caption("Each store broken down by brand-line (Manyavar / Twamev Men / "
               "Manthan / Mohey / Twamev-Women / Mebaz — any other division folds "
               "into Manyavar), grouped by gender: **MEN Total** and **WOMEN "
               "Total** (peach), a **Store Total** (blue), then region & grand "
               "totals. Takeover-anchored, red = degrowth.")
    sb_asof = gd_asof_note(end_d)
    sb = L.store_brand_gd(df_exec, asof=sb_asof)
    if sb.empty:
        st.info("No data for the current filters.")
    else:
        render_store_brand_gd(sb, f"store_brand_gd_{sb_asof:%Y%m%d}")

# =========================================================================== #
# VFL G/D — the workbook "VFL" sheet, 1:1.
# =========================================================================== #
if nav == "🧾 VFL G/D":
    st.subheader("VFL — Growth / Degrowth")
    st.caption("The workbook **VFL** sheet, 1:1. Region → Master Location → Store "
               "→ Gender (MEN/WOMEN) → brand-line — Manyavar (incl. Manthan) / "
               "Twamev Men / Mohey (incl. Mebaz) / Twamev-Women — with MEN/WOMEN, "
               "store, location, region and grand totals. Takeover-anchored; "
               "red = degrowth.")
    v_asof = gd_asof_note(end_d)
    disp, rtypes = L.vfl_gd_report(df_exec, asof=v_asof, gen_date=pd.Timestamp(end_d))
    if disp.empty:
        st.info("No data for the current filters.")
    else:
        st.markdown(
            styled_report_html(disp, money_cols=L.vfl_gd_money(), pct_cols=L.VFL_GD_PCT,
                               sign_cols=L.VFL_GD_PCT, row_types=rtypes, compact=True,
                               palette="vfl"),
            unsafe_allow_html=True)

# =========================================================================== #
# VFL GENDER — the workbook "VFL_GENDER" sheet, 1:1 (gender contribution %).
# =========================================================================== #
if nav == "🧾 VFL Gender":
    st.subheader("VFL — Gender Contribution %")
    st.caption("The workbook **VFL_GENDER** sheet, 1:1. Region → Master Location "
               "→ Location → Store → gender, each gender's share within its store; "
               "the store-total row = the store's share of its **location**; region "
               "totals = the region's share of the grand. Below: the Region × "
               "Gender summary.")
    vg_asof = gd_asof_note(end_d)
    main, mrt, summ, srt = L.vfl_gender_report(df_exec, asof=vg_asof)
    if main.empty:
        st.info("No data for the current filters.")
    else:
        st.markdown(
            styled_report_html(main, money_cols=L.VFL_GENDER_MONEY,
                               pct_cols=L.VFL_GENDER_PCT, row_types=mrt, compact=True,
                               palette="vfl"),
            unsafe_allow_html=True)
        st.markdown("##### Region × Gender summary")
        st.markdown(
            styled_report_html(summ, money_cols=L.VFL_GENDER_MONEY,
                               pct_cols=L.VFL_GENDER_PCT, row_types=srt,
                               palette="vfl"),
            unsafe_allow_html=True)

# =========================================================================== #
# REPORT PDF — the two VFL sheets compiled into one shareable file.
# =========================================================================== #
# =========================================================================== #
# REPORTS PDF — every PDF this view makes, in one place
# =========================================================================== #
# ★ Manav, 18 Aug: the pack, the festive run-ups and DB Reports were three tabs
# whose only job was to hand over a file. Tick and take one download; several
# ticked come out as a zip. DB Reports keeps its own tab as a VIEW — its tiles
# and store table are worth reading before you generate anything — and only its
# download moved here. Festive gave up its view by his instruction.
if nav == "📄 REPORTS PDF":
    import vfl_pdf
    import report_td as RTD
    import festive as FEST
    import discount as DISC
    st.subheader("📄 Reports (PDF)")
    st.caption("Everything this view can put in a PDF. Tick what you need — one "
               "file, or a zip if you tick several. **The pack honours the "
               "sidebar filters; the rest are always the full estate.**")
    p_asof = gd_asof_note(end_d)
    p_basis = f"Live to {p_asof:%d %b %Y}"

    picked = {}
    c1, c2 = st.columns(2)
    with c1:
        # ★ ONE HEADER, NOT THREE (Manav, 27 Sep). "The pack", "DB Reports" and
        # "Manager morning snapshot" were three headings over one list of
        # tickboxes — a shape left over from when they were three tabs. What a
        # reader wants here is the pack, and the pack is all of it.
        st.markdown("**THE VFL PACK**")
        # ★★ AND A MASTER TICK. His ask: *"make a checkbox button that is
        # universal for the whole pack, so when that checkbox is ticked, all
        # the reports in the pack get downloaded."* It sets the others rather
        # than standing beside them, so what is ticked is always what will be
        # built — a master that silently overrode the boxes below it would make
        # the page lie about its own state.
        _pack_all = st.checkbox(
            "**Everything in the pack**", key="vrp_all",
            help="Ticks every report below. The festive run-ups are separate — "
                 "they are a different question and are usually wanted one at "
                 "a time.")
        # ★ SEEDED, NOT PASSED AS `value=`. Streamlit objects when a widget is
        # given a default AND has its state written before it is drawn — which
        # is exactly what a master tick must do. The default is set once, on
        # the first render, and the widget then owns it.
        _VRP_KEYS = ("vrp_pack", "vrp_db", "vrp_store_pack",
                     "vrp_alter", "vrp_books", "vrp_night", "vrp_graph", "vrp_cat",
                     "vrp_catb", "vrp_price", "vrp_mohey", "vrp_sm", "vrp_basket", "vrp_loyalty", "vrp_flows")
        st.session_state.setdefault("vrp_pack", True)
        if _pack_all and not st.session_state.get("_vrp_all_was"):
            for _k in _VRP_KEYS:
                st.session_state[_k] = True
        st.session_state["_vrp_all_was"] = _pack_all

        picked["pack"] = st.checkbox(
            "VFL 1  ·  VFL report  ·  G/D and Gender sheets, with the executive snapshot",
            key="vrp_pack")
        picked["graph"] = st.checkbox(
            "VFL 2  ·  Graph analysis VFL  ·  this year against last, day by day, ~24 pages",
            key="vrp_graph",
            help="The VFL portfolio, both regions and every store on one chart "
                 "each: last year, this year and the month's target per day, "
                 "with the festivals that move from year to year marked above, "
                 "and three numbers that say whether a gap is the festival "
                 "moving or the store. Page one summarises every store. Full "
                 "estate, never the sidebar filters.")
        # ★ ROLLING REPLACED MTD/YTD here too (Manav, 16 Oct: approved, "do the same for the category by
        # brand too"): same keys; the MTD/YTD builds (modes "category" and "brand") are one word away.
        picked["category"] = st.checkbox(
            "VFL 3  ·  Category analysis VFL (rolling)  ·  portfolio, regions and every store, ~23 pages",
            key="vrp_cat",
            help="Every category — kurta set, sherwani, jodhpuri, saree, lehenga, "
                 "Twamev's own lines — over the last 7, 30, 90 and 120 days, each "
                 "against the same dates last year, with each category's share of the "
                 "last 30 days. A festival that falls inside only one year's window is "
                 "named on the page. The VFL portfolio first, then each region, then one "
                 "page per store. A store with no last year is left out of the group "
                 "pages and named. Full estate, never the sidebar filters.")
        picked["category_brand"] = st.checkbox(
            "VFL 4  ·  Category analysis by brand VFL (rolling)  ·  the same, grouped Manyavar / Mohey / Twamev",
            key="vrp_catb",
            help="The same pages and columns, but each brand's categories on their "
                 "own: Mohey saree and Twamev saree as two lines, with a total per "
                 "brand. Full estate, never the sidebar filters.")
        # ★ ROLLING REPLACED MTD/YTD (Manav, 11 Oct, the admin's approval): same key, so the
        # master tick still covers it. The MTD/YTD build (mode "price") is kept, one word away.
        picked["price"] = st.checkbox(
            "VFL 5  ·  Price bracket analysis VFL (rolling)  ·  portfolio, regions and every store, ~23 pages",
            key="vrp_price",
            help="Sales by selling price in ₹5,000 brackets (under ₹1,000, ₹1,000–5,000, "
                 "then every ₹5,000 to ₹50,000, and above) over the last 7, 30, 90 and 120 "
                 "days, each against the same dates last year: this year, last year, the "
                 "growth in rupees and in %, and each bracket's share of the last 30 days. "
                 "A festival that falls inside only one year's window is named on the page. "
                 "OVERALL, then Menswear / Womenswear / Kidswear; store pages carry the "
                 "sections only. Priced on the bill (the feed has no MRP). Full estate, "
                 "never the sidebar filters.")
        # ★ ONE FESTIVE RUN-UP ON THE CATEGORY PAGES: several can be open at once
        # (6 Oct: Durga Puja 45 and 30, Diwali 45), and three pairs of columns
        # would not fit a page. The longest open one is the default.
        _cat_fw = [w for w in (FEST.at(_w, p_asof) for _w in _festive_windows())
                   if w.started]
        if False and _cat_fw:   # ★ 16 Oct: the category pages went rolling, which carry no festive run-up
            _cat_fw.sort(key=lambda w: (-w.tenure, w.ty_start))
            st.session_state["vrp_cat_w"] = st.selectbox(
                "Festive run-up on the category pages",
                list(range(len(_cat_fw))),
                format_func=lambda i: f"{_cat_fw[i].festival} {_cat_fw[i].tenure}-day"
                                      f"  ·  day {_cat_fw[i].elapsed}",
                key="vrp_cat_wsel")
        picked["db"] = st.checkbox(
            "VFL 6  ·  Women's discount  ·  year to date, the month, and every Mohey "
            "store day by day", key="vrp_db")
        picked["alterations"] = st.checkbox(
            "VFL 8  ·  Parking & alteration charges  ·  one page",
            key="vrp_alter",
            help="What the stores' own alteration and parking books hold — "
                 "store by store on the day, the month and the year, then "
                 "split South against East & NE. Typed by hand in Drive, so "
                 "the page also names any store that has not written in its "
                 "book for over a week: a zero there is a book nobody opened, "
                 "not a day nobody took money.")

        picked["books"] = st.checkbox(
            "VFL 9  ·  Collection books  ·  a page per store, ~13 pages",
            key="vrp_books",
            help="The long one, for accounts: every tailoring and parking book "
                 "in the Drive gets its own page, laid out like the store's own "
                 "sheet — Today, Yesterday, all twelve months of the financial "
                 "year, the total, and the bills of the last day that book "
                 "recorded. Page one lists every book so the pack totals "
                 "reconcile against the pages behind it.")
        # ★ 11 Dec 2026 (Manav: "make them part of the morning VFL report pack. add them to the dash in the same way,
        # and number it properly … uniform all our morning whatsapps"): every box carries its WhatsApp number and the
        # list runs in that order; VFL 10–14 are built here by the very functions the morning run calls.
        picked["mohey_mix"] = st.checkbox(
            "VFL 10  ·  Menswear & Womenswear Area Vs Sales %  ·  TTM, region blocks", key="vrp_mohey",
            help="The 365 days to the latest data day: each store's area, sales, growth and productivity, menswear "
                 "and womenswear apart. A red line = womenswear's share of the sales below its share of the floor.")
        picked["portfolio_sheet"] = st.checkbox(
            "VFL 11a / 11b / 11c  ·  Store sheet (East & NE / South / Overall)", key="vrp_sm",
            help="The manager store sheet with each region, and then the whole estate, treated as one store — three "
                 "PDFs, the same files the directors get on WhatsApp.")
        picked["basket"] = st.checkbox(
            "VFL 12a / 12b / 12c  ·  Basket and single bills (East & NE / South / Overall)", key="vrp_basket",
            help="Pieces per bill and the share of single-piece bills, the month and the year, store by store — three "
                 "PDFs. Red = basket below 2.00 or single bills above 50%.")
        picked["loyalty"] = st.checkbox(
            "VFL 13  ·  Loyalty  ·  points redeemed against sales, what to look into", key="vrp_loyalty",
            help="From 17 Oct (the first redemption): redemption against sales for OVERALL, South and East & NE, the "
                 "items to look into, redemption by category, staff numbers on bills, salespeople, repeat numbers. "
                 "Names staff — directors only. Needs the staff list (a secret); without it the staff check is skipped "
                 "and the page says so.")
        picked["flows"] = st.checkbox(
            "VFL 14  ·  Online orders, transfers & stock out  ·  follow-up and chase list", key="vrp_flows",
            help="What is open by age, Browntape online orders, store transfers (STF), where the GRT stock went, and "
                 "the chase list store by store — from the stores' own POS files on Drive.")
        # ★ 10 Nov 2026 (Manav): the store night report, to the directors every morning as VFL 10a / 10b
        picked["night"] = st.checkbox(
            "ASM EAST / ASM SOUTH  ·  Night report  ·  a page per VFL store, one PDF per region",
            key="vrp_night",
            help="Each store's night report in the stores' own workbook layout — the day, the month and the year "
                 "from the takeover, brand split, averages and conversion. East & NE and South as two PDFs, "
                 "the same files the directors get on WhatsApp as ASM EAST and ASM SOUTH.")
        # ★ HIDDEN, NOT DELETED (Manav, 27 Sep) — the manager team pointer
        # keeps its code and its tests and is simply not offered here.
        # `pointer_sheet` is one line from coming back.
        picked["sp_pointer"] = False
        # ★ COMBINED (Manav, 10 Oct): the morning A4 and the team detail
        # are one PDF per store now — page one the briefing, page two the
        # team. The two separate boxes are HIDDEN, NOT DELETED; their build
        # code below still runs if either flag comes back.
        picked["morning"] = False
        picked["sp_detail"] = False
        picked["store_pack"] = st.checkbox(
            "EAST n / SOUTH n  ·  Store briefing + team detail  ·  2 pages per store, as a zip",
            key="vrp_store_pack",
            help="One PDF per open store. Page one: the morning A4 — the month "
                 "and the year side by side, the target strip and the six "
                 "measures. Page two: the team detail — everybody on the week, "
                 "the month and the year, still selling first, then those who "
                 "have stopped. A store where nobody sold gets page one alone, "
                 "and is named. Full estate, never the sidebar filters. Takes "
                 "a few minutes to build.")

    with c2:
        st.markdown("**VFL 7 · Festive run-ups**")
        # ★ Re-dated to the picked day, so a back-dated pack stops there.
        _fw = [FEST.at(_w, p_asof) for _w in _festive_windows()]
        if FEST.last_problem():
            st.caption(f"⚠️ Festive dates: {FEST.last_problem()}")
        for _i, _w in enumerate(_fw):
            picked[f"festive_{_i}"] = st.checkbox(
                f"VFL 7  ·  {_w.festival} {_w.tenure}-day  ·  {_w.basis()}",      # lettered 7a, 7b … when built
                key=f"vrp_f{_i}")

    chosen = [k for k, v in picked.items() if v]
    if st.button("🧾 Generate", key="vrp_gen", type="primary",
                 use_container_width=True, disabled=not chosen):
        _prog = _ReportProgress(len(chosen))
        with st.spinner("Building…"):
            try:
                built = []
                if "pack" in chosen:
                    _prog.step("VFL pack")
                    built.append((
                        RN.name("vfl_pack", p_asof, ".pdf"),
                        vfl_pdf.build(df_exec, asof=p_asof,
                                      gen_date=pd.Timestamp(end_d),
                                      basis_label=p_basis, df_all=df_all)))
                if "db" in chosen:
                    _prog.step("Women's discount")
                    built.append(RN.named("db_report", DISC.build_pdf(get_data(), p_asof, p_basis), p_asof))
                if "morning" in chosen:
                    _prog.step("Morning snapshots")
                    import snapshots_a4 as A4
                    _bar = st.progress(0.0, text="Morning snapshots…")
                    try:
                        _ff = A4.SN.footfall_map(_load_portfolio_cached()[0])
                    except Exception:
                        _ff = {}          # conversion reads blank, and says so
                    _sheets, _failed = A4.store_sheets(
                        L, get_data(), p_asof, ff=_ff,
                        progress=lambda i, n, st_: _bar.progress(
                            i / max(n, 1), text=f"Morning snapshot {i} of {n}"
                                                f" — {st_}"))
                    _bar.empty()
                    built += _sheets
                    # A store that failed must be named, not quietly absent.
                    if _failed:
                        st.warning(f"{len(_failed)} store(s) could not be "
                                   f"built: " + "; ".join(_failed[:5]))
                if "store_pack" in chosen:
                    _prog.step("Store briefing + team detail")
                    import snapshots_a4 as A4
                    _bar = st.progress(0.0, text="Store briefings…")
                    try:
                        _ff = A4.SN.footfall_map(_load_portfolio_cached()[0])
                    except Exception:
                        _ff = {}          # conversion reads blank, and says so
                    _sheets, _failed = A4.store_packs(
                        L, get_data(), p_asof, ff=_ff,
                        progress=lambda i, n, st_: _bar.progress(
                            i / max(n, 1), text=f"Store {i} of {n} — {st_}"))
                    _bar.empty()
                    built += _sheets
                    # A missing store or a missing page must be named.
                    if _failed:
                        st.warning(f"Store briefing + team: {len(_failed)} "
                                   f"problem(s): " + "; ".join(_failed[:5]))
                for _k, _kind, _lab in (("sp_pointer", "pointer",
                                         "Team pointer"),
                                        ("sp_detail", "detailed",
                                         "Team detail")):
                    if _k not in chosen:
                        continue
                    import salespeople as SP
                    _sb = st.progress(0.0, text=f"{_lab}…")
                    try:
                        _sheets, _sfail = SP.store_sheets(
                            L, get_data(), p_asof, kind=_kind)
                        built += _sheets
                        # A store that failed must be named, not absent.
                        if _sfail:
                            st.warning(f"{_lab}: {len(_sfail)} store(s) could "
                                       f"not be built: "
                                       + "; ".join(_sfail[:5]))
                    finally:
                        _sb.empty()
                _fsel = RN.festive_order([_w for _i, _w in enumerate(_fw) if f"festive_{_i}" in chosen])
                _flet = {id(_w): _l for _w, _l in zip(_fsel, RN.letters(len(_fsel)))}
                for _i, _w in enumerate(_fw):
                    if f"festive_{_i}" in chosen:
                        _prog.step(f"Festive — {_w.label}")
                        # ★ THE ADMIN PACK ON THIS SIDE TOO (Manav, 16 Sep:
                        # *"the kind of report formatting, and design and
                        # tables should be like the portfolio one only. right
                        # now, its the old version which is very boring"*).
                        # Seven pages instead of four grids. `festive_admin`
                        # was portfolio-only because it reads code/sales/region
                        # off the raw frame; it now translates the VFL feed
                        # first, so both sides draw the same pack.
                        import festive_admin as FADM
                        built.append(RN.named("festive_vfl", FADM.build(
                            df_exec, _w, basis_label=p_basis, vfl=True), p_asof,
                            letter=_flet[id(_w)], label=f"{_w.festival} {_w.tenure}"))
                if "alterations" in chosen:
                    _prog.step("Parking & alterations")
                    # ★ IT READS DRIVE, NOT THE FEED, so it is the one report
                    # here that can fail for a reason outside this dashboard —
                    # a missing credential, an unshared folder. It says which,
                    # in the pack's own warning line, and the other reports
                    # still build. See [[feedback-silent-failure-must-speak]].
                    import tailoring as TLR
                    import tailoring_pdf as TLRPDF
                    _tf, _tn, _tfold, _ = _tailoring()
                    if _tf.empty:
                        st.warning("Parking & alterations: "
                                   + (TLR.last_problem() or "no rows were read"))
                    else:
                        built.append(RN.named("alterations", TLRPDF.build(_tf, _tfold, _tn,
                                                  asof=p_asof)[:2], p_asof))
                if "books" in chosen:
                    _prog.step("Collection books")
                    import tailoring as TLR
                    import tailoring_ledger as TLRBK
                    _tf, _tn, _tfold, _tsrc = _tailoring()
                    if not _tsrc:
                        st.warning("Collection books: "
                                   + (TLR.last_problem() or "no books were found"))
                    else:
                        built.append(RN.named("books", TLRBK.build(_tf, _tfold, _tsrc,
                                                 asof=p_asof)[:2], p_asof))
                if "night" in chosen:
                    _prog.step("Night report")
                    import store_night as SNI
                    _nr, _nf = SNI.region_pdfs(get_data(), _load_portfolio_cached()[0], p_asof)
                    built += [(n, b) for n, b, _t in _nr]
                    if _nf:
                        st.warning(f"Night report: {len(_nf)} store(s) could not be built: " + "; ".join(_nf[:5]))
                if "graph" in chosen:
                    # ★ THE FULL ESTATE (get_data, not the filtered frame): its
                    # portfolio and region pages are totals, and a sidebar filter
                    # would quietly shrink them. Built up to the picked day.
                    _prog.step("Graph analysis VFL")
                    import graph_analysis as GA
                    built.append(RN.named("graph", GA.build(get_data(), asof=p_asof), p_asof))
                for _ck, _cm, _cl in (("category", "category_rolling", "Category analysis VFL (rolling)"),
                                      ("category_brand", "brand_rolling",
                                       "Category analysis by brand VFL (rolling)"),
                                      ("price", "rolling",
                                       "Price bracket analysis VFL (rolling)")):
                    if _ck not in chosen:
                        continue
                    # ★ The full estate, like the graph pack: its portfolio and
                    # region pages are totals.
                    _prog.step(_cl)
                    import category_pdf as CATPDF
                    _cw = (_cat_fw[st.session_state.get("vrp_cat_w", 0)]
                           if _cat_fw else None)
                    built.append(RN.named(_ck, CATPDF.build(get_data(), asof=p_asof, w=_cw,
                                              basis_label=p_basis, mode=_cm), p_asof))
                # ★ 11 Dec 2026: VFL 10–14, built by the morning run's own functions, named as on WhatsApp
                if "mohey_mix" in chosen:
                    _prog.step("VFL 10 · Menswear & Womenswear Area Vs Sales %")
                    import mohey_mix as MM
                    built.append(RN.named("mohey_mix", MM.build_pdf(get_data(), p_asof), p_asof))
                for _rk, _mod, _lab in (("portfolio_sheet", "portfolio_sheet", "VFL 11 · Store sheets"),
                                        ("basket", "basket", "VFL 12 · Basket and single bills")):
                    if _rk not in chosen:
                        continue
                    _prog.step(_lab)
                    _out, _fail = __import__(_mod).region_pdfs(L, get_data(), p_asof)
                    built += [(_n, _b) for _n, _b, _t in _out]
                    for _f in _fail:
                        st.warning(f"{_lab}: {_f}")
                if "loyalty" in chosen:
                    _prog.step("VFL 13 · Loyalty")
                    import loyalty_report as LOY
                    built.append(RN.named("loyalty", LOY.build_pdf(get_data(), p_asof, basis_label=p_basis), p_asof))
                if "flows" in chosen:
                    _prog.step("VFL 14 · Online orders, transfers & stock out")
                    import store_flows as SFL
                    import store_flows_report as SFR
                    built.append(RN.named("flows", SFR.build_pdf(SFL.inputs(), p_asof, p_basis), p_asof))
                _prog.done("Packaging…")
                name, payload, mime = RTD.bundle(
                    built, zip_name=RN.bucket_zip("vfl_pdf", p_asof))
                st.session_state["vrp_out"] = (name, payload, mime)
            except Exception as e:                        # surface, don't crash tab
                _prog.done()                              # never leave a bar mid-way
                st.session_state["vrp_out"] = None
                st.error(f"Could not build: {e}")
    if st.session_state.get("vrp_out"):
        name, payload, mime = st.session_state["vrp_out"]
        st.success(f"Ready — {name}")
        st.download_button(f"⬇ Download {name}", payload, file_name=name,
                           mime=mime, use_container_width=True)

# =========================================================================== #
# ANNUAL PACKS — the four month-end packs, made by hand when needed
# =========================================================================== #
# ★ Manav, 3 Dec 2026: "add this annual packs thing to the dashboard, so it can be generated manually by us when
# needed". Same code as the automatic 20th-of-the-month run (annual_packs.py). The run date decides the months
# exactly as there: the packs are for the month AFTER the run date's, and Y2Y shows complete months up to the end
# of the month BEFORE it. The South history before FY 25-26 is read from a private Drive file, never this repo.
if nav == "📄 REPORTS PDF":
    import annual_packs as AP
    st.divider()
    st.markdown("**MONTH-END ANNUAL PACKS**")
    st.caption("The four packs the back office used to print by hand: South Data, VFL East & NE, All Stores "
               "East & NE (Annual_MW) and Y2Y 3 years South. Bill Amount basis, as in theirs.")
    _ap_run = st.date_input("Run as of", value=pd.Timestamp.now(tz="Asia/Kolkata").date(), key="ap_run",
                            format="DD/MM/YYYY")
    _ap_t = AP.target_month(_ap_run)
    _ap_last = _ap_run.replace(day=1) - pd.Timedelta(days=1)
    st.caption(f"Annual_MW packs are **for {_ap_t:%B %Y}** · Y2Y covers complete months **to {_ap_last:%d %b %Y}**.")
    _ap_cols = st.columns(4)
    _ap_pick = [k for (k, lab), col in zip(AP.PACKS.items(), _ap_cols)
                if col.checkbox(lab, key=f"ap_{k}", value=(k == "y2y"))]
    if "all_east" in _ap_pick:
        st.caption("All Stores East & NE takes about two minutes and is ~13 MB.")
    if st.button("Build the packs", key="ap_go", disabled=not _ap_pick, type="primary"):
        import tempfile
        import portfolio_loader as _APL
        try:
            with st.spinner("Building…"):
                _hist = AP.load_history() if "y2y" in _ap_pick else None
                _pf = _load_portfolio_cached()[0] if {"east_vfl", "all_east"} & set(_ap_pick) else None
                _closed = ({int(k): v for k, v in _APL.closed_map().items() if str(k).isdigit()}
                           if "all_east" in _ap_pick else {})
                with tempfile.TemporaryDirectory() as _td:
                    _files = AP.build(_ap_pick, get_data(), _pf, L.load_store_master(), _closed, _hist,
                                      _ap_run, __import__("pathlib").Path(_td))
                    st.session_state["ap_out"] = [(f.name, f.read_bytes()) for f in _files]
        except Exception as e:                    # surface, don't crash the tab
            st.session_state["ap_out"] = None
            st.error(f"Could not build the packs: {type(e).__name__}: {e}")
    for _n, _b in st.session_state.get("ap_out") or []:
        st.download_button(f"⬇ {_n}", _b, file_name=_n, mime="application/pdf",
                           key=f"ap_dl_{_n}", use_container_width=True)

# =========================================================================== #
# DB REPORTS — the women's discount vs fresh report (Mohey & Manyavar stores)
# =========================================================================== #
if nav == "⭐ Google Reviews":
    import reviews as RV
    st.subheader("⭐ Google Reviews  ·  ratings against bills")

    _rv, _src = RV.load_best()
    if _rv is None or _rv.empty:
        st.warning(f"No review data: {_src}")
    else:
        _b = get_data()
        _bb = _b[_b[L.COL_BILL_UID].notna()]
        _bills = (_bb.groupby([L.COL_STORE_LABEL, "date"])[L.COL_BILL_UID]
                  .nunique().reset_index())
        _bills.columns = ["store", "date", "bills"]
        _asof = RV.settled_day(_rv, _bills)
        if _asof is None:
            st.warning("No day has both a review reading and bills yet.")
        else:
            # ★ BY REGION (Manav, 23 Oct 2026: "split it in the 2 regions. becomes the updated report" — and "this
            # google review thing should happen in the dash too"). East & NE, then South; the same split the
            # WhatsApp sender and the REPORTS PDF zip use (`reviews.by_region`).
            _parts = [(_reg, RV.build(_r, _bl, _asof))
                      for _reg, _tag, _r, _bl in RV.by_region(_rv, _bills, _b)]

            # ★ THE PAGE SAYS WHAT IT IS BEFORE IT SAYS A NUMBER. This feed
            # measures the MOVEMENT in a store's public rating count, not a list
            # of reviews — Google's public interface returns five reviews and
            # not the recent five, so a day's figure can only be a difference.
            st.caption(
                f"**{_src}**  ·  as of **{_asof:%d %b %Y}** — the last day with "
                f"both a reading and bills. This counts the **movement in each "
                f"store's public Google rating count**, not a list of reviews, "
                f"so a rating left and one removed on the same day cancel out. "
                f"Exact per-review dates need owner access through the Business "
                f"Profile API.")

            _period = st.radio("Period", ["Day", "MTD", "QTD", "YTD"],
                               index=1, horizontal=True, key="rv_period")

            for _reg, _rep in _parts:
                st.markdown(f"#### {_reg}")
                _t = _rep[_period]
                _c = _rep.get("_cover", {}).get(_period, {})
                _gain, _gone = _t["Reviews"].sum(), _t["Removed"].sum()
                _bil = _t["Bills"].sum()

                m = st.columns(4)
                m[0].metric("Ratings gained", f"{_gain:,.0f}")
                m[1].metric("Removed by Google",
                            f"-{_gone:,.0f}" if _gone else "0")
                m[2].metric("Rate", f"{_gain / _bil * 100:,.2f}%" if _bil else "—",
                            help="Ratings over the bills of THE SAME DAYS.")
                m[3].metric("Days measured",
                            f"{_c.get('measured', 0)} of {_c.get('traded', 0)}",
                            help="Bills are counted only on days that store has a "
                                 "reading, so both halves cover the same calendar.")

                if _c.get("measured", 0) < _c.get("traded", 0):
                    st.caption(
                        f"⚠️ Collection began on **23 Aug 2026**, so this period is "
                        f"measured over {_c.get('measured', 0)} of its "
                        f"{_c.get('traded', 0)} trading days. The rate is over the "
                        f"days actually read — it is not a whole-period figure.")

                _disp = _t.reset_index().rename(columns={
                    "store": "STORE", "Reviews": "GAINED", "Removed": "REMOVED",
                    "Bills": "BILLS", "Rate %": "RATE %", "Days": "DAYS"})
                _disp = _disp[["STORE", "GAINED", "REMOVED", "BILLS", "RATE %",
                               "DAYS"]]
                # ★ Under 10 % is red (`reviews.LOW_RATE`, Manav 24 Oct); a blank rate is not measured, not low.
                _sty = _disp.style.map(
                    lambda v: "color: #B22222"
                    if pd.notna(v) and v < RV.LOW_RATE else "", subset=["RATE %"]).format(
                    {"RATE %": "{:.2f}%", "GAINED": "{:.1f}", "REMOVED": "{:.1f}"}, na_rep="")
                _safe_dataframe(
                    _sty, use_container_width=True, hide_index=True,
                    column_config={
                        "RATE %": st.column_config.NumberColumn(format="%.2f%%"),
                        "GAINED": st.column_config.NumberColumn(format="%.1f"),
                        "REMOVED": st.column_config.NumberColumn(format="%.1f"),
                    })

                # ★ A STORE LOSING REVIEWS IS A DIFFERENT PROBLEM FROM ONE NEVER
                # ASKING, and the fix is not the same. Named rather than left for
                # someone to spot in a column.
                _losing = _t[_t["Removed"] > _t["Reviews"]]
                if len(_losing):
                    st.warning(
                        "**Losing more than they gain:** "
                        + " · ".join(f"{i} ({r['Reviews']:.0f} in, "
                                     f"{r['Removed']:.0f} out)"
                                     for i, r in _losing.iterrows()))

            st.caption(
                "GAINED and REMOVED can be fractional: when the collector "
                "misses a morning, the next reading covers more than one day "
                "and is spread evenly across them — a running total cannot say "
                "which day inside the gap a rating arrived. Totals stay exact.")

            with st.expander("Collection health"):
                # ★ NOT A BARE RELATIVE PATH. `google_reviews` roots these
                # at its own file, which is the only place they are certain to
                # be; a cwd-relative read works locally and silently finds
                # nothing wherever the app is actually served from.
                import google_reviews as _G
                _snap = RV.pd.read_csv(_G.SNAPSHOT_CSV, parse_dates=["date"])
                _days = RV.pd.date_range(_snap["date"].min(),
                                         _snap["date"].max())
                _missed = [d for d in _days
                           if d not in set(_snap["date"].dt.normalize())]
                _per = _snap.groupby("store")["date"].nunique()
                st.write(f"**{_snap['store'].nunique()} stores** · "
                         f"{_snap['date'].nunique()} of {len(_days)} days "
                         f"collected since {_snap['date'].min():%d %b %Y}")
                if _missed:
                    st.write("**Days missed:** "
                             + ", ".join(f"{d:%d %b}" for d in _missed))
                _short = _per[_per < _per.max()]
                if len(_short):
                    st.write("**Fewer readings than the rest** (newly added, or "
                             "a fetch that failed): "
                             + " · ".join(f"{i} ({v})"
                                          for i, v in _short.items()))

            st.divider()
            if st.button("📄 Build the PDF reports (East & NE, South)", key="rv_pdf",
                         type="primary"):
                with st.spinner("Building…"):
                    try:
                        _rvp = RV.region_pdfs(_rv, _bills, _b, _asof, _src)
                        st.session_state["rv_out"] = [
                            (RN.name("reviews", _asof, _n, letter=_lt, label=RN.REGION.get(_tag, str(_tag))), _p, _tag)
                            for _lt, (_n, _p, _tag) in zip(RN.letters(len(_rvp)), _rvp)]
                    except Exception as e:            # surface, don't crash
                        st.session_state["rv_out"] = None
                        st.error(f"Could not build: {e}")
            if isinstance(st.session_state.get("rv_out"), list):   # (a pre-23 Oct session held one tuple)
                _cols = st.columns(len(st.session_state["rv_out"]))
                for _col, (_n, _p, _tag) in zip(_cols, st.session_state["rv_out"]):
                    _col.download_button(f"⬇️ {dict((g, r) for r, g in RV.REGIONS).get(_tag, _tag)}", _p,
                                         file_name=_n, mime="application/pdf", key=f"rv_dl_{_tag}",
                                         use_container_width=True)


if nav == "💸 DB REPORTS":
    import discount as DISC
    st.subheader("💸 DB Reports  ·  women's discount")
    st.caption(
        "**Mohey and Twamev Women, in the Mohey & Manyavar stores only.** "
        "Menswear carries no promotions at all — a `Promotion Amount` has never "
        "been written against a Manyavar or Twamev Men line — so the men's side "
        "of a discount report could only ever print zero.")
    _d_asof = pd.Timestamp(gd_asof_note(end_d))
    _w = DISC.womens(df_exec)
    _w = _w[(_w["date"] >= _d_asof.replace(day=1)) & (_w["date"] <= _d_asof)]
    if _w.empty:
        st.info("No women's trade in this month for the current filters.")
    else:
        _stores = DISC.mohey_stores(_d_asof)
        _brands = DISC.brand_rows(_w)
        _tot = next(b for b in _brands if b["brand"] == "TOTAL")
        c = st.columns(4)
        c[0].metric("Women's sale", inr(_tot["val"]))
        c[1].metric("Discounted", inr(_tot["disc_val"]),
                    f'{_tot["disc_val"] / _tot["val"] * 100:.1f}% of women\'s'
                    if _tot["val"] else None)
        c[2].metric("Discounted units", f'{int(_tot["disc_qty"]):,}',
                    f'{_tot["disc_qty"] / _tot["qty"] * 100:.1f}% of units'
                    if _tot["qty"] else None)
        _ad = _tot["disc_val"] / _tot["disc_qty"] if _tot["disc_qty"] else 0
        _af = _tot["fresh_val"] / _tot["fresh_qty"] if _tot["fresh_qty"] else 0
        c[3].metric("Price achieved", inr(_ad),
                    f"vs {inr(_af)} fresh" if _af else None, delta_color="off")
        st.caption(
            "⚠️ **No depth is shown, because the feed cannot support one.** There "
            "is no MRP column, and since June every promotional line carries a "
            "`Promotion Amount` exactly equal to its `Bill Amount` — so the field "
            "says *that* a line was discounted, not *by how much*. The price "
            "achieved above is what answers that question instead.")

        _rows = DISC.store_rows(_w, _stores, DISC.ever_recorded(get_data()))
        _disp = pd.DataFrame([{
            "Store": r["store"],
            "Mohey fresh": r["MOHEY"]["fresh_val"], "Qty": r["MOHEY"]["fresh_qty"],
            "Mohey disc.": r["MOHEY"]["disc_val"], "Qty ": r["MOHEY"]["disc_qty"],
            "Twamev-W fresh": r["TWAMEV-WOMEN"]["fresh_val"],
            "Twamev-W disc.": r["TWAMEV-WOMEN"]["disc_val"],
            "Total women's": r["val"], "Units": r["qty"],
            "Disc %": (r["disc_val"] / r["val"] * 100) if (r["val"] and r["records"]) else None,
        } for r in _rows if r["traded"]])
        st.markdown("##### Store by store")
        st.markdown(styled_report_html(
            _disp, money_cols=["Mohey fresh", "Mohey disc.", "Twamev-W fresh",
                               "Twamev-W disc.", "Total women's"],
            pct_cols=["Disc %"], compact=True), unsafe_allow_html=True)
        _silent = [r["store"] for r in _rows if r["traded"] and not r["records"]]
        if _silent:
            st.caption(
                "ℹ️ **Blank discount %** — no Promotion Amount has ever reached "
                "us from these stores, in any month, so their discount cannot be "
                "told apart from nil: " + ", ".join(_silent) + ".")

        st.caption("📄 The PDF of this — year to date, the month and every "
                   "store day by day — is under **Reports (PDF)**.")

# =========================================================================== #
# MOHEY MIX — store and Mohey area, sales, GOLY and productivity, region blocks
# ★ 8 Dec 2026 (Manav: "create a new report in VFL with region wise block | daily whatsapp needed"); the same
# functions draw the WhatsApp copy (sender VFL 10), so the screen and the morning pack cannot differ.
# =========================================================================== #
if nav == "🌸 VFL 10 · Menswear & Womenswear Area Vs Sales %":
    import mohey_mix as MM
    st.subheader("🌸 VFL 10 · Menswear & Womenswear Area Vs Sales %  ·  TTM  ·  area, sales, growth and productivity, store, menswear and womenswear")
    st.caption(
        "**TTM = the 365 days to the latest data day** (Manav, 9 Dec 2026: TTM, nothing else). **NSV = sale incl. "
        "GST** and **Mohey = the Mohey brand line** — the BLR stores SA sheet's definitions. Productivity = NSV ÷ "
        "carpet area. **A red line = Mohey's share of the store's sales is below its share of the floor.** GOLY counts "
        "only days with a last year in the feed (from 1 Apr 2026; South from the 19 Apr takeover, Silchar from 1 Jun, "
        "Dibrugarh none). South's TTM includes the previous operator's months. Areas: `mohey_area.csv`.")
    _m_asof = pd.Timestamp(gd_asof_note(end_d))
    _m_src = get_data()
    _s, _e = MM.ttm_window(_m_asof)
    _t = MM.table(L, _m_src, _s, _e, _e, from_takeover=False)
    if _t.empty:
        st.info("No sales in the last 365 days.")
    else:
        st.image(MM.render(MM.blocks(_t), MM.title(_s, _e)),
                 width="stretch")
        _n = MM._notes(_t)
        if _n:
            st.caption(_n)
    if st.button("📄 Build the PDF", key="mohey_mix_pdf"):
        import report_names as RN
        _name, _pdf = RN.named("mohey_mix", MM.build_pdf(_m_src, _m_asof), _m_asof)   # VFL 10 · Menswear & Womenswear Area Vs Sales % · dd-mm-yyyy
        st.download_button("⬇️ Download", _pdf, file_name=_name, mime="application/pdf", key="mohey_mix_dl")

# =========================================================================== #
# VFL 13 LOYALTY and VFL 14 ONLINE ORDERS, TRANSFERS & STOCK OUT — the morning cards, on demand
# ★ 11 Dec 2026 (Manav: "add them to the dash in the same way"): the same build functions as the WhatsApp copy, so the
# screen and the morning pack cannot differ. Drawn by Chrome (house_card), so they are built on a click, not on open.
# =========================================================================== #
if nav in ("🎁 VFL 13 · Loyalty", "📦 VFL 14 · Online orders, transfers & stock out"):
    import house_card as HC
    import report_names as RN
    _loy = nav.startswith("🎁")
    st.subheader(nav)
    st.caption("**Loyalty from 17 Oct (the first redemption):** points redeemed against sales for OVERALL, South and "
               "East & NE, what to look into, by category, staff numbers on bills, salespeople, repeat numbers. Names "
               "staff — keep it to directors." if _loy else
               "**From the stores' own POS files on Drive:** what is open by age, Browntape online orders, store "
               "transfers, where the GRT stock went, and the chase list store by store.")
    _c_asof = pd.Timestamp(gd_asof_note(end_d))
    _key = "loy" if _loy else "flw"
    if st.button("📄 Build the report", key=f"{_key}_build"):
        with st.spinner("Drawing the cards…"):
            try:
                if _loy:
                    import loyalty_report as LOY
                    _cards = LOY.build_cards(L, get_data(), LOY.inputs(), LOY.staff_list(), _c_asof)
                    _w = LOY.WIDTH
                else:
                    import store_flows as SFL
                    import store_flows_report as SFR
                    _cards = SFR.build_cards(SFL.inputs(), _c_asof.date())
                    _w = SFR.WIDTH
                _ims = HC.images(_cards, _w)
                _rid = "loyalty" if _loy else "flows"
                st.session_state[f"{_key}_out"] = (RN.name(_rid, _c_asof, ".pdf"), HC.images_pdf(_ims), _ims)
            except Exception as e:
                st.session_state[f"{_key}_out"] = None
                st.error(f"Could not build: {type(e).__name__}: {e}")
    if st.session_state.get(f"{_key}_out"):
        _n, _p, _ims = st.session_state[f"{_key}_out"]
        st.download_button(f"⬇️ Download {_n}", _p, file_name=_n, mime="application/pdf", key=f"{_key}_dl")
        for _im in _ims:
            st.image(_im, width="stretch")

# =========================================================================== #
# GENDER MIX — contribution %  (Region × Gender + store detail)
# =========================================================================== #
if nav == "⚖️ Gender Mix":
    st.subheader("Gender-wise Contribution %")
    st.caption("Each gender's share of sales, MTD & YTD.")
    c1, c2 = st.columns(2)
    with c1:
        view = st.radio("View", ["Store detail", "Region summary"], horizontal=True,
                        key="gender_mix_view", label_visibility="collapsed")
    with c2:
        gd_asof = gd_asof_note(end_d)
    detail, summary = L.gender_contribution(df_exec, asof=gd_asof)
    if summary.empty:
        st.info("No data for the current filters.")
    elif view == "Store detail":
        render_gender_mix_grouped(detail, f"gender_mix_store_{gd_asof:%Y%m%d}")
    else:
        srows, srtypes = [], []
        for reg in [r for r in PL.REGION_ORDER if r in summary["Region"].unique()]:
            sub = summary[summary["Region"] == reg]
            for _, rr in sub.iterrows():
                srows.append(rr.to_dict())
                srtypes.append("store")
            srows.append({"Region": f"{reg} Total", "Gender": "",
                          "MTD TY": sub["MTD TY"].sum(), "Contrib MTD %": 100.0,
                          "YTD TY": sub["YTD TY"].sum(), "Contrib YTD %": 100.0})
            srtypes.append("subtotal")
        gt = {"Region": "Grand Total", "Gender": "",
              "MTD TY": summary["MTD TY"].sum(), "Contrib MTD %": 100.0,
              "YTD TY": summary["YTD TY"].sum(), "Contrib YTD %": 100.0}
        srows.append(gt)
        srtypes.append("grand")
        stab = pd.DataFrame(srows)[["Region", "Gender", "MTD TY",
                                    "Contrib MTD %", "YTD TY", "Contrib YTD %"]]
        st.markdown(
            styled_report_html(stab, money_cols=["MTD TY", "YTD TY"],
                               pct_cols=["Contrib MTD %", "Contrib YTD %"],
                               row_types=srtypes),
            unsafe_allow_html=True)
        st.write("")
        st.download_button(
            "⬇ Download (CSV)", summary.to_csv(index=False).encode(),
            file_name=RN.plain("Gender mix", gd_asof, ".csv"), mime="text/csv",
            use_container_width=True)

# =========================================================================== #
# EXECUTIVE — MTD / QTD / YTD, all year-on-year (fiscal year Apr–Mar)
# =========================================================================== #
if nav == "📊 Executive":
    asof = pd.Timestamp(end_d)
    _tk = L.takeovers_in_fy(asof.year if asof.month >= 4 else asof.year - 1)
    _tk_note = (f"a store taken over this year counted from its **takeover date** "
                f"(South: {min(_tk.values()):%d %b %Y}). " if _tk else "every store from 1 April. ")
    st.caption(
        f"**As of {asof:%d %b %Y}** (follows the date picker). Fiscal year "
        f"**Apr–Mar**, {_tk_note}All figures **year-on-year** vs the same period "
        f"last year. Respects the Store / filters."
    )
    wins = L.standard_windows(df_exec, asof=asof)
    mtd_r = L.window_yoy_takeover(df_exec, "MTD", asof=asof)
    ytd_r = L.window_yoy_takeover(df_exec, "YTD", asof=asof)

    # Hero scorecard — the headline numbers.
    h = st.columns(4)
    h[0].markdown(kpi_card("YTD Sales", inr(ytd_r["cur"]["sales"]),
                           ytd_r["growth"]["sales"], hero=True), unsafe_allow_html=True)
    h[1].markdown(kpi_card("MTD Sales", inr(mtd_r["cur"]["sales"]),
                           mtd_r["growth"]["sales"], hero=True), unsafe_allow_html=True)
    h[2].markdown(kpi_card("YTD Bills", f'{ytd_r["cur"]["bills"]:,}',
                           ytd_r["growth"]["bills"], hero=True), unsafe_allow_html=True)
    h[3].markdown(kpi_card("YTD Avg Bill", inr(ytd_r["cur"]["atv"]),
                           ytd_r["growth"]["atv"], hero=True), unsafe_allow_html=True)
    # Sales count the night fill's day; bills cannot, because it carries no bill
    # numbers. Two of these four cards therefore stop a day earlier, and a
    # reader comparing them has to be told which.
    if ytd_r.get("bills_to") is not None:
        st.caption(
            f"⚠️ Sales include **{ytd_r['cur_window'][1]:%d %b}** from the night "
            f"fill. Bills and average bill stop at **{ytd_r['bills_to']:%d %b}** "
            f"— a night fill carries takings, not bill numbers.")
    st.markdown("---")

    exec_window_row("MTD — Month to date", mtd_r)
    st.markdown("")
    exec_window_row("QTD — Quarter to date", L.window_yoy(df_exec, *wins["QTD"]))
    st.markdown("")
    exec_window_row("YTD — Financial year to date", ytd_r)
    st.markdown("")
    exec_window_row("Last completed month", L.window_yoy(df_exec, *wins["Last month"]))

    st.markdown("---")
    st.subheader("Monthly sales — this FY vs last FY")
    st.caption("Grouped by fiscal month (Apr→Mar). Bars appear per year where "
               "data exists; overlapping months show true YoY.")
    draw_view({"metric": "Sales (₹)", "group_dim": "Fiscal Month",
               "split_dim": "Financial Year", "chart": "Bar",
               "_key": "ex_yoy_month"}, height=400)

    st.markdown("---")
    st.subheader("Store YoY — YTD growth / degrowth")
    st.caption("This financial year to date vs same period last year, per store. "
               "Sorted to surface degrowth. “—” = no last-year data (new store).")
    sy = L.store_yoy(df_exec, "YTD", asof=asof).rename(columns={
        L.COL_STORE_LABEL: "Store", "cur": "YTD (₹)", "prior": "LY YTD (₹)",
        "growth": "Growth %"})
    sy = sy.sort_values("Growth %", ascending=True, na_position="last")
    _safe_dataframe(
        sy, use_container_width=True, hide_index=True,
        column_config={
            "YTD (₹)": st.column_config.NumberColumn(format="₹%.2f"),
            "LY YTD (₹)": st.column_config.NumberColumn(format="₹%.2f"),
            "Growth %": st.column_config.NumberColumn(format="%.1f%%"),
        },
    )

# =========================================================================== #
# DAY TARGETS — per-store last-year day sales (same day / same date)
# =========================================================================== #
if nav == "🎯 Day Targets":
    st.subheader("Day Sales — Last Year reference (for day targets)")
    _day = pd.Timestamp(st.date_input(
        "Day", value=max_d, min_value=min_d, max_value=max_d, key="vfl_dayt_day"))
    _sd = _day - pd.Timedelta(days=364)
    _dt = _day - pd.DateOffset(years=1)
    st.caption(
        f"**{_day:%A %d %b %Y}** · **Same Day LY** = {_sd:%A %d %b %Y} "
        f"(same weekday, −52 weeks) · **Same Date LY** = {_dt:%A %d %b %Y} "
        "(same calendar date). Per-store last-year day sales, for setting day "
        "targets. South uses its retained pre-takeover history.")
    _rep, _rtypes = L.day_sales_ly_report(df_exec, _day)
    if _rep.empty:
        st.info("No stores match the current filters.")
        st.stop()
    st.markdown(
        styled_report_html(_rep, money_cols=["Same Day LY", "Same Date LY"],
                           row_types=_rtypes),
        unsafe_allow_html=True)

# =========================================================================== #
# CITY-WISE G/D — stores grouped by city (LOC_WISE_GD)
# =========================================================================== #
if nav == "🏙️ City-wise G/D":
    st.subheader("City / Location-wise Growth / Degrowth")
    st.caption("Stores grouped by **city**, with per-city subtotals and a grand "
               "total. Same G/D columns as the store report, takeover-anchored. "
               "**Manyavar & Mohey only** (the report's city totals also include "
               "other brands, which aren't in this data feed).")
    cg_asof = gd_asof_note(end_d)
    lg = L.loc_store_gd(df_exec, asof=cg_asof)
    if lg.empty:
        st.info("No data for the current filters.")
    else:
        render_loc_gd(lg, f"city_gd_{cg_asof:%Y%m%d}")

# =========================================================================== #
# MONTHLY CONTRIBUTION — month × sales, contribution %, region split (MW_DATA)
# =========================================================================== #
if nav == "📅 Monthly Contribution":
    st.subheader("Monthly Contribution")
    st.caption(f"Each month of the current fiscal year (as of {end_d:%d %b %Y}): "
               "sales, its **share of the year**, and the **East & NE / South "
               "split** with each region's share of the month. "
               "**Manyavar & Mohey only.**")
    mc = L.monthly_contribution(df_exec, asof=pd.Timestamp(end_d))
    if mc.empty:
        st.info("No data for the current filters.")
    else:
        render_monthly_contrib(mc, f"monthly_contrib_{end_d:%Y%m%d}")

# =========================================================================== #
# STORE PRODUCTIVITY — per sq ft / per day (AVG BRAND WISE / PSFPD)
# =========================================================================== #
if nav == "📐 Store Productivity":
    st.subheader("Store Productivity — SBA / CA, avg sale, PSFPD")
    st.caption("Per-store floor area (**SBA** super-built, **CA** carpet, sq ft), "
               "YTD sales & GD%, operational days, **avg day/month sale** and "
               "**PSFPD** (sales per sq ft per day). Region subtotals recompute "
               "the ratios. **Manyavar & Mohey only.**")
    pr = L.store_productivity(df_exec, asof=pd.Timestamp(end_d))
    if pr.empty or pr["SBA"].fillna(0).eq(0).all():
        st.info("No area data for the current filters.")
    else:
        render_productivity(pr, f"productivity_{end_d:%Y%m%d}")

# =========================================================================== #
# OVERVIEW — selectable KPI cards + trend at chosen granularity
# =========================================================================== #
if nav == "Overview":
    scalar = L.all_scalar_kpis(df)
    default_cards = [
        "Sales (₹)", "Bills", "Units", "Active Stores",
        "Unique Customers", "Avg Bill Value / ATV (₹)",
        "Units per Bill / UPT", "Avg Selling Price / ASP (₹)",
    ]
    chosen = st.multiselect(
        "KPI cards to show", list(scalar.keys()), default=default_cards,
        help="Pick any KPIs — they update with the filters above.",
    )
    if chosen:
        cols = st.columns(4)
        for i, label in enumerate(chosen):
            value, is_money = scalar[label]
            cols[i % 4].metric(label, fmt_metric(value, is_money))

    st.markdown("---")
    granularity = gran_control("ov_gran")
    st.subheader(f"Sales trend — by {granularity}")
    draw_view({"metric": "Sales (₹)", "group_dim": granularity, "chart": "Bar",
               "_key": "ov_trend"}, height=380)

    # Period-over-period deltas at the chosen granularity.
    tv = L.build_view(df, "Sales (₹)", granularity)["data"]
    if len(tv) >= 2:
        cur, prev = tv["value"].iloc[-1], tv["value"].iloc[-2]
        d1, d2 = st.columns(2)
        d1.metric(f"Latest {granularity.lower()} sales", inr(cur),
                  None if prev == 0 else f"{(cur-prev)/prev*100:+.1f}% vs previous")
        d2.metric(f"Periods in view ({granularity.lower()})", f"{len(tv)}")

# =========================================================================== #
# STORES — multi-store comparison
# =========================================================================== #
if nav == "🏬 Stores":
    st.subheader("Store comparison")
    rank_metric = st.selectbox(
        "Break stores down by", list(L.METRICS.keys()), index=0,
        key="store_rank_metric",
    )
    granularity = gran_control("st_gran")
    st.markdown(f"**Store × {granularity} — {rank_metric}**")
    draw_view({"metric": rank_metric, "group_dim": granularity,
               "split_dim": "Store", "_key": "st_pivot"})

    st.markdown("---")
    ss_raw = L.store_summary(df)
    st.caption("Sales/sqft = sales in view ÷ carpet area (retail productivity). "
               "Click a column header to sort.")

    st.subheader("Per-store KPI table")
    ss = ss_raw.rename(columns={
        L.COL_STORE_LABEL: "Store", "sales": "Sales (₹)", "units": "Units",
        "bills": "Bills", "customers": "Customers", "atv": "ATV (₹)",
        "upt": "UPT", "asp": "ASP (₹)", "carpet_area": "Carpet Area (sqft)",
        "sales_psf": "Sales/sqft (₹)"})
    _safe_dataframe(
        ss, use_container_width=True, hide_index=True,
        column_config={
            "Sales (₹)": st.column_config.NumberColumn(format="₹%.2f"),
            "ATV (₹)": st.column_config.NumberColumn(format="₹%.2f"),
            "ASP (₹)": st.column_config.NumberColumn(format="₹%.2f"),
            "UPT": st.column_config.NumberColumn(format="%.2f"),
            "Carpet Area (sqft)": st.column_config.NumberColumn(format="%.0f"),
            "Sales/sqft (₹)": st.column_config.NumberColumn(format="₹%.0f"),
        },
    )

# =========================================================================== #
# BUILD YOUR VIEW — per-session panel builder
# =========================================================================== #
if nav == "🔧 Build your view":
    st.subheader("Build your own view")
    st.caption(
        "Pick a metric and a dimension to break it down by (optionally a second "
        "dimension to split by) — you get a numbers table. Add as many as you like; "
        "this layout is yours for this session."
    )

    if "panels" not in st.session_state:
        # Seed with a couple of useful defaults.
        st.session_state.panels = [
            {"title": "Sales by month", "metric": "Sales (₹)", "group_dim": "Month",
             "split_dim": "(none)", "chart": "Bar", "top": 15, "width": "Full"},
            {"title": "Sales by store", "metric": "Sales (₹)",
             "group_dim": "Store", "split_dim": "(none)",
             "chart": "Horizontal bar", "top": 25, "width": "Half"},
            {"title": "Sales by division", "metric": "Sales (₹)",
             "group_dim": "Division", "split_dim": "(none)",
             "chart": "Horizontal bar", "top": 12, "width": "Half"},
        ]

    with st.expander("➕ Add a panel", expanded=False):
        c1, c2, c3 = st.columns(3)
        n_metric = c1.selectbox("Metric", list(L.METRICS.keys()), key="nb_metric")
        n_group = c2.selectbox("Break down by", L.ALL_DIMS,
                               index=L.ALL_DIMS.index("Month"), key="nb_group")
        n_split = c3.selectbox("Split by (optional)", ["(none)"] + L.ALL_DIMS,
                               key="nb_split")
        c4, c5 = st.columns(2)
        n_top = c4.slider("Top N (categories)", 3, 50, 15, key="nb_top")
        n_width = c5.selectbox("Width", ["Full", "Half"], key="nb_width")
        n_title = st.text_input("Panel title", value=f"{n_metric} by {n_group}",
                                key="nb_title")
        if st.button("Add table", type="primary"):
            st.session_state.panels.append({
                "title": n_title, "metric": n_metric, "group_dim": n_group,
                "split_dim": n_split, "top": n_top, "width": n_width,
            })
            st.rerun()

    top_row = st.columns([1, 1, 6])
    if top_row[0].button("🗑 Clear all"):
        st.session_state.panels = []
        st.rerun()
    if top_row[1].button("↺ Reset"):
        del st.session_state.panels
        st.rerun()

    # Render panels, honoring Full/Half width.
    panels = st.session_state.panels
    if not panels:
        st.info("No panels yet — use **➕ Add a panel** above.")
    i = 0
    while i < len(panels):
        p = panels[i]
        if p["width"] == "Half" and i + 1 < len(panels) and panels[i + 1]["width"] == "Half":
            cols = st.columns(2)
            for j, col in enumerate(cols):
                pp = panels[i + j]
                with col:
                    hdr = st.columns([6, 1])
                    hdr[0].markdown(f"**{pp['title']}**")
                    if hdr[1].button("✕", key=f"rm_{i+j}"):
                        st.session_state.panels.pop(i + j)
                        st.rerun()
                    draw_view({**pp, "_key": f"panel_{i+j}"}, height=320)
            i += 2
        else:
            hdr = st.columns([10, 1])
            hdr[0].markdown(f"**{p['title']}**")
            if hdr[1].button("✕", key=f"rm_{i}"):
                st.session_state.panels.pop(i)
                st.rerun()
            draw_view({**p, "_key": f"panel_{i}"}, height=360)
            i += 1

# =========================================================================== #
# TRENDS — respect chosen granularity
# =========================================================================== #
if nav == "Trends":
    granularity = gran_control("tr_gran")
    st.subheader(f"Sales — by {granularity}")
    draw_view({"metric": "Sales (₹)", "group_dim": granularity, "chart": "Area",
               "_key": "tr_sales"}, height=340)

    colA, colB = st.columns(2)
    with colA:
        st.subheader(f"Bills — by {granularity}")
        draw_view({"metric": "Bills", "group_dim": granularity, "chart": "Line",
                   "_key": "tr_bills"}, height=320)
    with colB:
        st.subheader(f"Avg bill value — by {granularity}")
        draw_view({"metric": "Avg Bill Value / ATV (₹)", "group_dim": granularity,
                   "chart": "Line", "_key": "tr_atv"}, height=320)

    colC, colD = st.columns(2)
    with colC:
        st.subheader("Sales by day of week")
        draw_view({"metric": "Sales (₹)", "group_dim": "Weekday", "chart": "Bar",
                   "_key": "tr_wd"}, height=320)
    with colD:
        st.subheader(f"Discount — by {granularity}")
        draw_view({"metric": "Discount (₹)", "group_dim": granularity, "chart": "Bar",
                   "_key": "tr_disc"}, height=320)

# =========================================================================== #
# CATEGORY MIX
# =========================================================================== #
if nav == "Category mix":
    colA, colB = st.columns([2, 1])
    with colA:
        st.subheader("Sales by Division")
        draw_view({"metric": "Sales (₹)", "group_dim": "Division",
                   "chart": "Horizontal bar", "top": 15, "_key": "cat_div"}, height=480)
    with colB:
        st.subheader("Men / Women / Child")
        draw_view({"metric": "Sales (₹)", "group_dim": "Men/Women/Child",
                   "chart": "Pie / Donut", "_key": "cat_mwc"}, height=340)

    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Top Sections")
        draw_view({"metric": "Sales (₹)", "group_dim": "Section", "chart": "Table",
                   "top": 15, "_key": "cat_sec"})
    with c2:
        st.subheader("Top Departments (products)")
        draw_view({"metric": "Sales (₹)", "group_dim": "Department", "chart": "Table",
                   "top": 15, "_key": "cat_dep"})

# =========================================================================== #
# SALESPEOPLE
# =========================================================================== #
if nav == "Salespeople":
    # ★ THE SAME FOUR MEASURES ON THE DAY, THE MONTH AND THE YEAR (Manav,
    # 3 Sep). Sales says who is busy; ABV, ABS and the single-bill share say
    # how they SELL — a person can be top on sales and bottom on everything
    # that made it, and the point of the table is to show that in one row.
    sp = L.salesperson_kpis(df)
    if sp.empty:
        st.info("No salesperson data in this view.")
        st.stop()
    _day = sp.attrs.get("day")
    _exc = sp.attrs.get("excluded_provisional") or 0.0

    st.subheader("Salesperson KPIs")
    st.caption(
        f"{len(sp)} selling · **day = {_day:%d %b}**, the last day with bills · "
        f"month and year to {sp.attrs.get('asof'):%d %b %Y} · sorted by the "
        f"month · click any column header to re-sort")
    if _exc:
        # A night fill carries a day's takings before the bills arrive, so it
        # belongs to no salesperson. Saying so beats a table that quietly does
        # not add up to the store.
        st.caption(f"ℹ️ Rs {_exc:,.0f} of night-fill sale is not in this table — "
                   f"it arrives before the bills do, so it belongs to nobody yet.")

    _period = st.radio("Show", ["All three", "Day", "Month", "Year"],
                       horizontal=True, key="sp_period",
                       help="Thirteen columns is a lot to read at once — pick a "
                            "period to see just its four.")
    _cols = {"Day": "d", "Month": "m", "Year": "y"}
    _want = ["d", "m", "y"] if _period == "All three" else [_cols[_period]]

    _title = {"d": "Day", "m": "Month", "y": "Year"}
    disp, cfg = pd.DataFrame({"Salesperson": sp["Salesperson"], "ID": sp["ID"]}), {}
    for t in _want:
        disp[f"{_title[t]} · sales"] = sp[f"{t}_sales"]
        disp[f"{_title[t]} · bills"] = sp[f"{t}_bills"]
        disp[f"{_title[t]} · ABV"] = sp[f"{t}_abv"]
        disp[f"{_title[t]} · ABS"] = sp[f"{t}_abs"]
        disp[f"{_title[t]} · single"] = sp[f"{t}_single"]
        cfg[f"{_title[t]} · sales"] = st.column_config.NumberColumn(
            format="₹%,.0f", help="net of returns")
        cfg[f"{_title[t]} · bills"] = st.column_config.NumberColumn(format="%d")
        cfg[f"{_title[t]} · ABV"] = st.column_config.NumberColumn(
            format="₹%,.0f", help="average bill value — sales ÷ bills")
        cfg[f"{_title[t]} · ABS"] = st.column_config.NumberColumn(
            format="%.2f", help="lines per bill. NOT garments — a kurta set is "
                                "one line and two garments, so this reads low "
                                "against the POS")
        cfg[f"{_title[t]} · single"] = st.column_config.ProgressColumn(
            format="%.0f%%", min_value=0, max_value=100,
            help="share of bills that left with a single piece — lower is better")
    cfg["ID"] = st.column_config.TextColumn(
        help="the salesperson id this row is keyed on — six people in this feed "
             "are typed two ways and would otherwise appear twice")
    _safe_dataframe(disp, use_container_width=True, hide_index=True,
                    column_config=cfg)

# =========================================================================== #
# CUSTOMERS
# =========================================================================== #
if nav == "Customers":
    cs = L.customer_stats(df)
    c1, c2, c3 = st.columns(3)
    total_bills = cs["new"] + cs["repeat"]
    c1.metric("New-customer bills", f"{cs['new']:,}")
    c2.metric("Repeat-customer bills", f"{cs['repeat']:,}")
    c3.metric("Repeat share of bills",
              f"{(cs['repeat']/total_bills*100):.1f}%" if total_bills else "—")

    if not cs["trend"].empty:
        st.subheader("Repeat share by month")
        rt = cs["trend"][["month_label", "repeat_share", "bills"]].rename(
            columns={"month_label": "Month", "repeat_share": "Repeat share %",
                     "bills": "Bills"})
        _safe_dataframe(
            rt, use_container_width=True, hide_index=True,
            column_config={"Repeat share %":
                           st.column_config.NumberColumn(format="%.1f%%")},
        )

    st.subheader("Top customers by spend")
    st.caption("Customer numbers show the last 4 digits only.")
    top = cs["top"].rename(
        columns={L.COL_MOBILE: "Mobile", "spend": "Spend (₹)", "visits": "Visits"})
    _safe_dataframe(
        top, use_container_width=True, hide_index=True,
        column_config={"Spend (₹)": st.column_config.NumberColumn(format="₹%.2f")},
    )

# =========================================================================== #
# COLORS & SIZES
# =========================================================================== #
if nav == "Colors & sizes":
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Best-selling colors")
        draw_view({"metric": "Units", "group_dim": "Color",
                   "chart": "Horizontal bar", "top": 15, "_key": "mz_col"}, height=520)
    with c2:
        st.subheader("Units by size")
        draw_view({"metric": "Units", "group_dim": "Size",
                   "chart": "Horizontal bar", "top": 15, "_key": "mz_size"}, height=520)
