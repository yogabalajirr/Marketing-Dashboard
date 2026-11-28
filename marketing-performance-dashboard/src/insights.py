"""Module 4 - business insights and recommendations.

Plain, explainable rules (no machine learning: AI prediction is out of scope in the brief).
Each rule returns an Insight with one finding sentence that carries a number, and one
recommendation. Text is kept ASCII so it can go straight into the PDF report.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from src.kpis import kpi_summary, monthly_kpis, social_summary, web_summary


@dataclass
class Insight:
    category: str
    title: str
    finding: str
    recommendation: str
    evidence: pd.DataFrame = field(default_factory=pd.DataFrame, repr=False)


def money(x: float) -> str:
    if pd.isna(x):
        return "n/a"
    sign = "-" if x < 0 else ""
    x = abs(x)
    if x >= 1e6:
        return f"{sign}${x / 1e6:.2f}M"
    if x >= 1e3:
        return f"{sign}${x / 1e3:.1f}K"
    return f"{sign}${x:,.2f}"


def pct(x: float, digits: int = 1) -> str:
    return "n/a" if pd.isna(x) else f"{x:.{digits}f}%"


def best_campaigns(c: pd.DataFrame, n: int = 5) -> Insight | None:
    if len(c) < n:
        return None
    eligible = c[c["spend"] >= c["spend"].quantile(0.75)].copy()
    eligible["roi_pct"] = eligible["roi"] * 100
    top = eligible.nlargest(n, "roi_pct")
    lead = top.iloc[0]
    main_channel = top["channel"].mode().iat[0]
    k = int((top["channel"] == main_channel).sum())
    return Insight(
        "Campaigns", "Best-performing campaigns",
        f"Campaign {lead.campaign_id} ({lead.campaign_type} on {lead.channel}, {lead.customer_segment}) returned "
        f"{pct(lead.roi_pct, 0)} ROI on {money(lead.spend)} spend. {k} of the top {n} campaigns "
        f"(among the 25% with the largest budgets) ran on {main_channel}.",
        f"Use the top campaigns' creative, audience and offer as the template for the next {main_channel} briefs.",
        top[["campaign_id", "channel", "campaign_type", "customer_segment", "spend", "revenue", "roi_pct"]],
    )


def channel_roi(c: pd.DataFrame) -> Insight | None:
    g = kpi_summary(c, "channel").dropna(subset=["roi"])
    if len(g) < 2:
        return None
    g = g.sort_values("roi", ascending=False)
    best, worst = g.iloc[0], g.iloc[-1]
    shift = 0.10 * worst.spend
    gain = shift * (best.roi - worst.roi) / 100
    return Insight(
        "Channels", "Highest-return channel",
        f"{best.channel} returns {pct(best.roi, 0)} ROI, against {pct(worst.roi, 0)} for {worst.channel}. "
        f"{best.channel} also has a CPA of {money(best.cpa)} vs {money(worst.cpa)}.",
        f"Move 10% of {worst.channel} spend ({money(shift)}) to {best.channel}. If current returns hold, that adds "
        f"roughly {money(gain)} profit. Test it on one month before a full shift.",
        g[["channel", "spend", "revenue", "roi", "cpa"]],
    )


def conversion_channels(c: pd.DataFrame) -> Insight | None:
    g = kpi_summary(c, "channel").dropna(subset=["cvr"])
    if len(g) < 2:
        return None
    g = g.sort_values("cvr", ascending=False)
    hi, lo = g.iloc[0], g.iloc[-1]
    top_ctr = g.sort_values("ctr", ascending=False).iloc[0]
    return Insight(
        "Channels", "High-conversion channels",
        f"{hi.channel} converts {pct(hi.cvr)} of clicks, {hi.cvr - lo.cvr:.1f} points above {lo.channel} "
        f"({pct(lo.cvr)}). {top_ctr.channel} wins the click (CTR {pct(top_ctr.ctr, 2)}).",
        f"Send {top_ctr.channel} traffic to the landing pages and offers used in {hi.channel} campaigns, "
        f"and review the {lo.channel} landing experience.",
        g[["channel", "ctr", "cvr", "cpc"]],
    )


def loss_making_channel(c: pd.DataFrame) -> Insight | None:
    g = kpi_summary(c, "channel")
    losers = g[g["roi"] < 0]
    if losers.empty:
        return None
    lose = losers.sort_values("roi").iloc[0]
    eng_rank = int(g["engagement"].rank(ascending=False)[losers.index[0]])
    return Insight(
        "Channels", "Channel losing money",
        f"{lose.channel} spent {money(lose.spend)} and returned {money(lose.revenue)} (ROI {pct(lose.roi, 0)}), "
        f"yet ranks #{eng_rank} of {len(g)} for engagement ({lose.engagement:.1f}/10).",
        f"Treat {lose.channel} as an awareness channel: cap its budget, judge it on reach and engagement, and "
        f"retarget its viewers through higher-converting channels.",
        g[["channel", "spend", "revenue", "roi", "engagement"]],
    )


def seasonality(c: pd.DataFrame) -> Insight | None:
    m = monthly_kpis(c)
    if len(m) < 3:
        return None
    best, worst = m.loc[m["cvr"].idxmax()], m.loc[m["cvr"].idxmin()]
    return Insight(
        "Trends", "Seasonal conversion peak",
        f"Conversion rate peaks in {best.month} at {pct(best.cvr)} and bottoms out in {worst.month} at "
        f"{pct(worst.cvr)}. ROI moves with it: {pct(best.roi, 0)} vs {pct(worst.roi, 0)}.",
        "Book more budget for the peak months and lower bids in the slow months; plan peak campaigns "
        "at least 4 weeks ahead.",
        m[["month", "spend", "cvr", "roi"]],
    )


def engagement_trend(c: pd.DataFrame) -> Insight | None:
    m = monthly_kpis(c)
    if len(m) < 6:
        return None
    recent, prior = m.tail(3), m.iloc[-6:-3]
    r = np.average(recent["engagement"], weights=recent["impressions"])
    p = np.average(prior["engagement"], weights=prior["impressions"])
    change = (r - p) / p * 100
    by_ch = kpi_summary(c[c["month"].isin(recent["month"])], "channel").sort_values("engagement", ascending=False)
    direction = "rose" if change > 0.5 else "fell" if change < -0.5 else "held steady"
    return Insight(
        "Engagement", "Customer engagement trend",
        f"Average engagement {direction} from {p:.2f} to {r:.2f} ({change:+.1f}%) over the last 3 months vs the "
        f"3 before. {by_ch.iloc[0].channel} leads at {by_ch.iloc[0].engagement:.2f}/10.",
        f"Reuse {by_ch.iloc[0].channel}'s content formats on lower-engagement channels and track the score monthly.",
        by_ch[["channel", "engagement", "impressions"]],
    )


def costly_campaigns(c: pd.DataFrame) -> Insight | None:
    d = c[c["conversions"] > 0].copy()
    if d.empty:
        return None
    d["cpa"] = d["spend"] / d["conversions"]
    threshold = 1.5 * d["cpa"].median()
    bad = d[d["cpa"] > threshold]
    share = bad["spend"].sum() / c["spend"].sum() * 100
    worst_ch = bad["channel"].value_counts().idxmax() if len(bad) else "n/a"
    return Insight(
        "Campaigns", "Campaigns that cost too much per customer",
        f"{len(bad):,} campaigns ({len(bad) / len(d) * 100:.0f}%) paid over {money(threshold)} per conversion, "
        f"1.5x the median. They took {share:.0f}% of total spend; {worst_ch} has the most of them.",
        f"Review these campaigns first: pause the worst tenth, and cap bids where CPA exceeds {money(threshold)}.",
        bad.nlargest(20, "cpa")[["campaign_id", "channel", "campaign_type", "spend", "conversions", "cpa"]],
    )


def segment_channel_pairs(c: pd.DataFrame, min_campaigns: int = 50) -> Insight | None:
    g = kpi_summary(c, ["customer_segment", "channel"])
    g = g[g["campaigns"] >= min_campaigns].sort_values("roi", ascending=False)
    if len(g) < 3:
        return None
    t = g.head(3)
    pairs = "; ".join(f"{r.customer_segment} on {r.channel} ({pct(r.roi, 0)})" for r in t.itertuples())
    return Insight(
        "Audience", "Best audience and channel pairs",
        f"The highest-ROI combinations are {pairs}.",
        "Build dedicated campaigns for these pairs instead of running one creative across every segment.",
        g[["customer_segment", "channel", "campaigns", "roi", "cvr"]],
    )


def weak_segment(c: pd.DataFrame) -> Insight | None:
    g = kpi_summary(c, "customer_segment").sort_values("roi")
    if len(g) < 2:
        return None
    w, b = g.iloc[0], g.iloc[-1]
    aov_w = w.revenue / w.conversions if w.conversions else np.nan
    aov_b = b.revenue / b.conversions if b.conversions else np.nan
    return Insight(
        "Audience", "Weakest customer segment",
        f"The {w.customer_segment} segment returns {pct(w.roi, 0)} ROI vs {pct(b.roi, 0)} for {b.customer_segment}. "
        f"Conversion rates are similar ({pct(w.cvr)} vs {pct(b.cvr)}); revenue per conversion is the gap "
        f"({money(aov_w)} vs {money(aov_b)}).",
        f"Raise basket size for {w.customer_segment} (bundles, free-shipping thresholds) before adding spend.",
        g[["customer_segment", "spend", "roi", "cvr"]],
    )


def social_audience(s: pd.DataFrame) -> Insight | None:
    g = social_summary(s, "age")
    if g.empty or len(g) < 2:
        return None
    best = g.sort_values("cpa").iloc[0]
    worst = g.sort_values("cpa").iloc[-1]
    top_ctr = g.sort_values("ctr", ascending=False).iloc[0]
    return Insight(
        "Social media", "Facebook audience by age",
        f"Ages {best.age} buy at the lowest cost ({money(best.cpa)} per approved conversion) vs {money(worst.cpa)} "
        f"for ages {worst.age}. Ages {top_ctr.age} click most (CTR {top_ctr.ctr:.4f}%) but convert less.",
        f"Shift Facebook budget toward ages {best.age}; for ages {top_ctr.age}, test new offers rather than more reach.",
        g[["age", "ads", "spend", "ctr", "cpa", "approval_rate"]],
    )


def web_quality(w: pd.DataFrame) -> Insight | None:
    g = web_summary(w, "channel")
    if g.empty or len(g) < 2:
        return None
    best = g.sort_values("ecom_conversion_rate", ascending=False).iloc[0]
    worst = g.sort_values("bounce_rate", ascending=False).iloc[0]
    return Insight(
        "Website", "Website traffic quality",
        f"{best.channel} visitors convert best on site ({pct(best.ecom_conversion_rate, 2)} of sessions). "
        f"{worst.channel} visitors bounce most ({pct(worst.bounce_rate)}).",
        f"Build a dedicated landing page for {worst.channel} traffic that matches the ad's message.",
        g[["channel", "sessions", "bounce_rate", "ecom_conversion_rate", "revenue_per_session"]],
    )


def campaign_types(c: pd.DataFrame) -> Insight | None:
    g = kpi_summary(c, "campaign_type").sort_values("roi", ascending=False)
    if len(g) < 2:
        return None
    b, w = g.iloc[0], g.iloc[-1]
    return Insight(
        "Campaigns", "Campaign types",
        f"{b.campaign_type} campaigns return {pct(b.roi, 0)} ROI with {pct(b.cvr)} CVR; {w.campaign_type} "
        f"campaigns return {pct(w.roi, 0)} with {pct(w.cvr)} CVR.",
        f"Keep {w.campaign_type} for reach goals only and judge it on CPM, not on conversions.",
        g[["campaign_type", "spend", "ctr", "cvr", "roi"]],
    )


def generate_insights(campaigns: pd.DataFrame, social: pd.DataFrame | None = None,
                      web: pd.DataFrame | None = None) -> list[Insight]:
    rules = [channel_roi, conversion_channels, loss_making_channel, best_campaigns, campaign_types,
             costly_campaigns, segment_channel_pairs, weak_segment, seasonality, engagement_trend]
    out = [r(campaigns) for r in rules] if not campaigns.empty else []
    if social is not None and not social.empty:
        out.append(social_audience(social))
    if web is not None and not web.empty:
        out.append(web_quality(web))
    return [i for i in out if i is not None]
