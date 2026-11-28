"""SQLite storage: the cleaned tables live in data/marketing.db."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

from src.config import DB_PATH

DATE_COLUMNS = {"campaigns": ["date"], "web_traffic": ["date"]}
BOOL_COLUMNS = {"campaigns": ["roi_outlier"], "social_ads": ["conversion_without_click"]}


def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    return sqlite3.connect(db_path)


def write_tables(tables: dict[str, pd.DataFrame], db_path: Path = DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(db_path)) as conn:
        for name, df in tables.items():
            out = df.copy()
            for col in DATE_COLUMNS.get(name, []):
                if col in out:
                    out[col] = out[col].dt.strftime("%Y-%m-%d")
            out.to_sql(name, conn, if_exists="replace", index=False)
        conn.execute("CREATE INDEX IF NOT EXISTS ix_campaigns_date ON campaigns(date)")
        conn.execute("CREATE INDEX IF NOT EXISTS ix_campaigns_channel ON campaigns(channel)")
        conn.commit()


def load_table(name: str, db_path: Path = DB_PATH) -> pd.DataFrame:
    with closing(connect(db_path)) as conn:
        df = pd.read_sql_query(f"SELECT * FROM {name}", conn)  # name comes from code, never user input
    for col in DATE_COLUMNS.get(name, []):
        df[col] = pd.to_datetime(df[col])
    for col in BOOL_COLUMNS.get(name, []):
        if col in df:
            df[col] = df[col].astype(bool)
    return df


def query(sql: str, params: dict | tuple = (), db_path: Path = DB_PATH) -> pd.DataFrame:
    """Run a parameterised SQL query, e.g. query('SELECT * FROM campaigns WHERE channel = :c', {'c': 'Email'})."""
    with closing(connect(db_path)) as conn:
        return pd.read_sql_query(sql, conn, params=params)


CHANNEL_SUMMARY_SQL = """
SELECT channel,
       COUNT(*)                                          AS campaigns,
       ROUND(SUM(spend), 2)                              AS spend,
       SUM(impressions)                                  AS impressions,
       SUM(clicks)                                       AS clicks,
       SUM(conversions)                                  AS conversions,
       ROUND(SUM(clicks) * 100.0 / SUM(impressions), 2)  AS ctr_pct,
       ROUND(SUM(conversions) * 100.0 / SUM(clicks), 2)  AS cvr_pct,
       ROUND(SUM(spend) / NULLIF(SUM(conversions), 0), 2) AS cpa,
       ROUND((SUM(revenue) - SUM(spend)) * 100.0 / SUM(spend), 1) AS roi_pct
FROM campaigns
WHERE date BETWEEN :start AND :end
GROUP BY channel
ORDER BY roi_pct DESC
"""
