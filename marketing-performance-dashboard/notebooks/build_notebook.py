"""Builds notebooks/01_eda_and_kpi_analysis.ipynb (run from the project root):

    python notebooks/build_notebook.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/01_eda_and_kpi_analysis.ipynb
"""
from pathlib import Path

import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
    md("# Marketing Performance Dashboard: EDA and KPI analysis\n\n"
       "This notebook documents Modules 1 and 2 of the capstone: what the raw data looks like, what was wrong with "
       "it, how it was cleaned, and what the KPIs show. The same code runs in `src/` and powers the dashboard."),
    code("import sys, pathlib\n"
         "ROOT = pathlib.Path.cwd().parent if pathlib.Path.cwd().name == 'notebooks' else pathlib.Path.cwd()\n"
         "sys.path.insert(0, str(ROOT))\n"
         "import pandas as pd, matplotlib.pyplot as plt\n"
         "from src.config import CAMPAIGNS_FILE, SOCIAL_ADS_FILE, WEB_TRAFFIC_FILE, CHANNEL_COLORS\n"
         "from src.clean import clean_campaigns, clean_social_ads, clean_web_traffic\n"
         "from src.kpis import kpi_summary, monthly_kpis, social_summary, web_summary\n"
         "pd.set_option('display.width', 160); pd.set_option('display.max_columns', 30)\n"
         "plt.rcParams.update({'axes.spines.top': False, 'axes.spines.right': False, 'figure.dpi': 110})"),
    md("## 1. Raw data (Module 1: collection)\n\nThree sources, saved under `data/raw/` with the Kaggle file names."),
    code("raw = pd.read_csv(CAMPAIGNS_FILE)\nprint(raw.shape)\nraw.head()"),
    code("raw.info()"),
    md("### Problems found in the raw campaign file"),
    code("checks = {\n"
         "    'exact duplicate rows': int(raw.duplicated().sum()),\n"
         "    'distinct channel spellings': raw['Channel_Used'].nunique(),\n"
         "    'missing values (any column)': int(raw.isna().sum().sum()),\n"
         "    'clicks > impressions': int((raw['Clicks'] > raw['Impressions']).sum()),\n"
         "    'cost stored as text': raw['Acquisition_Cost'].dropna().iloc[0],\n"
         "    'duration stored as text': raw['Duration'].iloc[0],\n"
         "}\npd.Series(checks)"),
    code("raw['Channel_Used'].value_counts()"),
    md("## 2. Cleaning (Module 2)\n\nEach step logs rows before and after. Full logic: `src/clean.py`."),
    code("campaigns, log_c = clean_campaigns(raw)\n"
         "social, log_s = clean_social_ads(pd.read_csv(SOCIAL_ADS_FILE))\n"
         "web, log_w = clean_web_traffic(pd.read_csv(WEB_TRAFFIC_FILE))\n"
         "log = pd.DataFrame(log_c + log_s + log_w)\n"
         "log[['table', 'step', 'rows_before', 'rows_after', 'rows_changed']]"),
    code("campaigns.describe().T.round(2)"),
    md("### Distributions after cleaning"),
    code("fig, ax = plt.subplots(1, 3, figsize=(13, 3.2))\n"
         "campaigns['spend'].plot.hist(bins=40, ax=ax[0], color='#257de0'); ax[0].set_title('Spend per campaign ($)')\n"
         "(campaigns['roi'] * 100).clip(-100, 1000).plot.hist(bins=40, ax=ax[1], color='#257de0'); ax[1].set_title('ROI (%), clipped at 1000')\n"
         "campaigns['engagement_score'].plot.hist(bins=10, ax=ax[2], color='#257de0'); ax[2].set_title('Engagement score')\n"
         "plt.tight_layout()"),
    md("ROI is heavily right-skewed: most campaigns return between -40% and +170%, a few return over 1,000%. "
       "These are **flagged** as outliers with the IQR rule but kept, because they are real winners, not errors."),
    code("print(f\"{campaigns['roi_outlier'].sum():,} campaigns flagged as ROI outliers ({campaigns['roi_outlier'].mean():.1%})\")"),
    md("## 3. KPI analysis\n\nRule: sum the counts first, then divide. Averaging row-level ratios would weight a tiny "
       "campaign the same as a huge one."),
    code("ch = kpi_summary(campaigns, 'channel').sort_values('roi', ascending=False)\n"
         "ch[['channel', 'campaigns', 'spend', 'revenue', 'ctr', 'cvr', 'cpc', 'cpa', 'roi', 'engagement']].round(2)"),
    code("naive = campaigns.assign(ctr_row=campaigns.clicks / campaigns.impressions * 100).groupby('channel')['ctr_row'].mean()\n"
         "pd.DataFrame({'pooled CTR (correct)': ch.set_index('channel')['ctr'], 'mean of row CTRs (wrong)': naive}).round(3)"),
    code("fig, ax = plt.subplots(figsize=(8, 3.2))\n"
         "d = ch.sort_values('roi')\n"
         "ax.barh(d['channel'], d['roi'], color=[CHANNEL_COLORS[c] for c in d['channel']])\n"
         "ax.axvline(0, color='#c2c2c2'); ax.set_title('ROI by channel (%)', loc='left')\n"
         "for y, v in enumerate(d['roi']): ax.text(max(v, 0) + 4, y, f'{v:.0f}%', va='center', fontsize=9)"),
    md("### Seasonality"),
    code("m = monthly_kpis(campaigns)\n"
         "fig, ax = plt.subplots(figsize=(9, 3))\n"
         "ax.plot(m['month'], m['cvr'], marker='o', color='#257de0'); ax.set_title('Conversion rate by month (%)', loc='left')\n"
         "plt.xticks(rotation=45); m[['month', 'spend', 'revenue', 'cvr', 'roi']].round(1).T"),
    md("### Segment x channel"),
    code("kpi_summary(campaigns, ['customer_segment', 'channel']).pivot(index='customer_segment', columns='channel', values='roi').round(0)"),
    md("### Campaign types"),
    code("kpi_summary(campaigns, 'campaign_type')[['campaign_type', 'ctr', 'cvr', 'roi', 'engagement']].round(2)"),
    md("## 4. Social media and website"),
    code("social_summary(social, 'age')[['age', 'ads', 'spend', 'ctr', 'cvr', 'cpa', 'approval_rate']].round(4)"),
    code("web_summary(web, 'channel')[['channel', 'sessions', 'bounce_rate', 'ecom_conversion_rate', 'revenue_per_session']].round(2)"),
    md("## 5. Findings carried into the dashboard\n\nThe rules in `src/insights.py` turn the tables above into sentences:"),
    code("from src.insights import generate_insights\n"
         "for i in generate_insights(campaigns, social, web):\n"
         "    print(f'- {i.title}: {i.finding}')"),
]
nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3",
                                                               "language": "python"}})
out = Path(__file__).with_name("01_eda_and_kpi_analysis.ipynb")
nbf.write(nb, out)
print("wrote", out)
