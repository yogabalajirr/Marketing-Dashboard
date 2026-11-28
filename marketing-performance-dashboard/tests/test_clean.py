"""Cleaning tests: each problem we inject is fixed, and the log records it."""
import pandas as pd

from src.clean import clean_campaigns, parse_money, standardise_channel


def raw_rows():
    row = {"Campaign_ID": 1, "Company": "TechCorp", "Campaign_Type": "Email", "Target_Audience": "All Ages",
           "Duration": "30 days", "Channel_Used": "Email", "Conversion_Rate": 0.1, "Acquisition_Cost": "$1,000.00",
           "ROI": 2.0, "Location": "Miami", "Language": "English", "Clicks": 100, "Impressions": 1000,
           "Engagement_Score": 5, "Customer_Segment": "Foodies", "Date": "2025-03-01"}
    rows = [row, dict(row),                                                     # exact duplicate
            {**row, "Campaign_ID": 2, "Channel_Used": " youtube "},             # messy label
            {**row, "Campaign_ID": 3, "Clicks": 5000},                          # clicks > impressions
            {**row, "Campaign_ID": 4, "Acquisition_Cost": None},                # missing spend
            {**row, "Campaign_ID": 5, "Location": None}]                        # fillable gap
    return pd.DataFrame(rows)


def test_parse_helpers():
    assert parse_money(pd.Series(["$16,174.00"])).iloc[0] == 16174.0
    assert standardise_channel(pd.Series(["E-Mail", "google ads ", "Youtube"])).tolist() == ["Email", "Google Ads", "YouTube"]


def test_clean_campaigns_fixes_injected_problems():
    df, log = clean_campaigns(raw_rows())
    assert sorted(df["campaign_id"]) == [1, 2, 5]
    assert set(df["channel"]) == {"Email", "YouTube"}
    assert df.loc[df["campaign_id"] == 5, "location"].iloc[0] == "Unknown"
    first = df[df["campaign_id"] == 1].iloc[0]
    assert first.spend == 1000.0 and first.duration_days == 30
    assert first.conversions == 10 and first.revenue == 3000.0      # 100 x 0.1 ; 1000 x (1 + 2)
    steps = {r["step"]: r["rows_changed"] for r in log}
    assert steps["Drop exact duplicate rows"] == 1
    assert steps["Drop impossible rows"] == 1
    assert steps["Drop rows missing core metrics"] == 1
