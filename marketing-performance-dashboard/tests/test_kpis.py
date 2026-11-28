"""Unit tests for the KPI formulas, using tiny hand-made tables with known answers."""
import math

import pandas as pd

from src.kpis import kpi_summary, pct_change, safe_div, social_summary


def campaigns(rows):
    base = {"campaign_id": 1, "engagement_score": 5, "spend": 0, "impressions": 0, "clicks": 0,
            "conversions": 0, "revenue": 0, "channel": "Email"}
    return pd.DataFrame([{**base, "campaign_id": i, **r} for i, r in enumerate(rows)])


def test_basic_ratios():
    k = kpi_summary(campaigns([{"spend": 100, "impressions": 1000, "clicks": 50, "conversions": 5, "revenue": 300}])).iloc[0]
    assert k.ctr == 5.0          # 50 / 1000
    assert k.cvr == 10.0         # 5 / 50
    assert k.cpc == 2.0          # 100 / 50
    assert k.cpm == 100.0        # 100 / 1000 * 1000
    assert k.cpa == 20.0         # 100 / 5
    assert k.roi == 200.0        # (300 - 100) / 100
    assert k.roas == 3.0


def test_zero_denominators_give_nan_not_errors():
    k = kpi_summary(campaigns([{"spend": 0, "impressions": 0, "clicks": 0, "conversions": 0, "revenue": 0}])).iloc[0]
    for col in ["ctr", "cvr", "cpc", "cpa", "roi", "roas"]:
        assert math.isnan(k[col]), col


def test_group_ratio_is_sum_then_divide():
    # Small campaign: 1/10 = 10% CTR. Big campaign: 100/10,000 = 1% CTR.
    # Averaging ratios would say 5.5%; the correct pooled CTR is 101/10,010 = 1.009%.
    df = campaigns([{"impressions": 10, "clicks": 1}, {"impressions": 10_000, "clicks": 100}])
    assert round(kpi_summary(df).iloc[0].ctr, 3) == 1.009


def test_grouping_by_channel():
    df = campaigns([{"channel": "Email", "spend": 10, "revenue": 30},
                    {"channel": "YouTube", "spend": 10, "revenue": 5}])
    g = kpi_summary(df, "channel").set_index("channel")
    assert g.loc["Email", "roi"] == 200.0
    assert g.loc["YouTube", "roi"] == -50.0


def test_engagement_is_impression_weighted():
    df = campaigns([{"impressions": 900, "engagement_score": 10}, {"impressions": 100, "engagement_score": 0}])
    assert kpi_summary(df).iloc[0].engagement == 9.0


def test_safe_div_and_pct_change():
    assert math.isnan(safe_div(1, 0))
    assert pct_change(110, 100) == 10.0
    assert math.isnan(pct_change(5, 0))


def test_social_cvr_excludes_conversions_without_clicks():
    df = pd.DataFrame({"ad_id": [1, 2], "impressions": [1000, 1000], "clicks": [10, 0], "spend": [15.0, 0.0],
                       "total_conversions": [2, 3], "approved_conversions": [1, 1],
                       "conversion_without_click": [False, True]})
    s = social_summary(df).iloc[0]
    assert s.cvr == 20.0                 # 2 / 10 (the 3 click-less conversions are excluded)
    assert s.approval_rate == 40.0       # 2 / 5
