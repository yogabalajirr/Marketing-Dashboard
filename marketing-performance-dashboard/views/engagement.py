"""Engagement trends: campaign engagement over time, Facebook ad audiences, website traffic quality."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.config import ACCENT, TEXT_SECONDARY
from src.kpis import kpi_summary, monthly_kpis, social_summary, web_summary
from src.ui import channel_color_map, load_data, money, page_setup, period_text, require_rows, show, sidebar_filters

page_setup("Engagement", "💬")
data = load_data()
f = sidebar_filters(data)
sources = dict(zip(data["metadata"]["key"], data["metadata"]["value"]))
c, s, w = f["campaigns"], f["social_ads"], f["web_traffic"]
st.title("Engagement trends")
st.caption(period_text(f["period"]))
require_rows(c)

tab_c, tab_s, tab_w = st.tabs(["Campaign engagement", "Social media (Facebook ads)", "Website traffic"])

with tab_c:
    m = monthly_kpis(c, "channel")
    m["when"] = pd.PeriodIndex(m["month"], freq="M").to_timestamp()
    order = kpi_summary(c, "channel").sort_values("engagement", ascending=False)["channel"]
    colors = channel_color_map(order)
    fig = go.Figure()
    for name in order:
        d = m[m["channel"] == name]
        fig.add_scatter(x=d["when"], y=d["engagement"], name=name, mode="lines+markers",
                        line=dict(color=colors[name], width=2), marker=dict(size=8),
                        hovertemplate=name + " %{y:.2f}<extra></extra>")
    fig.update_layout(title=f"{order.iloc[0]} keeps the most engaged audience all year",
                      yaxis_title="Engagement score (1-10)", hovermode="x unified", xaxis=dict(tickformat="%b %Y"))
    show(fig, 420)

    l, r = st.columns(2, gap="large")
    with l:
        t = kpi_summary(c, "campaign_type").sort_values("engagement", ascending=False)
        fig = go.Figure(go.Bar(x=t["campaign_type"], y=t["engagement"], marker_color=ACCENT,
                               text=[f"{v:.2f}" for v in t["engagement"]], textposition="outside", cliponaxis=False,
                               hovertemplate="%{x}<br>Engagement %{y:.2f}<extra></extra>"))
        fig.update_layout(title=f"{t.iloc[0].campaign_type} campaigns engage best", yaxis_title="Engagement score",
                          yaxis_range=[0, 10])
        show(fig, 360)
    with r:
        ch = kpi_summary(c, "channel")
        fig = go.Figure()
        for row in ch.itertuples():
            fig.add_scatter(x=[row.engagement], y=[row.cvr], mode="markers+text", text=[row.channel],
                            textposition="top center", marker=dict(size=14, color=colors[row.channel],
                                                                  line=dict(color="#ffffff", width=2)),
                            name=row.channel, showlegend=False,
                            hovertemplate=f"{row.channel}<br>Engagement %{{x:.2f}}<br>CVR %{{y:.2f}}%<extra></extra>")
        fig.update_layout(title="High engagement does not guarantee conversions", xaxis_title="Engagement score",
                          yaxis_title="Conversion rate (%)",
                          xaxis_range=[ch["engagement"].min() - 0.5, ch["engagement"].max() + 0.5],
                          yaxis_range=[ch["cvr"].min() - 1.5, ch["cvr"].max() + 1.5])
        show(fig, 360)

with tab_s:
    st.caption("Facebook ad-level data (KAG_conversion_data schema). It has no dates, so the date filter does not apply.")
    if s.empty:
        st.info("No Facebook ad data loaded.")
    else:
        tot = social_summary(s).iloc[0]
        k = st.columns(4)
        k[0].metric("Ads", f"{tot.ads:,.0f}", border=True)
        k[1].metric("Spend", money(tot.spend), border=True)
        k[2].metric("CTR", f"{tot.ctr:.4f}%", border=True)
        k[3].metric("Cost per approved conversion", money(tot.cpa), border=True)

        by_age = social_summary(s, "age").sort_values("age")
        l, r = st.columns(2, gap="large")
        with l:
            fig = go.Figure(go.Bar(x=by_age["age"], y=by_age["cpa"], marker_color=ACCENT,
                                   text=[money(v) for v in by_age["cpa"]], textposition="outside", cliponaxis=False,
                                   hovertemplate="Ages %{x}<br>CPA $%{y:,.2f}<extra></extra>"))
            cheap = by_age.loc[by_age["cpa"].idxmin()]
            fig.update_layout(title=f"Ages {cheap.age} cost the least per sale", xaxis_title="Age group",
                              yaxis_title="Cost per approved conversion ($)")
            show(fig, 360)
        with r:
            fig = go.Figure(go.Bar(x=by_age["age"], y=by_age["ctr"], marker_color=TEXT_SECONDARY,
                                   text=[f"{v:.4f}%" for v in by_age["ctr"]], textposition="outside", cliponaxis=False,
                                   hovertemplate="Ages %{x}<br>CTR %{y:.4f}%<extra></extra>"))
            clicky = by_age.loc[by_age["ctr"].idxmax()]
            fig.update_layout(title=f"...but ages {clicky.age} click the most", xaxis_title="Age group",
                              yaxis_title="Click-through rate (%)")
            show(fig, 360)

        g = social_summary(s, ["age", "gender"])
        fig = go.Figure()
        for gender, color in (("Female", ACCENT), ("Male", "#f47230")):
            d = g[g["gender"] == gender].sort_values("age")
            fig.add_bar(x=d["age"], y=d["approval_rate"], name=gender, marker_color=color,
                        hovertemplate=gender + ", ages %{x}<br>Approval rate %{y:.1f}%<extra></extra>")
        fig.update_layout(title="Share of enquiries that became purchases, by age and gender", barmode="group",
                          yaxis_title="Approval rate (%)", xaxis_title="Age group")
        show(fig, 360)

        camp = social_summary(s, "campaign").sort_values("spend", ascending=False)
        st.dataframe(camp[["campaign", "ads", "impressions", "clicks", "spend", "ctr", "cpc", "total_conversions",
                           "approved_conversions", "cpa", "approval_rate"]], hide_index=True,
                     column_config={"campaign": "Campaign", "ads": "Ads",
                                    "impressions": st.column_config.NumberColumn("Impressions", format="localized"),
                                    "clicks": st.column_config.NumberColumn("Clicks", format="localized"),
                                    "total_conversions": "Enquiries", "approved_conversions": "Purchases",
                                    "spend": st.column_config.NumberColumn("Spend", format="dollar"),
                                    "ctr": st.column_config.NumberColumn("CTR", format="%.4f%%"),
                                    "cpc": st.column_config.NumberColumn("CPC", format="$%.2f"),
                                    "cpa": st.column_config.NumberColumn("CPA", format="$%.2f"),
                                    "approval_rate": st.column_config.NumberColumn("Approval rate", format="%.1f%%")})

with tab_w:
    if w.empty:
        st.info("No website traffic for these filters.")
    else:
        tot = web_summary(w).iloc[0]
        k = st.columns(4)
        k[0].metric("Sessions", f"{tot.sessions:,.0f}", border=True)
        k[1].metric("Bounce rate", f"{tot.bounce_rate:.1f}%", border=True)
        k[2].metric("Site conversion rate", f"{tot.ecom_conversion_rate:.2f}%", border=True)
        k[3].metric("Web revenue", money(tot.revenue), border=True)

        wk = w.assign(week=w["date"].dt.to_period("W").dt.start_time).groupby(["week", "channel"], as_index=False)[
            "sessions"].sum()
        wk = wk[wk["week"] >= w["date"].min()]
        by = web_summary(w, "channel").sort_values("sessions", ascending=False)
        colors = channel_color_map(by["channel"])
        fig = go.Figure()
        for name in by["channel"]:
            d = wk[wk["channel"] == name]
            fig.add_scatter(x=d["week"], y=d["sessions"], name=name, mode="lines", line=dict(color=colors[name], width=2),
                            hovertemplate=name + " %{y:,.0f}<extra></extra>")
        fig.update_layout(title="Weekly website sessions by source channel", yaxis_title="Sessions per week",
                          hovermode="x unified")
        show(fig, 400)

        l, r = st.columns(2, gap="large")
        with l:
            d = by.sort_values("bounce_rate")
            fig = go.Figure(go.Bar(x=d["bounce_rate"], y=d["channel"], orientation="h",
                                   marker_color=[colors[x] for x in d["channel"]],
                                   text=[f"{v:.1f}%" for v in d["bounce_rate"]], textposition="outside", cliponaxis=False,
                                   hovertemplate="%{y}<br>Bounce rate %{x:.1f}%<extra></extra>"))
            fig.update_layout(title=f"{d.iloc[-1].channel} visitors bounce most", xaxis_title="Bounce rate (%)",
                              showlegend=False)
            show(fig, 340)
        with r:
            d = by.sort_values("revenue_per_session")
            fig = go.Figure(go.Bar(x=d["revenue_per_session"], y=d["channel"], orientation="h",
                                   marker_color=[colors[x] for x in d["channel"]],
                                   text=[f"${v:.2f}" for v in d["revenue_per_session"]], textposition="outside",
                                   cliponaxis=False, hovertemplate="%{y}<br>$%{x:.2f} per session<extra></extra>"))
            fig.update_layout(title=f"{d.iloc[-1].channel} visits are worth the most", xaxis_title="Revenue per session ($)",
                              showlegend=False)
            show(fig, 340)
        st.caption(f"Source: {sources.get('source:web_traffic.csv', 'web_traffic.csv')}. "
                   "Missing channel-days are left as gaps, not filled in.")
