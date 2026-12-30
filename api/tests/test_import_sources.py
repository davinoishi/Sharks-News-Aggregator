"""The starter list of sources loads as written, settings included."""
import csv
from pathlib import Path

import pytest

from app.scripts.import_sources import import_sources_from_csv, parse_flags

CSV_PATH = Path(__file__).resolve().parents[2] / "initial_sources.csv"


def test_flags_are_yes_or_blank():
    assert parse_flags({"skip_relevance_check": "yes", "description_unreliable": ""}) == {
        "skip_relevance_check": True
    }
    assert parse_flags({}) == {}
    with pytest.raises(ValueError):
        parse_flags({"skip_relevance_check": "no"})


def test_starter_list_imports_with_its_settings(pg_db, monkeypatch):
    from app.models import Source
    from app.scripts import import_sources

    monkeypatch.setattr(import_sources, "SessionLocal", lambda: pg_db)
    monkeypatch.setattr(pg_db, "close", lambda: None)
    rows = list(csv.DictReader(CSV_PATH.open(encoding="utf-8")))

    assert import_sources_from_csv(str(CSV_PATH)) == len(rows)

    saved = {s.name: s for s in pg_db.query(Source)}
    for row in rows:
        source = saved[row["name"]]
        assert source.feed_url == row["feed_url"]
        for flag in ("skip_relevance_check", "description_unreliable"):
            assert source.extra_metadata.get(flag, False) is (row[flag] == "yes")
