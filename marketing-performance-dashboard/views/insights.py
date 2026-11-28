"""Business insights and recommendations, regenerated for whatever the filters select."""
import streamlit as st

from src.insights import generate_insights
from src.ui import load_data, page_setup, period_text, require_rows, sidebar_filters

page_setup("Insights", "💡")
f = sidebar_filters(load_data())
c = f["campaigns"]
st.title("Insights and recommendations")
st.caption(f"{period_text(f['period'])} · {len(c):,} campaigns · findings update with the sidebar filters")
require_rows(c)

insights = generate_insights(c, f["social_ads"], f["web_traffic"])
cats = sorted({i.category for i in insights})
chosen = st.pills("Show", cats, selection_mode="multi", default=cats) or cats

st.markdown(f"**{len(insights)} findings** from rule-based analysis (see `src/insights.py`). "
            "Each finding states the number behind it; each recommendation is a next step to test, not a forecast.")

shown = [i for i in insights if i.category in chosen]
for n, ins in enumerate(shown, 1):
    with st.container(border=True):
        st.caption(ins.category.upper())
        st.markdown(f"#### {n}. {ins.title}")
        st.markdown(ins.finding)
        st.success(f"**Recommendation:** {ins.recommendation}", icon="➡️")
        if not ins.evidence.empty:
            with st.expander("Show the numbers"):
                st.dataframe(ins.evidence.round(2), hide_index=True)
