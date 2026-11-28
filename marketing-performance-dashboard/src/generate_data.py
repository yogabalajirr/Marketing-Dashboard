"""Generate realistic raw marketing data in the same schemas as the Kaggle datasets.

Why: the capstone brief allows "self-created marketing datasets". The files are written
with the exact Kaggle file and column names, so the real downloads can replace them:

  data/raw/marketing_campaign_dataset.csv  <- Kaggle manishabhatt22/marketing-campaign-performance-dataset
  data/raw/KAG_conversion_data.csv         <- Kaggle loveall/clicks-conversion-tracking
  data/raw/web_traffic.csv                 <- generated only (no Kaggle equivalent)

The generator builds in believable structure (channel strengths, segment x channel
affinity, Q4 seasonality) and a small amount of deliberate dirt (duplicates, missing
values, inconsistent labels, impossible rows) so the cleaning step has real work to do.

Run:  python -m src.generate_data            (20,000 campaigns, seed 42)
      python -m src.generate_data --rows 50000 --seed 7
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from src.config import CAMPAIGNS_FILE, RAW_DIR, SOCIAL_ADS_FILE, WEB_TRAFFIC_FILE

YEAR = 2025

# channel: (base CTR, base conversion rate, CPM in $, base engagement 1-10)
CHANNEL_PARAMS = {
    "Email":      (0.045, 0.110, 18.0, 6.0),
    "Google Ads": (0.060, 0.075, 42.0, 4.8),
    "Facebook":   (0.028, 0.050, 14.0, 5.6),
    "Instagram":  (0.034, 0.062, 22.0, 7.0),
    "YouTube":    (0.020, 0.055, 35.0, 6.6),
    "Website":    (0.050, 0.085, 25.0, 5.0),
}
# campaign type: (CTR multiplier, CVR multiplier, engagement boost)
TYPE_PARAMS = {
    "Email":        (1.00, 1.10, 0.0),
    "Search":       (1.30, 1.20, -0.4),
    "Display":      (0.60, 0.80, -0.6),
    "Social Media": (0.90, 0.95, 0.6),
    "Influencer":   (1.10, 1.00, 1.0),
}
# conversion-rate lift when a segment meets a channel it likes
SEGMENT_AFFINITY = {
    "Tech Enthusiasts":    {"Google Ads": 1.25, "YouTube": 1.20},
    "Fashionistas":        {"Instagram": 1.35, "Facebook": 1.10},
    "Foodies":             {"Instagram": 1.20, "YouTube": 1.10},
    "Outdoor Adventurers": {"YouTube": 1.30, "Facebook": 1.05},
    "Health & Wellness":   {"Email": 1.30, "Website": 1.10},
}
SEGMENT_AOV = {  # average order value in $
    "Tech Enthusiasts": 63, "Fashionistas": 38, "Foodies": 20,
    "Outdoor Adventurers": 54, "Health & Wellness": 32,
}
MONTH_CVR = np.array([0.92, 0.90, 0.97, 1.00, 1.02, 0.95, 0.90, 0.93, 1.00, 1.05, 1.25, 1.30])
MONTH_VOLUME = np.array([0.85, 0.80, 0.90, 0.95, 1.00, 0.95, 0.90, 0.95, 1.00, 1.05, 1.30, 1.40])

COMPANIES = ["Innovate Industries", "NexGen Systems", "Alpha Innovations", "DataTech Solutions", "TechCorp"]
AUDIENCES = ["Men 18-24", "Men 25-34", "Women 25-34", "Women 35-44", "All Ages"]
LOCATIONS = ["New York", "Los Angeles", "Chicago", "Houston", "Miami"]
LANGUAGES = ["English", "Spanish", "French", "German", "Mandarin"]
LANG_P = [0.60, 0.15, 0.08, 0.08, 0.09]


def _campaign_dates(rng: np.random.Generator, n: int) -> pd.DatetimeIndex:
    days = pd.date_range(f"{YEAR}-01-01", f"{YEAR}-12-31", freq="D")
    w = MONTH_VOLUME[days.month - 1]
    return pd.DatetimeIndex(rng.choice(days, size=n, p=w / w.sum()))


def generate_campaigns(n: int, rng: np.random.Generator) -> pd.DataFrame:
    channels = rng.choice(list(CHANNEL_PARAMS), size=n)
    ctypes = rng.choice(list(TYPE_PARAMS), size=n)
    segments = rng.choice(list(SEGMENT_AOV), size=n)
    dates = _campaign_dates(rng, n)
    duration = rng.choice([15, 30, 45, 60], size=n, p=[0.2, 0.35, 0.25, 0.2])

    base = np.array([CHANNEL_PARAMS[c] for c in channels])
    tmul = np.array([TYPE_PARAMS[t] for t in ctypes])
    affinity = np.array([SEGMENT_AFFINITY[s].get(c, 1.0) for s, c in zip(segments, channels)])
    season = MONTH_CVR[dates.month - 1]

    impressions = np.round(rng.lognormal(np.log(15000 * duration / 30), 0.45)).astype(int)
    ctr = np.clip(base[:, 0] * tmul[:, 0] * rng.lognormal(0, 0.25, n), 0.002, 0.30)
    clicks = rng.binomial(impressions, ctr)
    cvr = np.clip(base[:, 1] * tmul[:, 1] * affinity * season * rng.lognormal(0, 0.30, n), 0.005, 0.40)
    conversions = rng.binomial(clicks, cvr)
    conversion_rate = np.round(np.divide(conversions, clicks, out=np.zeros(n), where=clicks > 0), 4)

    spend = impressions / 1000 * base[:, 2] * rng.lognormal(0, 0.20, n) + rng.uniform(300, 1500, n)
    aov = np.array([SEGMENT_AOV[s] for s in segments])
    revenue = conversions * aov * rng.lognormal(0, 0.25, n)
    roi = np.round((revenue - spend) / spend, 2)

    engagement = np.clip(np.round(base[:, 3] + tmul[:, 2] + rng.normal(0, 1.5, n)), 1, 10).astype(int)

    df = pd.DataFrame({
        "Campaign_ID": np.arange(1, n + 1),
        "Company": rng.choice(COMPANIES, size=n),
        "Campaign_Type": ctypes,
        "Target_Audience": rng.choice(AUDIENCES, size=n),
        "Duration": [f"{d} days" for d in duration],
        "Channel_Used": channels,
        "Conversion_Rate": conversion_rate,
        "Acquisition_Cost": [f"${v:,.2f}" for v in spend],
        "ROI": roi,
        "Location": rng.choice(LOCATIONS, size=n),
        "Language": rng.choice(LANGUAGES, size=n, p=LANG_P),
        "Clicks": clicks,
        "Impressions": impressions,
        "Engagement_Score": engagement,
        "Customer_Segment": segments,
        "Date": dates.strftime("%Y-%m-%d"),
    })
    return _dirty_campaigns(df, rng)


def _dirty_campaigns(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Inject the kinds of problems real exports have."""
    df = df.copy()
    n = len(df)
    df["Clicks"] = df["Clicks"].astype("float")
    df["Engagement_Score"] = df["Engagement_Score"].astype("float")
    df["Location"] = df["Location"].astype("object")

    # inconsistent channel labels (~1.5%)
    variants = {"Google Ads": ["google ads", " Google Ads", "Google ads"], "YouTube": ["Youtube", "youtube "],
                "Instagram": ["instagram", "INSTAGRAM"], "Facebook": ["facebook"], "Email": ["email", "E-mail"],
                "Website": ["website "]}
    idx = rng.choice(n, size=int(n * 0.015), replace=False)
    df.loc[idx, "Channel_Used"] = [rng.choice(variants[c]) for c in df.loc[idx, "Channel_Used"]]

    # missing values
    for col, share in [("Location", 0.008), ("Engagement_Score", 0.006), ("Clicks", 0.003), ("Acquisition_Cost", 0.002)]:
        idx = rng.choice(n, size=int(n * share), replace=False)
        df.loc[idx, col] = np.nan

    # impossible rows: clicks greater than impressions
    idx = rng.choice(n, size=40, replace=False)
    df.loc[idx, "Clicks"] = df.loc[idx, "Impressions"] * rng.uniform(1.1, 2.0, len(idx))
    df["Clicks"] = df["Clicks"].round()

    # exact duplicates (export ran twice for some rows)
    dups = df.sample(150, random_state=int(rng.integers(1_000_000)))
    df = pd.concat([df, dups], ignore_index=True)
    return df.sample(frac=1, random_state=int(rng.integers(1_000_000))).reset_index(drop=True)


