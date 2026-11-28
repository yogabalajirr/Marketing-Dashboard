"""Campaign performance: rankings, campaign types, budget vs return, full searchable table."""
import plotly.graph_objects as go
import streamlit as st

from src.config import ACCENT, CRITICAL, TEXT_SECONDARY
from src.kpis import kpi_summary
from src.ui import load_data, money, page_setup, period_text, require_rows, show, sidebar_filters

page_setup("Campaigns", "📣")
f = sidebar_filters(load_data())
c = f["campaigns"].copy()
st.title("Campaign performance")
st.caption(f"{period_text(f['period'])} · {len(c):,} campaigns")
require_rows(c)

c["roi_pct"] = c["roi"] * 100
c["cpa"] = (c["spend"] / c["conversions"].where(c["conversions"] > 0))
c["label"] = "#" + c["campaign_id"].astype(str) + " · " + c["channel"]

RANKS = {"ROI": ("roi_pct", False, "%"), "Revenue": ("revenue", False, "$"),
         "Conversions": ("conversions", False, ""), "Cost per acquisition": ("cpa", True, "$")}
a, b, cc = st.columns([2, 2, 3])
rank_by = a.selectbox("Rank by", list(RANKS))
n = b.slider("How many", 5, 25, 10)
min_spend = cc.slider("Minimum spend ($)", 0, int(c["spend"].quantile(0.9)), int(c["spend"].quantile(0.75)), step=100,
                      help="Hides small campaigns whose ratios swing on a handful of clicks")
col, low_is_good, unit = RANKS[rank_by]
pool = c[c["spend"] >= min_spend].dropna(subset=[col])
require_rows(pool, "campaigns above this minimum spend")


def ranked_bar(df, title, color):
    df = df.iloc[::-1]
    fmt = (lambda v: f"{v:,.0f}%") if unit == "%" else (lambda v: money(v)) if unit == "$" else (lambda v: f"{v:,.0f}")
    fig = go.Figure(go.Bar(
        x=df[col], y=df["label"], orientation="h", marker_color=color, text=[fmt(v) for v in df[col]],
        textposition="outside" if (df[col] >= 0).all() else "inside", insidetextanchor="start",
        textfont=dict(color="#191919") if (df[col] >= 0).all() else dict(color="#ffffff"), cliponaxis=False,
        customdata=df[["campaign_type", "customer_segment", "spend", "revenue"]],
        hovertemplate="%{y}<br>%{customdata[0]} · %{customdata[1]}<br>Spend $%{customdata[2]:,.0f}"
                      "<br>Revenue $%{customdata[3]:,.0f}<extra></extra>"))
    fig.update_layout(title=title, showlegend=False, yaxis=dict(type="category"))
    if (df[col] >= 0).all():
        fig.update_xaxes(range=[0, df[col].max() * 1.18])
    show(fig, 120 + 26 * len(df))


best = pool.sort_values(col, ascending=low_is_good).head(n)
worst = pool.sort_values(col, ascending=not low_is_good).head(n)
l, r = st.columns(2, gap="large")
with l:
    ranked_bar(best, f"Top {n} by {rank_by}", ACCENT)
with r:
    ranked_bar(worst, f"Bottom {n} by {rank_by}", CRITICAL)

st.divider()
l, r = st.columns(2, gap="large")
with l:
    t = kpi_summary(c, "campaign_type").sort_values("roi", ascending=False)
    fig = go.Figure(go.Bar(x=t["campaign_type"], y=t["roi"], marker_color=ACCENT,
                           text=[f"{v:.0f}%" for v in t["roi"]], textposition="outside", cliponaxis=False,
                           customdata=t[["cvr", "ctr", "spend"]],
                           hovertemplate="%{x}<br>ROI %{y:.1f}%<br>CVR %{customdata[0]:.2f}%<br>CTR %{customdata[1]:.2f}%"
                                         "<br>Spend $%{customdata[2]:,.0f}<extra></extra>"))
    fig.update_layout(title=f"{t.iloc[0].campaign_type} campaigns return the most ({t.iloc[0].roi:.0f}% ROI)",
                      yaxis_title="ROI (%)")
    show(fig, 380)
with r:
    sample = c.sample(min(len(c), 3000), random_state=1)
    fig = go.Figure(go.Scattergl(
        x=sample["spend"], y=sample["roi_pct"], mode="markers",
        marker=dict(size=8, color=ACCENT, opacity=0.35, line=dict(color="#ffffff", width=1)),
        customdata=sample[["campaign_id", "channel", "campaign_type"]],
        hovertemplate="#%{customdata[0]} · %{customdata[1]} · %{customdata[2]}<br>Spend $%{x:,.0f}"
                      "<br>ROI %{y:.0f}%<extra></extra>"))
    corr = c["spend"].corr(c["roi_pct"])
    fig.add_hline(y=0, line=dict(color=TEXT_SECONDARY, width=1))
    fig.update_layout(title=f"Bigger budgets don't buy higher ROI (correlation {corr:.2f})",
                      xaxis_title="Spend ($)", yaxis_title="ROI (%)", yaxis_range=[-110, sample["roi_pct"].quantile(0.99)])
    show(fig, 380)
    st.caption(f"Random sample of {len(sample):,} campaigns; top 1% of ROI values cut off for readability.")

st.divider()
st.subheader("All campaigns")
q = st.text_input("Search by campaign ID, company, channel or segment", placeholder="e.g. Email or 1452")
table = c
if q:
    s = q.strip().lower()
    table = c[c["campaign_id"].astype(str).str.contains(s) | c["company"].str.lower().str.contains(s)
              | c["channel"].str.lower().str.contains(s) | c["customer_segment"].str.lower().str.contains(s)]
cols = ["campaign_id", "date", "company", "channel", "campaign_type", "customer_segment", "location", "spend",
        "impressions", "clicks", "conversions", "revenue", "roi_pct", "engagement_score"]
st.dataframe(
    table[cols].sort_values("date", ascending=False), hide_index=True, height=420,
    column_config={
        "campaign_id": st.column_config.NumberColumn("ID", format="%d"),
        "date": st.column_config.DateColumn("Date", format="DD MMM YYYY"),
        "company": "Company", "channel": "Channel", "campaign_type": "Type", "customer_segment": "Segment",
        "location": "Location",
        "spend": st.column_config.NumberColumn("Spend", format="dollar"),
        "impressions": st.column_config.NumberColumn("Impressions", format="localized"),
        "clicks": st.column_config.NumberColumn("Clicks", format="localized"),
        "conversions": st.column_config.NumberColumn("Conversions", format="localized"),
        "revenue": st.column_config.NumberColumn("Revenue", format="dollar"),
        "roi_pct": st.column_config.NumberColumn("ROI", format="%.0f%%"),
        "engagement_score": st.column_config.NumberColumn("Engagement", format="%.0f"),
    })
st.download_button("Download these rows as CSV", table[cols].to_csv(index=False).encode(), "campaigns_filtered.csv",
                   "text/csv", icon="⬇️")
st.caption(f"{len(table):,} rows")
