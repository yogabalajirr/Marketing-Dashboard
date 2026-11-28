"""Module 2 - data cleaning.

Each clean_* function takes a raw DataFrame and returns (clean DataFrame, log rows).
Every step records the row count before and after, which becomes the cleaning log
shown on the Data Quality page and in the project report.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

CHANNEL_MAP = {
    "email": "Email", "e-mail": "Email",
    "google ads": "Google Ads", "googleads": "Google Ads",
    "facebook": "Facebook", "instagram": "Instagram",
    "youtube": "YouTube", "website": "Website",
}

CAMPAIGN_COLUMNS = {
    "Campaign_ID": "campaign_id", "Company": "company", "Campaign_Type": "campaign_type",
    "Target_Audience": "target_audience", "Duration": "duration", "Channel_Used": "channel",
    "Conversion_Rate": "conversion_rate", "Acquisition_Cost": "acquisition_cost", "ROI": "roi",
    "Location": "location", "Language": "language", "Clicks": "clicks", "Impressions": "impressions",
    "Engagement_Score": "engagement_score", "Customer_Segment": "customer_segment", "Date": "date",
}
SOCIAL_COLUMNS = {
    "ad_id": "ad_id", "xyz_campaign_id": "xyz_campaign_id", "fb_campaign_id": "fb_campaign_id",
    "age": "age", "gender": "gender", "interest": "interest", "Impressions": "impressions",
    "Clicks": "clicks", "Spent": "spend", "Total_Conversion": "total_conversions",
    "Approved_Conversion": "approved_conversions",
}


class CleaningLog:
    """Collects one row per cleaning step."""

    def __init__(self, table: str):
        self.table = table
        self.rows: list[dict] = []

    def add(self, step: str, before: int, after: int, detail: str) -> None:
        self.rows.append({"table": self.table, "step": step, "rows_before": before,
                          "rows_after": after, "rows_changed": before - after, "detail": detail})


def standardise_channel(s: pd.Series) -> pd.Series:
    key = s.astype(str).str.strip().str.lower()
    return key.map(CHANNEL_MAP).fillna(s.astype(str).str.strip().str.title())


def parse_money(s: pd.Series) -> pd.Series:
    """'$16,174.00' -> 16174.0 ; blanks and junk -> NaN."""
    return pd.to_numeric(s.astype(str).str.replace(r"[$,\s]", "", regex=True), errors="coerce")


def iqr_outlier(s: pd.Series, k: float = 1.5) -> pd.Series:
    q1, q3 = s.quantile([0.25, 0.75])
    iqr = q3 - q1
    return (s < q1 - k * iqr) | (s > q3 + k * iqr)


def clean_campaigns(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    log = CleaningLog("campaigns")
    df = raw.rename(columns=CAMPAIGN_COLUMNS).copy()
    n = len(df)
    log.add("Load raw file", n, n, f"{n:,} rows, {df.shape[1]} columns; columns renamed to snake_case")

    before = len(df)
    df = df.drop_duplicates()
    log.add("Drop exact duplicate rows", before, len(df), "Identical rows from a repeated export")

    before = len(df)
    df = df.drop_duplicates(subset="campaign_id", keep="first")
    log.add("Drop duplicate campaign_id", before, len(df), "Kept the first row for each campaign_id")

    raw_labels = df["channel"].nunique()
    df["channel"] = standardise_channel(df["channel"])
    for col in ["company", "campaign_type", "target_audience", "location", "language", "customer_segment"]:
        df[col] = df[col].astype("string").str.strip()
    log.add("Standardise channel labels", len(df), len(df),
            f"{raw_labels} spellings collapsed to {df['channel'].nunique()} channels (e.g. 'E-Mail' -> 'Email')")

    df["spend"] = parse_money(df["acquisition_cost"])
    df["duration_days"] = pd.to_numeric(df["duration"].astype(str).str.extract(r"(\d+)")[0], errors="coerce")
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    log.add("Parse text fields", len(df), len(df),
            "acquisition_cost '$1,234.00' -> spend (float); duration '30 days' -> duration_days (int); date -> datetime")

    before = len(df)
    df = df.dropna(subset=["spend", "clicks", "impressions", "date"])
    log.add("Drop rows missing core metrics", before, len(df),
            "spend, clicks, impressions or date missing: KPIs cannot be computed for these rows")

    n_loc = int(df["location"].isna().sum())
    df["location"] = df["location"].fillna("Unknown")
    n_eng = int(df["engagement_score"].isna().sum())
    df["engagement_score"] = df["engagement_score"].fillna(
        df.groupby("channel")["engagement_score"].transform("median"))
    log.add("Fill non-critical gaps", len(df), len(df),
            f"{n_loc} missing locations -> 'Unknown'; {n_eng} missing engagement scores -> channel median")

    before = len(df)
    df = df[(df["clicks"] <= df["impressions"]) & (df["spend"] >= 0) & (df["impressions"] > 0)]
    log.add("Drop impossible rows", before, len(df), "clicks > impressions, negative spend or zero impressions")

    # ROI arrives as a ratio (1.5 = 150%). If a file stores it as a percentage, convert.
    roi_scale = "ratio"
    if df["roi"].median() > 20:
        df["roi"] = df["roi"] / 100
        roi_scale = "percentage, divided by 100"
    df["clicks"] = df["clicks"].astype(int)
    df["impressions"] = df["impressions"].astype(int)
    df["conversions"] = (df["clicks"] * df["conversion_rate"]).round().astype(int)
    df["revenue"] = (df["spend"] * (1 + df["roi"])).round(2)
    df["month"] = df["date"].dt.to_period("M").astype(str)
    df["quarter"] = "Q" + df["date"].dt.quarter.astype(str)
    df["weekday"] = df["date"].dt.day_name()
    df["roi_outlier"] = iqr_outlier(df["roi"])
    log.add("Add derived columns", len(df), len(df),
            f"conversions = clicks x conversion_rate; revenue = spend x (1 + ROI) [ROI read as {roi_scale}]; "
            f"month, quarter, weekday; {int(df['roi_outlier'].sum())} ROI outliers flagged (IQR rule), not removed")

    cols = ["campaign_id", "company", "campaign_type", "channel", "target_audience", "customer_segment",
            "location", "language", "date", "month", "quarter", "weekday", "duration_days", "spend",
            "impressions", "clicks", "conversions", "conversion_rate", "revenue", "roi", "engagement_score",
            "roi_outlier"]
    return df[cols].sort_values("date").reset_index(drop=True), log.rows


def clean_social_ads(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    log = CleaningLog("social_ads")
    df = raw.rename(columns=SOCIAL_COLUMNS).copy()
    n = len(df)
    log.add("Load raw file", n, n, f"{n:,} Facebook ads, {df.shape[1]} columns")

    before = len(df)
    df = df.drop_duplicates(subset="ad_id")
    log.add("Drop duplicate ad_id", before, len(df), "One row per ad")

    before = len(df)
    df = df.dropna(subset=["impressions", "clicks", "spend"])
    df = df[(df["clicks"] <= df["impressions"]) & (df["spend"] >= 0)]
    log.add("Drop impossible or incomplete rows", before, len(df), "Missing metrics, clicks > impressions, negative spend")

    df["gender"] = df["gender"].astype(str).str.upper().map({"M": "Male", "F": "Female"}).fillna("Unknown")
    df["campaign"] = "Campaign " + df["xyz_campaign_id"].astype(str)
    df["conversion_without_click"] = (df["clicks"] == 0) & (df["total_conversions"] > 0)
    log.add("Flag conversions without clicks", len(df), len(df),
            f"{int(df['conversion_without_click'].sum())} ads report conversions with 0 clicks. Kept: Facebook "
            "counts view-through conversions, so these are plausible, but they are excluded from CVR")
    return df.reset_index(drop=True), log.rows


def clean_web_traffic(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    log = CleaningLog("web_traffic")
    df = raw.copy()
    n = len(df)
    log.add("Load raw file", n, n, f"{n:,} channel-days")

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["channel"] = standardise_channel(df["channel"])
    before = len(df)
    df = df.dropna(subset=["date"]).drop_duplicates(subset=["date", "channel"], keep="first")
    log.add("Drop duplicate channel-days", before, len(df), "Same date and channel reported twice")

    full = pd.MultiIndex.from_product(
        [pd.date_range(df["date"].min(), df["date"].max(), freq="D"), sorted(df["channel"].unique())])
    have = pd.MultiIndex.from_frame(df[["date", "channel"]])
    gaps = len(full.difference(have))
    log.add("Check for tracking gaps", len(df), len(df),
            f"{gaps} missing channel-days found; left as gaps (not imputed) so totals are not invented")

    df["month"] = df["date"].dt.to_period("M").astype(str)
    return df.sort_values(["date", "channel"]).reset_index(drop=True), log.rows


def summarise_quality(df: pd.DataFrame) -> pd.DataFrame:
    """Column profile used on the Data Quality page."""
    return pd.DataFrame({
        "column": df.columns,
        "dtype": [str(t) for t in df.dtypes],
        "missing": df.isna().sum().values,
        "unique": df.nunique().values,
        "example": [df[c].dropna().iloc[0] if df[c].notna().any() else np.nan for c in df.columns],
    })