def generate_social_ads(rng: np.random.Generator) -> pd.DataFrame:
    """Facebook ad-level data in the KAG_conversion_data.csv schema (1,143 ads, 3 campaigns)."""
    plan = [(916, 54, 8_000), (936, 464, 20_000), (1178, 625, 180_000)]  # campaign, ads, median impressions
    ages = ["30-34", "35-39", "40-44", "45-49"]
    age_p = [0.37, 0.23, 0.18, 0.22]
    age_ctr = {"30-34": 0.80, "35-39": 0.95, "40-44": 1.10, "45-49": 1.30}
    age_cvr = {"30-34": 1.30, "35-39": 1.00, "40-44": 0.85, "45-49": 0.75}
    interests = [2, 7, 10, 15, 16, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 36, 63, 64, 65,
                 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114]
    rows, ad_id = [], 708_746
    for xyz, n_ads, med in plan:
        fb_ids = rng.integers(103_000, 180_000, size=max(n_ads // 3, 1))
        for _ in range(n_ads):
            age = rng.choice(ages, p=age_p)
            gender = rng.choice(["M", "F"], p=[0.48, 0.52])
            impressions = int(rng.lognormal(np.log(med), 0.9)) + 87
            ctr = 0.00018 * age_ctr[age] * (1.15 if gender == "F" else 1.0) * rng.lognormal(0, 0.35)
            clicks = int(rng.binomial(impressions, min(ctr, 0.01)))
            spent = round(clicks * rng.uniform(1.2, 1.8), 2)
            total_conv = int(rng.poisson(impressions / 60_000 * age_cvr[age]) + rng.choice([0, 1], p=[0.35, 0.65]))
            approved = int(rng.binomial(total_conv, 0.38 * age_cvr[age] / 1.1))
            rows.append({
                "ad_id": ad_id, "xyz_campaign_id": xyz, "fb_campaign_id": int(rng.choice(fb_ids)),
                "age": age, "gender": gender, "interest": int(rng.choice(interests)),
                "Impressions": impressions, "Clicks": clicks, "Spent": spent,
                "Total_Conversion": total_conv, "Approved_Conversion": approved,
            })
            ad_id += int(rng.integers(1, 5))
    return pd.DataFrame(rows)


def generate_web_traffic(rng: np.random.Generator) -> pd.DataFrame:
    """Daily website sessions by acquisition channel for one year."""
    params = {  # sessions/day, bounce rate, avg session seconds, transaction rate, AOV $
        "Email": (900, 0.32, 210, 0.034, 82), "Google Ads": (1800, 0.45, 150, 0.026, 95),
        "Facebook": (1100, 0.58, 95, 0.012, 64), "Instagram": (1000, 0.55, 105, 0.015, 71),
        "YouTube": (600, 0.62, 120, 0.010, 110), "Website": (2500, 0.40, 175, 0.022, 88),
    }
    days = pd.date_range(f"{YEAR}-01-01", f"{YEAR}-12-31", freq="D")
    weekday = np.where(days.dayofweek >= 5, 0.80, 1.0)
    month = MONTH_VOLUME[days.month - 1]
    frames = []
    for ch, (base, bounce, dur, tr, aov) in params.items():
        n = len(days)
        sessions = np.round(base * weekday * month * rng.lognormal(0, 0.12, n)).astype(int)
        transactions = rng.binomial(sessions, tr * MONTH_CVR[days.month - 1])
        frames.append(pd.DataFrame({
            "date": days.strftime("%Y-%m-%d"), "channel": ch, "sessions": sessions,
            "users": np.round(sessions * rng.uniform(0.74, 0.82, n)).astype(int),
            "bounce_rate": np.round(np.clip(bounce + rng.normal(0, 0.03, n), 0.05, 0.95), 3),
            "avg_session_sec": np.round(dur * rng.lognormal(0, 0.15, n)).astype(int),
            "transactions": transactions,
            "revenue": np.round(transactions * aov * rng.lognormal(0, 0.10, n), 2),
        }))
    df = pd.concat(frames, ignore_index=True)
    df = pd.concat([df, df.sample(3, random_state=1)], ignore_index=True)  # a few duplicate days
    return df.drop(index=rng.choice(len(df), size=5, replace=False)).reset_index(drop=True)  # tracking gaps


def main(rows: int = 20_000, seed: int = 42) -> None:
    rng = np.random.default_rng(seed)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    generate_campaigns(rows, rng).to_csv(CAMPAIGNS_FILE, index=False)
    generate_social_ads(rng).to_csv(SOCIAL_ADS_FILE, index=False)
    generate_web_traffic(rng).to_csv(WEB_TRAFFIC_FILE, index=False)
    for f in (CAMPAIGNS_FILE, SOCIAL_ADS_FILE, WEB_TRAFFIC_FILE):
        print(f"wrote {f.relative_to(f.parents[2])}  ({sum(1 for _ in open(f)) - 1:,} rows)")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--rows", type=int, default=20_000)
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args()
    main(a.rows, a.seed)
