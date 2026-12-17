"""SQLAlchemy models match docs/design/schema.sql (the database reference, CLAUDE.md): same tables, same columns."""
import re
from pathlib import Path

from app.extensions import db
import app.models  # noqa: F401  (registers the models)

DDL = (Path(__file__).resolve().parents[2] / "docs" / "design" / "schema.sql").read_text(encoding="utf-8")


def ddl_tables() -> dict[str, set[str]]:
    out = {}
    for name, body in re.findall(r"CREATE TABLE (\w+)\s*\((.*?)\n\);", DDL, re.S):
        cols = set()
        for line in body.splitlines():
            m = re.match(r"\s+(\w+)\s+(INTEGER|TEXT|REAL|NUMERIC|BOOLEAN|DATE|DATETIME|BLOB|JSON)\b", line)
            if m and m.group(1).upper() not in ("PRIMARY", "UNIQUE", "CHECK", "FOREIGN", "CONSTRAINT"):
                cols.add(m.group(1))
        out[name] = cols
    return out


def test_every_ddl_table_has_a_model_and_back():
    tables = ddl_tables()
    models = set(db.metadata.tables)
    assert len(tables) >= 30
    assert tables.keys() == models, (tables.keys() - models, models - tables.keys())


def test_columns_match():
    for name, cols in ddl_tables().items():
        mcols = {c.name for c in db.metadata.tables[name].columns}
        assert cols == mcols, (name, cols - mcols, mcols - cols)
