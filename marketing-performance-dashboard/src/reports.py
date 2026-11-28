"""Module 5 - report generation (Excel and PDF).

Used by the Reports page (download buttons) and from the command line for automation:

  python -m src.reports --month 2025-12      # one monthly report (PDF + Excel)
  python -m src.reports --all                # every month + a full-period summary
"""
from __future__ import annotations

import argparse
from datetime import date
from io import BytesIO

import pandas as pd
from fpdf import FPDF
from fpdf.fonts import FontFace
from matplotlib.figure import Figure  # drawn without pyplot, so notebooks keep their own plotting backend

from src.config import AXIS, CHANNEL_COLORS, GRID, REPORTS_DIR, TEXT_PRIMARY, TEXT_SECONDARY
from src.insights import generate_insights, money, pct
from src.kpis import kpi_summary, monthly_kpis, overall_kpis, pct_change, social_summary, web_summary


def month_label(month: str | None) -> str:
    return "Full period" if month is None else pd.Period(month).strftime("%B %Y")


def _slice(campaigns: pd.DataFrame, web: pd.DataFrame | None, month: str | None):
    if month is None:
        return campaigns, web
    c = campaigns[campaigns["month"] == month]
    w = web[web["month"] == month] if web is not None else None
    return c, w


def _previous_month(campaigns: pd.DataFrame, month: str | None) -> str | None:
    months = sorted(campaigns["month"].unique())
    if month is None or month not in months or months.index(month) == 0:
        return None
    return months[months.index(month) - 1]


def kpi_table(campaigns: pd.DataFrame, month: str | None) -> pd.DataFrame:
    c, _ = _slice(campaigns, None, month)
    cur = overall_kpis(c)
    prev_m = _previous_month(campaigns, month)
    prev = overall_kpis(campaigns[campaigns["month"] == prev_m]) if prev_m else {}
    rows = [("Spend", "spend", money), ("Revenue", "revenue", money), ("Impressions", "impressions", lambda v: f"{v:,.0f}"),
            ("Clicks", "clicks", lambda v: f"{v:,.0f}"), ("Conversions", "conversions", lambda v: f"{v:,.0f}"),
            ("CTR", "ctr", lambda v: pct(v, 2)), ("Conversion rate", "cvr", lambda v: pct(v, 2)),
            ("CPC", "cpc", money), ("CPA", "cpa", money), ("ROI", "roi", lambda v: pct(v, 1)),
            ("ROAS", "roas", lambda v: f"{v:.2f}x")]
    out = []
    for label, key, fmt in rows:
        v = cur.get(key)
        ch = pct_change(v, prev.get(key)) if prev else float("nan")
        out.append({"KPI": label, "Value": fmt(v) if v is not None else "n/a",
                    "vs previous month": "n/a" if pd.isna(ch) else f"{ch:+.1f}%"})
    out = pd.DataFrame(out)
    return out.drop(columns="vs previous month") if month is None else out


# ---------------- Excel ----------------

def build_excel(campaigns: pd.DataFrame, social: pd.DataFrame, web: pd.DataFrame, month: str | None = None) -> bytes:
    c, w = _slice(campaigns, web, month)
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        kpi_table(campaigns, month).to_excel(xw, sheet_name="Summary", index=False)
        kpi_summary(c, "channel").round(2).to_excel(xw, sheet_name="By channel", index=False)
        kpi_summary(c, "campaign_type").round(2).to_excel(xw, sheet_name="By campaign type", index=False)
        kpi_summary(c, "customer_segment").round(2).to_excel(xw, sheet_name="By segment", index=False)
        if month is None:
            monthly_kpis(c).round(2).to_excel(xw, sheet_name="By month", index=False)
        top = c.assign(roi_pct=c["roi"] * 100).sort_values("revenue", ascending=False).head(100)
        top[["campaign_id", "company", "channel", "campaign_type", "customer_segment", "date", "spend", "impressions",
             "clicks", "conversions", "revenue", "roi_pct"]].to_excel(xw, sheet_name="Top 100 campaigns", index=False)
        if not social.empty:
            social_summary(social, ["campaign", "age"]).round(4).to_excel(xw, sheet_name="Facebook ads", index=False)
        if w is not None and not w.empty:
            web_summary(w, "channel").round(2).to_excel(xw, sheet_name="Website", index=False)
        pd.DataFrame([(i.category, i.title, i.finding, i.recommendation) for i in generate_insights(c, social, w)],
                     columns=["Category", "Insight", "Finding", "Recommendation"]).to_excel(xw, sheet_name="Insights", index=False)
        for ws in xw.book.worksheets:  # readable column widths
            for col in ws.columns:
                width = max(len(str(cell.value or "")) for cell in col[:50])
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
    return buf.getvalue()


