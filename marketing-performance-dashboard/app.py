"""Marketing Performance Dashboard - Streamlit entry point.

Run locally:      streamlit run app.py
Streamlit Cloud:  set the main file to app.py
"""
import streamlit as st

st.set_page_config(page_title="Marketing Performance Dashboard", page_icon="📈", layout="wide")

nav = st.navigation({
    "Dashboard": [
        st.Page("views/overview.py", title="Overview", icon="📊", default=True),
        st.Page("views/campaigns.py", title="Campaigns", icon="📣"),
        st.Page("views/channels.py", title="Channels", icon="🔀"),
        st.Page("views/engagement.py", title="Engagement", icon="💬"),
    ],
    "Analysis": [
        st.Page("views/insights.py", title="Insights", icon="💡"),
        st.Page("views/reports.py", title="Reports", icon="📄"),
        st.Page("views/data_quality.py", title="Data quality", icon="✅"),
    ],
})
nav.run()
