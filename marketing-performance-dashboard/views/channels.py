"""Channel-wise comparison: KPI table, CTR/CVR, ROI, spend vs revenue share, segment heatmap, monthly ROI."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.config import ACCENT, TEXT_SECONDARY
from src.kpis import kpi_summary, monthly_kpis
from src.ui import channel_color_map, load_data, page_setup, period_text, require_rows, show, sidebar_filters

page_setup("Channels", "🔀")
f = sidebar_filters(load_data())
c = f["campaigns"]
st.title("Channel comparison")
st.caption(f"{period_text(f['period'])} · {c['channel'].nunique()} channels · {len(c):,} campaigns")
require_rows(c)

ch = kpi_summary(c, "channel").sort_values("roi", ascending=False)
colors = channel_color_map(ch["channel"])
st.dataframe(
    ch[["channel", "campaigns", "spend", "revenue", "impressions", "clicks", "conversions", "ctr", "cvr", "cpc", "cpa",
        "roi", "engagement"]],
    hide_index=True,
    column_config={
        "channel": "Channel", "campaigns": st.column_config.NumberColumn("Campaigns", format="%d"),
        "spend": st.column_config.NumberColumn("Spend", format="compact"),
        "revenue": st.column_config.NumberColumn("Revenue", format="compact"),
        "impressions": st.column_config.NumberColumn("Impressions", format="compact"),
        "clicks": st.column_config.NumberColumn("Clicks", format="compact"),
        "conversions": st.column_config.NumberColumn("Conversions", format="localized"),
        "ctr": st.column_config.NumberColumn("CTR", format="%.2f%%"),
        "cvr": st.column_config.NumberColumn("CVR", format="%.2f%%"),
        "cpc": st.column_config.NumberColumn("CPC", format="$%.2f"),
        "cpa": st.column_config.NumberColumn("CPA", format="$%.2f"),
        "roi": st.column_config.ProgressColumn("ROI", format="%.0f%%", min_value=min(0, ch["roi"].min()),
                                               max_value=max(ch["roi"].max(), 1)),
        "engagement": st.column_config.NumberColumn("Engagement", format="%.2f"),
    })


def channel_bar(df, col, title, axis_title, fmt):
    d = df.sort_values(col, ascending=False)
    fig = go.Figure(go.Bar(x=d["channel"], y=d[col], marker_color=[colors[x] for x in d["channel"]],
                           text=[fmt(v) for v in d[col]], textposition="outside", cliponaxis=False,
                           hovertemplate="%{x}<br>" + axis_title + " %{y:,.2f}<extra></extra>"))
    fig.update_layout(title=title, yaxis_title=axis_title, showlegend=False)
    return fig


l, r = st.columns(2, gap="large")
top_ctr, top_cvr = ch.loc[ch["ctr"].idxmax()], ch.loc[ch["cvr"].idxmax()]
with l:
    show(channel_bar(ch, "ctr", f"{top_ctr.channel} gets the most clicks per impression", "CTR (%)",
                     lambda v: f"{v:.2f}%"), 360)
with r:
    show(channel_bar(ch, "cvr", f"{top_cvr.channel} turns the most clicks into customers", "Conversion rate (%)",
                     lambda v: f"{v:.1f}%"), 360)

l, r = st.columns(2, gap="large")
with l:
    fig = channel_bar(ch, "roi", "Return on investment by channel", "ROI (%)", lambda v: f"{v:.0f}%")
    total_roi = (ch["revenue"].sum() - ch["spend"].sum()) / ch["spend"].sum() * 100
    fig.add_hline(y=total_roi, line=dict(color=TEXT_SECONDARY, dash="dot", width=1),
                  annotation_text=f"All channels {total_roi:.0f}%", annotation_font_color=TEXT_SECONDARY)
    fig.add_hline(y=0, line=dict(color="#c2c2c2", width=1))
    show(fig, 380)
with r:
    share = ch.assign(spend_share=ch["spend"] / ch["spend"].sum() * 100,
                      revenue_share=ch["revenue"] / ch["revenue"].sum() * 100).sort_values("spend_share", ascending=False)
    gap = (share["revenue_share"] - share["spend_share"])
    under = share.loc[gap.idxmax(), "channel"]
    fig = go.Figure()
    fig.add_bar(x=share["channel"], y=share["spend_share"], name="Share of spend", marker_color="#c2c2c2",
                hovertemplate="%{x}<br>%{y:.1f}% of spend<extra></extra>")
    fig.add_bar(x=share["channel"], y=share["revenue_share"], name="Share of revenue", marker_color=ACCENT,
                hovertemplate="%{x}<br>%{y:.1f}% of revenue<extra></extra>")
    fig.update_layout(title=f"{under} earns a bigger share of revenue than of spend", yaxis_title="Share (%)",
                      barmode="group", bargap=0.3, bargroupgap=0.08)
    show(fig, 380)

st.divider()
l, r = st.columns([1, 1], gap="large")
with l:
    seg = kpi_summary(c, ["customer_segment", "channel"])
    piv = seg.pivot(index="customer_segment", columns="channel", values="roi")
    lim = max(abs(piv.min().min()), abs(piv.max().max()))
    fig = go.Figure(go.Heatmap(
        z=piv.values, x=piv.columns, y=piv.index, zmid=0, zmin=-lim, zmax=lim,
        colorscale=[[0, "#ec4647"], [0.5, "#efefef"], [1, "#2370cd"]], xgap=2, ygap=2,
        text=[[f"{v:.0f}%" if pd.notna(v) else "" for v in row] for row in piv.values], texttemplate="%{text}",
        colorbar=dict(title="ROI %", thickness=12),
        hovertemplate="%{y} on %{x}<br>ROI %{z:.1f}%<extra></extra>"))
    best = seg.loc[seg["roi"].idxmax()]
    fig.update_layout(title=f"Best pairing: {best.customer_segment} on {best.channel} ({best.roi:.0f}% ROI)",
                      xaxis=dict(showgrid=False), yaxis=dict(showgrid=False, autorange="reversed"))
    show(fig, 440)
with r:
    m = monthly_kpis(c, "channel")
    m["label"] = pd.PeriodIndex(m["month"], freq="M").to_timestamp()
    fig = go.Figure()
    for name in ch["channel"]:
        d = m[m["channel"] == name]
        fig.add_scatter(x=d["label"], y=d["roi"], name=name, mode="lines", line=dict(color=colors[name], width=2),
                        hovertemplate=name + " %{y:.0f}%<extra></extra>")
    fig.add_hline(y=0, line=dict(color="#c2c2c2", width=1))
    fig.update_layout(title="Monthly ROI by channel", yaxis_title="ROI (%)", hovermode="x unified",
                      xaxis=dict(tickformat="%b %Y"))
    show(fig, 440)
