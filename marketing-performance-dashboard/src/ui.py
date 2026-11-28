"""Shared Streamlit helpers: page setup, cached data loading, sidebar filters, chart theme."""
from __future__ import annotations

import os
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st
import streamlit.components.v1 as components

from src.config import (AXIS, CHANNEL_COLORS, DB_PATH, GRID, PALETTE, TEXT_PRIMARY, TEXT_SECONDARY)
from src.insights import money, pct

FILTER_KEYS = ["f_dates", "f_channels", "f_types", "f_segments", "f_locations"]

# ---------- chart theme (one place, used by every page) ----------
pio.templates["mpd"] = go.layout.Template(layout=go.Layout(
    font=dict(family="system-ui, -apple-system, Segoe UI, sans-serif", size=13, color=TEXT_PRIMARY),
    title=dict(font=dict(size=15, color=TEXT_PRIMARY), x=0, xanchor="left", xref="container",
               y=1, yref="container", yanchor="top", pad=dict(t=12, l=4)),
    colorway=PALETTE,
    paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
    xaxis=dict(automargin=True, gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=TEXT_SECONDARY),
               title=dict(font=dict(color=TEXT_SECONDARY, size=12))),
    yaxis=dict(automargin=True, gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=TEXT_SECONDARY),
               title=dict(font=dict(color=TEXT_SECONDARY, size=12))),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None,
                font=dict(color=TEXT_SECONDARY)),
    hoverlabel=dict(bgcolor="#ffffff", bordercolor=AXIS, font=dict(color=TEXT_PRIMARY)),
    margin=dict(l=10, r=30, t=56, b=10),
    barcornerradius=4, bargap=0.35,
))
pio.templates.default = "mpd"


# How charts reach the browser (set with the MPD_CHART_MODE environment variable):
#   native      st.plotly_chart (default; best on Streamlit Cloud and localhost)
#   html        self-contained chart in an iframe, plotly.js loaded from cdn.plot.ly. Used in Colab, where
#               tunnels/proxies can fail to deliver Streamlit's lazily loaded chart code.
#   html-inline same, with plotly.js embedded (works offline, but ~4 MB per chart)
CHART_MODE = os.environ.get("MPD_CHART_MODE", "native").strip().lower()


def show(fig: go.Figure, height: int = 380) -> None:
    has_legend = fig.layout.showlegend is not False and len(fig.data) > 1
    total = height + (40 if has_legend else 0)
    fig.update_layout(height=total, margin_t=100 if has_legend else 56)
    if CHART_MODE == "native":
        st.plotly_chart(fig, theme=None, config={"displaylogo": False})
        return
    fig.update_layout(autosize=True, width=None)
    html = fig.to_html(include_plotlyjs=True if CHART_MODE == "html-inline" else "cdn", full_html=False,
                       default_width="100%", default_height=f"{total}px",
                       config={"displaylogo": False, "responsive": True})
    components.html(f"<div style='font-family:system-ui,sans-serif'>{html}</div>", height=total + 10)


def channel_color_map(channels) -> dict:
    return {c: CHANNEL_COLORS.get(c, "#666666") for c in channels}


# ---------- page + data ----------

def page_setup(title: str, icon: str = "📈") -> None:
    st.set_page_config(page_title=f"{title} | Marketing Performance", page_icon=icon, layout="wide")
    st.markdown("""<style>
        [data-testid="stMetricValue"] {font-size: 1.6rem;}
        .block-container {padding-top: 2rem;}
        </style>""", unsafe_allow_html=True)


@st.cache_data(show_spinner="Loading data...")
def load_data() -> dict[str, pd.DataFrame]:
    if not DB_PATH.exists():  # first run on a fresh clone / Streamlit Cloud without the .db committed
        from src.pipeline import run
        run()
    from src.database import load_table
    return {t: load_table(t) for t in ("campaigns", "social_ads", "web_traffic", "cleaning_log", "metadata")}


def data_source_caption(meta: pd.DataFrame) -> str:
    m = dict(zip(meta["key"], meta["value"]))
    synthetic = any(v.startswith("Synthetic") for k, v in m.items() if k.startswith("source:"))
    src = "Synthetic data in Kaggle schemas" if synthetic else "Imported data files"
    return f"{src} · {m.get('period_start')} to {m.get('period_end')} · database built {m.get('built_at', '')[:10]}"


# ---------- sidebar filters (persist across pages) ----------

def _reset_filters(c: pd.DataFrame) -> None:
    st.session_state["f_dates"] = (c["date"].min().date(), c["date"].max().date())
    st.session_state["f_channels"] = sorted(c["channel"].unique())
    st.session_state["f_types"] = sorted(c["campaign_type"].unique())
    st.session_state["f_segments"] = sorted(c["customer_segment"].unique())
    st.session_state["f_locations"] = sorted(c["location"].unique())


def sidebar_filters(data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Draw the shared filters and return filtered copies of the tables."""
    c = data["campaigns"]
    if "f_channels" not in st.session_state:
        _reset_filters(c)
    for k in FILTER_KEYS:  # keep widget values when switching pages
        st.session_state[k] = st.session_state[k]

    lo, hi = c["date"].min().date(), c["date"].max().date()
    with st.sidebar:
        st.header("Filters")
        st.date_input("Date range", min_value=lo, max_value=hi, key="f_dates")
        st.multiselect("Channel", sorted(c["channel"].unique()), key="f_channels")
        st.multiselect("Campaign type", sorted(c["campaign_type"].unique()), key="f_types")
        st.multiselect("Customer segment", sorted(c["customer_segment"].unique()), key="f_segments")
        st.multiselect("Location", sorted(c["location"].unique()), key="f_locations")
        st.button("Reset filters", on_click=_reset_filters, args=(c,), icon="🔄")
        st.caption(data_source_caption(data["metadata"]))

    dates = st.session_state["f_dates"]
    start, end = (dates if isinstance(dates, (list, tuple)) and len(dates) == 2 else (lo, hi))
    start, end = pd.Timestamp(start), pd.Timestamp(end)

    mask = (c["date"].between(start, end) & c["channel"].isin(st.session_state["f_channels"])
            & c["campaign_type"].isin(st.session_state["f_types"])
            & c["customer_segment"].isin(st.session_state["f_segments"])
            & c["location"].isin(st.session_state["f_locations"]))
    w = data["web_traffic"]
    w = w[w["date"].between(start, end) & w["channel"].isin(st.session_state["f_channels"])]
    return {"campaigns": c[mask], "social_ads": data["social_ads"], "web_traffic": w,
            "period": (start.date(), end.date())}


def require_rows(df: pd.DataFrame, what: str = "campaigns") -> None:
    if df.empty:
        st.info(f"No {what} match these filters. Widen the date range or reset the filters in the sidebar.",
                icon="🔍")
        st.stop()


def period_text(period: tuple[date, date]) -> str:
    a, b = period
    return f"{a:%d %b %Y} – {b:%d %b %Y}"


__all__ = ["show", "page_setup", "load_data", "sidebar_filters", "require_rows", "period_text", "money", "pct",
           "channel_color_map"]
