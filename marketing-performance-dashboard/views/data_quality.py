"""Data collection and cleaning: sources, cleaning log, column profiles, KPI definitions, live SQL."""
import plotly.graph_objects as go
import streamlit as st

from src.clean import summarise_quality
from src.config import ACCENT
from src.database import CHANNEL_SUMMARY_SQL, query
from src.kpis import KPI_DEFINITIONS
from src.ui import load_data, page_setup, show, sidebar_filters

page_setup("Data quality", "✅")
data = load_data()
f = sidebar_filters(data)
st.title("Data collection and quality")

meta = data["metadata"]
log = data["cleaning_log"]
src = meta[meta["key"].str.startswith("source:")].assign(file=lambda d: d["key"].str.removeprefix("source:"))
st.subheader("Sources")
st.dataframe(src[["file", "value"]].rename(columns={"file": "Raw file", "value": "Origin"}), hide_index=True)
st.caption("Replace a generated file in data/raw/ with the real Kaggle download of the same name, then run "
           "`python -m src.pipeline`; the app picks it up automatically.")

st.subheader("Cleaning log")
first = log.groupby("table").first()["rows_before"]
last = log.groupby("table").last()["rows_after"]
k = st.columns(3)
for col, t in zip(k, ["campaigns", "social_ads", "web_traffic"]):
    if t in first:
        col.metric(t, f"{last[t]:,} rows", f"{last[t] - first[t]:,} removed", delta_color="off", border=True)

removed = log[log["rows_changed"] > 0]
if not removed.empty:
    fig = go.Figure(go.Bar(x=removed["rows_changed"], y=removed["table"] + ": " + removed["step"], orientation="h",
                           marker_color=ACCENT, text=removed["rows_changed"], textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}<br>%{x} rows removed<extra></extra>"))
    fig.update_layout(title="Rows removed at each cleaning step", xaxis_title="Rows removed",
                      yaxis=dict(autorange="reversed"))
    show(fig, 120 + 40 * len(removed))
st.dataframe(log, hide_index=True, column_config={
    "detail": st.column_config.TextColumn("Detail", width="large"),
    "rows_before": "Rows before", "rows_after": "Rows after", "rows_changed": "Removed"})

st.subheader("Column profile")
t = st.segmented_control("Table", ["campaigns", "social_ads", "web_traffic"], default="campaigns") or "campaigns"
prof = summarise_quality(data[t])
prof["example"] = prof["example"].astype(str)
st.dataframe(prof, hide_index=True)

st.subheader("KPI definitions")
st.dataframe(KPI_DEFINITIONS, hide_index=True)
st.caption("All ratios are computed from summed counts (sum first, divide second), never by averaging row-level ratios.")

st.subheader("Live SQL on the SQLite database")
start, end = f["period"]
st.code(CHANNEL_SUMMARY_SQL.strip(), language="sql")
st.dataframe(query(CHANNEL_SUMMARY_SQL, {"start": str(start), "end": str(end)}), hide_index=True)
st.caption(f"Parameters: start = {start}, end = {end} (from the sidebar date range).")
