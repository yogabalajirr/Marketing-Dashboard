"""Report generation: monthly or full-selection reports as PDF and Excel."""
import pandas as pd
import streamlit as st

from src.reports import build_excel, build_pdf, data_note_from_metadata, kpi_table, month_label
from src.ui import load_data, page_setup, period_text, require_rows, sidebar_filters

page_setup("Reports", "📄")
data = load_data()
f = sidebar_filters(data)
c = f["campaigns"]
st.title("Reports")
st.caption(f"{period_text(f['period'])} · reports use the sidebar filters")
require_rows(c)

months = sorted(c["month"].unique(), reverse=True)
options = [None] + months
choice = st.selectbox("Report period", options, format_func=lambda m: "Whole filtered selection" if m is None
                      else f"Monthly report: {month_label(m)}")
kind = "Marketing summary" if choice is None else "Monthly analytics report"

l, r = st.columns([3, 2], gap="large")
with l:
    st.subheader(f"{kind}: {month_label(choice)}")
    st.dataframe(kpi_table(c, choice), hide_index=True)
with r:
    st.subheader("Download")
    st.markdown("The PDF has a written summary, KPI and channel tables, charts, the top 10 campaigns and every "
                "insight with its recommendation. The Excel file has one sheet per breakdown.")
    note = data_note_from_metadata(data["metadata"])
    tag = choice or "selection"
    if st.button("Prepare report files", type="primary", icon="🛠️"):
        with st.spinner("Building PDF and Excel..."):
            st.session_state["report_files"] = (tag, build_pdf(c, f["social_ads"], f["web_traffic"], choice, note),
                                                build_excel(c, f["social_ads"], f["web_traffic"], choice))
    files = st.session_state.get("report_files")
    if files and files[0] == tag:
        st.download_button("Download PDF report", files[1], f"marketing_report_{tag}.pdf", "application/pdf",
                           icon="📄")
        st.download_button("Download Excel report", files[2], f"marketing_report_{tag}.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           icon="📗")
    else:
        st.caption("Click the button to build files for the period selected on the left.")

st.divider()
st.subheader("Campaign report")
ids = c.sort_values("revenue", ascending=False)["campaign_id"].head(500).tolist()
cid = st.selectbox("Campaign (top 500 by revenue in the selection)", ids)
row = c[c["campaign_id"] == cid].iloc[0]
k = st.columns(5)
k[0].metric("Spend", f"${row.spend:,.0f}", border=True)
k[1].metric("Revenue", f"${row.revenue:,.0f}", border=True)
k[2].metric("ROI", f"{row.roi * 100:.0f}%", border=True)
k[3].metric("CTR", f"{row.clicks / row.impressions * 100:.2f}%", border=True)
k[4].metric("Conversion rate", f"{row.conversion_rate * 100:.2f}%", border=True)
peer = c[(c["channel"] == row.channel) & (c["campaign_type"] == row.campaign_type)]
peer_roi = (peer["revenue"].sum() - peer["spend"].sum()) / peer["spend"].sum() * 100
st.markdown(f"Campaign **#{cid}** ran for {row.company} on **{row.channel}** ({row.campaign_type}) for "
            f"{row.customer_segment} in {row.location}, starting {pd.Timestamp(row.date):%d %b %Y}. Its ROI of "
            f"**{row.roi * 100:.0f}%** compares with **{peer_roi:.0f}%** for all {len(peer):,} {row.campaign_type} "
            f"campaigns on {row.channel} in the selection.")

st.divider()
st.caption("Automation: `python -m src.reports --all` writes a PDF and Excel report for every month, plus a "
           "full-period summary, into the reports/ folder.")