# ---------------- charts for the PDF (matplotlib, so no browser engine is needed) ----------------

def _style(ax, title: str, grid_axis: str = "x") -> None:
    ax.set_title(title, loc="left", fontsize=10, color=TEXT_PRIMARY, fontweight="bold")
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=TEXT_SECONDARY, labelsize=8, length=0)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _png(fig) -> BytesIO:
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight")
    buf.seek(0)
    return buf


def chart_roi_by_channel(c: pd.DataFrame) -> BytesIO:
    g = kpi_summary(c, "channel").sort_values("roi")
    fig = Figure(figsize=(6.2, 2.6))
    ax = fig.subplots()
    ax.barh(g["channel"], g["roi"], color=[CHANNEL_COLORS.get(ch, "#666") for ch in g["channel"]], height=0.6)
    ax.axvline(0, color=AXIS, linewidth=1)
    for y, v in enumerate(g["roi"]):
        ax.text(max(v, 0) + 4, y, f"{v:.0f}%", va="center", ha="left", fontsize=8, color=TEXT_PRIMARY)
    _style(ax, "ROI by channel (%)")
    return _png(fig)


def chart_monthly(c: pd.DataFrame) -> BytesIO:
    m = monthly_kpis(c)
    fig = Figure(figsize=(6.2, 2.4))
    ax = fig.subplots()
    ax.plot(pd.PeriodIndex(m["month"], freq="M").strftime("%b"), m["cvr"], color=CHANNEL_COLORS["Email"], linewidth=2,
            marker="o", markersize=4)
    _style(ax, "Conversion rate by month (%)", grid_axis="y")
    return _png(fig)


def chart_channel_spend(c: pd.DataFrame) -> BytesIO:
    g = kpi_summary(c, "channel").sort_values("spend")
    fig = Figure(figsize=(6.2, 2.4))
    ax = fig.subplots()
    ax.barh(g["channel"], g["spend"] / 1e3, color=[CHANNEL_COLORS.get(ch, "#666") for ch in g["channel"]], height=0.6)
    _style(ax, "Spend by channel ($ thousands)")
    return _png(fig)


# ---------------- PDF ----------------

def _latin1(text: str) -> str:
    return str(text).replace("—", "-").replace("–", "-").replace("→", "->").encode(
        "latin-1", "replace").decode("latin-1")


