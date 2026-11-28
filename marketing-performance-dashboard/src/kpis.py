"""Module 2 - KPI calculations. Every formula in the project lives here.

Rule used throughout: for any group, SUM the raw counts first and DIVIDE second.
Averaging row-level ratios would give a 100-impression campaign the same weight as a
100,000-impression one.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SUM_COLS = ["spend", "impressions", "clicks", "conversions", "revenue"]

KPI_DEFINITIONS = pd.DataFrame([
    ("CTR", "clicks / impressions x 100", "How compelling the ad is"),
    ("Conversion rate (CVR)", "conversions / clicks x 100", "How well the offer or landing page converts"),
    ("CPC", "spend / clicks", "Price of traffic"),
    ("CPM", "spend / impressions x 1,000", "Price of reach"),
    ("CPA", "spend / conversions", "Price of one customer"),
    ("ROI", "(revenue - spend) / spend x 100", "Profit per $ spent"),
    ("ROAS", "revenue / spend", "Revenue per $ spent"),
    ("Engagement score", "impression-weighted mean of engagement_score", "Audience interest (1-10)"),
    ("Approval rate", "approved_conversions / total_conversions x 100", "Share of enquiries that bought (Facebook ads)"),
    ("Bounce rate", "session-weighted mean of bounce_rate", "Landing-page quality (web traffic)"),
], columns=["KPI", "Formula", "Meaning"])


def safe_div(num, den):
    """Element-wise division that returns NaN (not inf, not an error) when the denominator is 0."""
    num = np.asarray(num, dtype=float)
    den = np.asarray(den, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(den == 0, np.nan, num / np.where(den == 0, 1, den))
    return out if out.ndim else float(out)


def _add_ratios(g: pd.DataFrame) -> pd.DataFrame:
    g["ctr"] = safe_div(g["clicks"], g["impressions"]) * 100
    g["cvr"] = safe_div(g["conversions"], g["clicks"]) * 100
    g["cpc"] = safe_div(g["spend"], g["clicks"])
    g["cpm"] = safe_div(g["spend"], g["impressions"]) * 1000
    g["cpa"] = safe_div(g["spend"], g["conversions"])
    g["roi"] = safe_div(g["revenue"] - g["spend"], g["spend"]) * 100
    g["roas"] = safe_div(g["revenue"], g["spend"])
    return g


def kpi_summary(df: pd.DataFrame, by: str | list[str] | None = None) -> pd.DataFrame:
    """Totals + ratio KPIs, overall (by=None) or per group. Works on the campaigns table."""
    if df.empty:
        cols = ([by] if isinstance(by, str) else (by or [])) + SUM_COLS + \
               ["campaigns", "engagement", "ctr", "cvr", "cpc", "cpm", "cpa", "roi", "roas"]
        return pd.DataFrame(columns=cols)
    d = df.assign(_eng_w=df["engagement_score"] * df["impressions"])
    agg = {c: "sum" for c in SUM_COLS} | {"_eng_w": "sum", "campaign_id": "count"}
    if by is None:
        g = d.agg(agg).to_frame().T.astype(float)
    else:
        g = d.groupby(by, observed=True).agg(agg).reset_index()
    g = g.rename(columns={"campaign_id": "campaigns"})
    g["engagement"] = safe_div(g.pop("_eng_w"), g["impressions"])
    return _add_ratios(g)


def overall_kpis(df: pd.DataFrame) -> dict:
    s = kpi_summary(df)
    return {} if s.empty else s.iloc[0].to_dict()


def monthly_kpis(df: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    keys = ["month"] + ([by] if by else [])
    return kpi_summary(df, keys).sort_values(keys).reset_index(drop=True)


def pct_change(current: float, previous: float) -> float:
    """Percent change; NaN when there is no previous value or it is 0."""
    if previous is None or pd.isna(previous) or previous == 0 or pd.isna(current):
        return np.nan
    return (current - previous) / abs(previous) * 100


def period_deltas(df: pd.DataFrame) -> tuple[dict, dict, str | None, str | None]:
    """KPIs for the latest month in the selection vs the month before it."""
    months = sorted(df["month"].unique())
    if not months:
        return {}, {}, None, None
    cur_m = months[-1]
    prev_m = months[-2] if len(months) > 1 else None
    cur = overall_kpis(df[df["month"] == cur_m])
    prev = overall_kpis(df[df["month"] == prev_m]) if prev_m else {}
    return cur, prev, cur_m, prev_m


def funnel(df: pd.DataFrame) -> pd.DataFrame:
    k = overall_kpis(df)
    stages = [("Impressions", k.get("impressions", 0)), ("Clicks", k.get("clicks", 0)),
              ("Conversions", k.get("conversions", 0))]
    f = pd.DataFrame(stages, columns=["stage", "count"])
    f["pct_of_previous"] = safe_div(f["count"], f["count"].shift(1)) * 100
    return f


# ---------- Facebook ads (social_ads table) ----------

def social_summary(df: pd.DataFrame, by: str | list[str] | None = None) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    d = df.assign(_clicked_conv=np.where(df["conversion_without_click"], 0, df["total_conversions"]))
    agg = {"impressions": "sum", "clicks": "sum", "spend": "sum", "total_conversions": "sum",
           "approved_conversions": "sum", "_clicked_conv": "sum", "ad_id": "count"}
    g = d.agg(agg).to_frame().T.astype(float) if by is None else d.groupby(by, observed=True).agg(agg).reset_index()
    g = g.rename(columns={"ad_id": "ads"})
    g["ctr"] = safe_div(g["clicks"], g["impressions"]) * 100
    g["cpc"] = safe_div(g["spend"], g["clicks"])
    g["cpm"] = safe_div(g["spend"], g["impressions"]) * 1000
    g["cvr"] = safe_div(g.pop("_clicked_conv"), g["clicks"]) * 100
    g["cpa"] = safe_div(g["spend"], g["approved_conversions"])
    g["approval_rate"] = safe_div(g["approved_conversions"], g["total_conversions"]) * 100
    return g


# ---------- Website traffic (web_traffic table) ----------

def web_summary(df: pd.DataFrame, by: str | list[str] | None = None) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    d = df.assign(_bounces=df["bounce_rate"] * df["sessions"], _dur=df["avg_session_sec"] * df["sessions"])
    agg = {"sessions": "sum", "users": "sum", "transactions": "sum", "revenue": "sum", "_bounces": "sum", "_dur": "sum"}
    g = d.agg(agg).to_frame().T.astype(float) if by is None else d.groupby(by, observed=True).agg(agg).reset_index()
    g["bounce_rate"] = safe_div(g.pop("_bounces"), g["sessions"]) * 100
    g["avg_session_sec"] = safe_div(g.pop("_dur"), g["sessions"])
    g["ecom_conversion_rate"] = safe_div(g["transactions"], g["sessions"]) * 100
    g["revenue_per_session"] = safe_div(g["revenue"], g["sessions"])
    return g
