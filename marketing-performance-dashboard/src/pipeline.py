"""End-to-end data pipeline: raw CSVs -> cleaned tables -> data/marketing.db.

Run:  python -m src.pipeline
If the raw files are missing, they are generated first.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

import pandas as pd

from src import generate_data
from src.clean import clean_campaigns, clean_social_ads, clean_web_traffic
from src.config import CAMPAIGNS_FILE, DB_PATH, RAW_DIR, SOCIAL_ADS_FILE, WEB_TRAFFIC_FILE
from src.database import write_tables

MANIFEST = RAW_DIR / "_generated_manifest.json"


def _md5(path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def _source_labels() -> dict[str, str]:
    """Label each raw file as generated or imported, so the app can say which data it shows."""
    known = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    return {f.name: ("Synthetic (src/generate_data.py)" if known.get(f.name) == _md5(f) else "Imported file")
            for f in (CAMPAIGNS_FILE, SOCIAL_ADS_FILE, WEB_TRAFFIC_FILE)}


def ensure_raw_data() -> None:
    missing = [f for f in (CAMPAIGNS_FILE, SOCIAL_ADS_FILE, WEB_TRAFFIC_FILE) if not f.exists()]
    if missing:
        print("Raw files missing, generating:", ", ".join(f.name for f in missing))
        generate_data.main()
        MANIFEST.write_text(json.dumps({f.name: _md5(f) for f in (CAMPAIGNS_FILE, SOCIAL_ADS_FILE, WEB_TRAFFIC_FILE)},
                                       indent=2))


def run() -> pd.DataFrame:
    ensure_raw_data()
    campaigns, log_c = clean_campaigns(pd.read_csv(CAMPAIGNS_FILE))
    social, log_s = clean_social_ads(pd.read_csv(SOCIAL_ADS_FILE))
    web, log_w = clean_web_traffic(pd.read_csv(WEB_TRAFFIC_FILE))
    log = pd.DataFrame(log_c + log_s + log_w)

    sources = _source_labels()
    meta = pd.DataFrame([
        {"key": "built_at", "value": datetime.now().isoformat(timespec="seconds")},
        {"key": "period_start", "value": campaigns["date"].min().strftime("%Y-%m-%d")},
        {"key": "period_end", "value": campaigns["date"].max().strftime("%Y-%m-%d")},
        *({"key": f"source:{k}", "value": v} for k, v in sources.items()),
    ])
    write_tables({"campaigns": campaigns, "social_ads": social, "web_traffic": web,
                  "cleaning_log": log, "metadata": meta})

    pd.set_option("display.width", 200, "display.max_colwidth", 90)
    print(log[["table", "step", "rows_before", "rows_after", "rows_changed"]].to_string(index=False))
    print(f"\nWrote {DB_PATH.name}: campaigns={len(campaigns):,}, social_ads={len(social):,}, web_traffic={len(web):,}")
    return log


if __name__ == "__main__":
    run()
