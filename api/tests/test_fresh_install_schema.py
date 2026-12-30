"""A fresh install must have every column the models use.

Compose builds a new database from infra/postgres/init, then runs Alembic. The
Alembic baseline skips tables that already exist, so a model column missing from
both the SQL and the later revisions is simply absent, and only on a rebuild.
"""
import re
from pathlib import Path

import app.models  # noqa: F401  (registers the tables)
from app.core.database import Base

REPO = Path(__file__).resolve().parents[2]


def _sql_columns():
    """{table: column names} from the bootstrap SQL and the Alembic revisions."""
    sql = "\n".join(p.read_text() for p in sorted((REPO / "infra/postgres/init").glob("*.sql")))
    columns = {
        table: set(re.findall(r"^\s+(\w+)\s", body, re.M))
        for table, body in re.findall(r"CREATE TABLE (\w+) \((.*?)^\);", sql, re.M | re.S)
    }
    revisions = "\n".join(p.read_text() for p in (REPO / "api/alembic/versions").glob("*.py"))
    added = re.findall(r"ALTER TABLE (\w+) ADD COLUMN (?:IF NOT EXISTS )?(\w+)", sql + revisions)
    added += re.findall(r"add_column\(\s*[\"'](\w+)[\"'],\s*sa\.Column\(\s*[\"'](\w+)[\"']", revisions)
    for table, column in added:
        if table in columns:
            columns[table].add(column)
    return columns


def test_bootstrap_sql_has_every_model_column():
    in_sql = _sql_columns()
    assert "clusters" in in_sql  # the parser found the tables

    # A table absent from the SQL is created whole by the Alembic baseline.
    missing = [
        f"{table.name}.{column.name}"
        for table in Base.metadata.sorted_tables
        if table.name in in_sql
        for column in table.columns
        if column.name not in in_sql[table.name]
    ]
    assert missing == []
