"""Smoke tests: every Streamlit page runs without an exception, including awkward filter choices."""
import datetime as dt
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
PAGES = ["app.py"] + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "views").glob("*.py"))


def run(page: str) -> AppTest:
    return AppTest.from_file(str(ROOT / page), default_timeout=120).run()


@pytest.mark.parametrize("page", PAGES)
def test_page_runs(page):
    at = run(page)
    assert not at.exception, [e.value for e in at.exception]


def test_empty_filter_shows_message_not_error():
    at = run("app.py")
    at.multiselect(key="f_channels").set_value([]).run()
    assert not at.exception
    assert any("No campaigns match" in i.value for i in at.info)


@pytest.mark.parametrize("page", PAGES)
def test_single_channel_short_window(page):
    at = run(page)
    at.multiselect(key="f_channels").set_value(["YouTube"])
    at.date_input(key="f_dates").set_value((dt.date(2025, 12, 1), dt.date(2025, 12, 7))).run()
    assert not at.exception, [e.value for e in at.exception]


def test_report_files_build():
    at = run("views/reports.py")
    next(b for b in at.button if b.label == "Prepare report files").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["report_files"][1][:4] == b"%PDF"