class ReportPDF(FPDF):
    def __init__(self, title: str):
        super().__init__(format="A4")
        self.report_title = title
        self.set_auto_page_break(True, margin=15)
        self.set_margins(15, 15, 15)

    def header(self):
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(102, 102, 102)
        self.cell(0, 6, _latin1(self.report_title), new_x="LMARGIN", new_y="NEXT")
        self.ln(2)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(102, 102, 102)
        self.cell(0, 6, f"Marketing Performance Dashboard  |  page {self.page_no()}", align="R")

    def h1(self, text):
        self.set_font("Helvetica", "B", 18)
        self.set_text_color(25, 25, 25)
        self.multi_cell(0, 9, _latin1(text), new_x="LMARGIN", new_y="NEXT")

    def h2(self, text):
        self.ln(3)
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(25, 25, 25)
        self.multi_cell(0, 7, _latin1(text), new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def body(self, text, size=10, color=(25, 25, 25), bold=False):
        self.set_font("Helvetica", "B" if bold else "", size)
        self.set_text_color(*color)
        self.multi_cell(0, 5, _latin1(text), new_x="LMARGIN", new_y="NEXT")

    def df_table(self, df: pd.DataFrame, widths=None):
        self.set_font("Helvetica", "", 8.5)
        self.set_text_color(25, 25, 25)
        head = FontFace(emphasis="BOLD", fill_color=(239, 239, 239))
        with self.table(col_widths=widths, headings_style=head, line_height=5.5, text_align="LEFT",
                        borders_layout="HORIZONTAL_LINES") as t:
            t.row([_latin1(c) for c in df.columns])
            for r in df.itertuples(index=False):
                t.row([_latin1(v) for v in r])
        self.ln(2)


def build_pdf(campaigns: pd.DataFrame, social: pd.DataFrame, web: pd.DataFrame, month: str | None = None,
              data_note: str = "") -> bytes:
    c, w = _slice(campaigns, web, month)
    label = month_label(month)
    pdf = ReportPDF(f"Marketing report - {label}")
    pdf.add_page()
    pdf.h1(f"Marketing Performance Report: {label}")
    period = f"{c['date'].min():%d %b %Y} to {c['date'].max():%d %b %Y}" if not c.empty else "no data"
    pdf.body(f"Period: {period}  |  Campaigns: {len(c):,}  |  Generated {date.today():%d %b %Y}", 9, (102, 102, 102))
    if data_note:
        pdf.body(data_note, 8.5, (102, 102, 102))

    if c.empty:
        pdf.body("No campaigns in this period.")
        return bytes(pdf.output())

    k = overall_kpis(c)
    pdf.h2("Summary")
    pdf.body(f"{len(c):,} campaigns spent {money(k['spend'])} and generated {money(k['revenue'])} in revenue, an ROI of "
             f"{pct(k['roi'])}. {k['impressions']:,.0f} impressions led to {k['clicks']:,.0f} clicks (CTR {pct(k['ctr'], 2)}) "
             f"and {k['conversions']:,.0f} conversions (CVR {pct(k['cvr'], 2)}) at {money(k['cpa'])} each.")
    pdf.h2("Key metrics")
    kt = kpi_table(campaigns, month)
    pdf.df_table(kt, widths=(45, 45, 45)[: kt.shape[1]])

    pdf.h2("Channel performance")
    ch = kpi_summary(c, "channel").sort_values("roi", ascending=False)
    pdf.df_table(pd.DataFrame({
        "Channel": ch["channel"], "Spend": ch["spend"].map(money), "CTR": ch["ctr"].map(lambda v: pct(v, 2)),
        "CVR": ch["cvr"].map(lambda v: pct(v, 2)), "CPA": ch["cpa"].map(money), "ROI": ch["roi"].map(pct)}))
    pdf.image(chart_roi_by_channel(c), w=170)
    if month is None:
        pdf.image(chart_monthly(c), w=170)
    else:
        pdf.image(chart_channel_spend(c), w=170)

    pdf.add_page()
    pdf.h2("Top 10 campaigns by revenue")
    top = c.sort_values("revenue", ascending=False).head(10)
    pdf.df_table(pd.DataFrame({
        "ID": top["campaign_id"], "Channel": top["channel"], "Type": top["campaign_type"],
        "Segment": top["customer_segment"], "Spend": top["spend"].map(money), "Revenue": top["revenue"].map(money),
        "ROI": (top["roi"] * 100).map(lambda v: pct(v, 0))}), widths=(14, 26, 24, 38, 22, 24, 18))

    pdf.h2("Insights and recommendations")
    for i, ins in enumerate(generate_insights(c, social, w), 1):
        pdf.body(f"{i}. {ins.title}", 10, bold=True)
        pdf.body(ins.finding, 9.5)
        pdf.body(f"Recommendation: {ins.recommendation}", 9.5, (0, 108, 16))
        pdf.ln(2)
    return bytes(pdf.output())


def data_note_from_metadata(meta: pd.DataFrame) -> str:
    src = meta[meta["key"].str.startswith("source:")]
    if (src["value"].str.startswith("Synthetic")).any():
        return "Data note: some or all source data is synthetic, generated in the Kaggle dataset schemas for this project."
    return ""


def main() -> None:
    from src.database import load_table
    p = argparse.ArgumentParser(description="Generate marketing reports into reports/")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--month", help="YYYY-MM")
    g.add_argument("--all", action="store_true", help="every month + full-period summary")
    a = p.parse_args()
    c, s, w = load_table("campaigns"), load_table("social_ads"), load_table("web_traffic")
    note = data_note_from_metadata(load_table("metadata"))
    REPORTS_DIR.mkdir(exist_ok=True)
    months = sorted(c["month"].unique()) + [None] if a.all else [a.month]
    for m in months:
        tag = m or "full_period"
        (REPORTS_DIR / f"marketing_report_{tag}.pdf").write_bytes(build_pdf(c, s, w, m, note))
        (REPORTS_DIR / f"marketing_report_{tag}.xlsx").write_bytes(build_excel(c, s, w, m))
        print(f"wrote reports/marketing_report_{tag}.pdf and .xlsx")


if __name__ == "__main__":
    main()
