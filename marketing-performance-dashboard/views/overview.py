"""Overview page: headline KPIs, latest-month change, monthly trend, funnel, ROI by channel."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.config import ACCENT, CHANNEL_COLORS, SEQUENTIAL, TEXT_SECONDARY
from src.kpis import funnel, kpi_summary, monthly_kpis, overall_kpis, pct_change, period_deltas
from src.ui import load_data, money, page_setup, pct, period_text, require_rows, show, sidebar_filters

page_setup("Overview", "📊")
data = load_data()
f = sidebar_filters(data)
c = f["campaigns"]

st.title("Marketing Performance Dashboard")
st.caption(f"Campaign performance across channels · {period_text(f['period'])} · {len(c):,} campaigns")
require_rows(c)

k = overall_kpis(c)
st.subheader("Selected period")
r1 = st.columns(4)
r1[0].metric("Spend", money(k["spend"]), border=True)
r1[1].metric("Revenue", money(k["revenue"]), border=True)
r1[2].metric("ROI", pct(k["roi"]), help="(revenue - spend) / spend", border=True)
r1[3].metric("ROAS", f"{k['roas']:.2f}x", help="revenue / spend", border=True)
r2 = st.columns(4)
r2[0].metric("Impressions", f"{k['impressions'] / 1e6:,.1f}M", border=True)
r2[1].metric("Clicks", f"{k['clicks'] / 1e6:,.2f}M", help=f"CTR {pct(k['ctr'], 2)}", border=True)
r2[2].metric("Conversions", f"{k['conversions']:,.0f}", help=f"Conversion rate {pct(k['cvr'], 2)}", border=True)
r2[3].metric("Cost per acquisition", money(k["cpa"]), help="spend / conversions", border=True)

cur, prev, cur_m, prev_m = period_deltas(c)
if prev:
    st.subheader(f"Latest month: {pd.Period(cur_m).strftime('%B %Y')} vs {pd.Period(prev_m).strftime('%B')}")
    r3 = st.columns(4)

    def d(key):
        v = pct_change(cur[key], prev[key])
        return None if pd.isna(v) else f"{v:+.1f}%"

    r3[0].metric("Revenue", money(cur["revenue"]), d("revenue"), border=True)
    r3[1].metric("ROI", pct(cur["roi"]), d("roi"), border=True)
    r3[2].metric("Conversion rate", pct(cur["cvr"], 2), d("cvr"), border=True)
    r3[3].metric("Cost per acquisition", money(cur["cpa"]), d("cpa"), delta_color="inverse", border=True)

st.divider()
left, right = st.columns([3, 2], gap="large")

with left:
    metric = st.segmented_control("Trend", ["Spend and revenue", "ROI", "Conversion rate", "CTR"],
                                  default="Spend and revenue", key="trend_metric") or "Spend and revenue"
    m = monthly_kpis(c)
    m["label"] = pd.PeriodIndex(m["month"], freq="M").strftime("%b %Y")
    fig = go.Figure()
    if metric == "Spend and revenue":
        fig.add_scatter(x=m["label"], y=m["revenue"], name="Revenue", mode="lines+markers",
                        line=dict(color=ACCENT, width=2), marker=dict(size=8),
                        hovertemplate="%{x}<br>Revenue $%{y:,.0f}<extra></extra>")
        fig.add_scatter(x=m["label"], y=m["spend"], name="Spend", mode="lines+markers",
                        line=dict(color=TEXT_SECONDARY, width=2), marker=dict(size=8),
                        hovertemplate="%{x}<br>Spend $%{y:,.0f}<extra></extra>")
        gap = (m["revenue"] - m["spend"]).idxmax()
        title, ytitle = f"Revenue outpaced spend most in {m.loc[gap, 'label']}", None
        fig.update_yaxes(tickprefix="$")
    else:
        col = {"ROI": "roi", "Conversion rate": "cvr", "CTR": "ctr"}[metric]
        fig.add_scatter(x=m["label"], y=m[col], name=metric, mode="lines+markers",
                        line=dict(color=ACCENT, width=2), marker=dict(size=8),
                        hovertemplate="%{x}<br>" + metric + " %{y:.2f}%<extra></extra>")
        best = m[col].idxmax()
        title, ytitle = f"{metric} peaked in {m.loc[best, 'label']} at {m.loc[best, col]:.1f}%", f"{metric} (%)"
    fig.update_layout(title=title, yaxis_title=ytitle, hovermode="x unified", showlegend=metric == "Spend and revenue")
    show(fig, 400)

with right:
    fn = funnel(c)
    fig = go.Figure(go.Funnel(
        y=fn["stage"], x=fn["count"], texttemplate="%{text}",
        text=[f"{fn['count'][0]:,.0f}"] + [f"{v:,.0f}<br>({p:.1f}%)"
                                            for v, p in zip(fn["count"][1:], fn["pct_of_previous"][1:])],
        textposition="auto", insidetextfont=dict(color="#ffffff"), outsidetextfont=dict(color="#191919"),
        marker=dict(color=[SEQUENTIAL[2], SEQUENTIAL[4], SEQUENTIAL[6]]),
        connector=dict(line=dict(color="#e7e7e7", width=1)),
        hovertemplate="%{y}: %{x:,.0f}<br>%{percentPrevious:.2%} of previous stage<extra></extra>"))
    fig.update_layout(title=f"{pct(k['ctr'], 1)} click, {pct(k['cvr'], 1)} of those convert")
    show(fig, 400)

ch = kpi_summary(c, "channel").sort_values("roi")
fig = go.Figure(go.Bar(
    x=ch["roi"], y=ch["channel"], orientation="h", marker_color=[CHANNEL_COLORS.get(x) for x in ch["channel"]],
    text=[f"{v:.0f}%" for v in ch["roi"]], textposition="outside", cliponaxis=False,
    customdata=ch[["spend", "revenue"]], hovertemplate="%{y}<br>ROI %{x:.1f}%<br>Spend $%{customdata[0]:,.0f}"
                                                        "<br>Revenue $%{customdata[1]:,.0f}<extra></extra>"))
best = ch.iloc[-1]
fig.add_vline(x=k["roi"], line=dict(color=TEXT_SECONDARY, dash="dot", width=1),
              annotation_text=f"All channels {k['roi']:.0f}%", annotation_position="top",
              annotation_font_color=TEXT_SECONDARY)
fig.update_layout(title=f"{best.channel} returns the most per dollar ({best.roi:.0f}% ROI)", xaxis_title="ROI (%)",
                  showlegend=False)
show(fig, 340)
st.caption("Open **Channels**, **Campaigns** and **Insights** in the sidebar for the detail behind these numbers.")
