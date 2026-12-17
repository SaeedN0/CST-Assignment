#!/usr/bin/env python3
"""Generate the ERD (Mermaid) and the data dictionary from docs/design/schema.sql.

The schema is the single source; the diagrams and the dictionary are never edited by hand,
so they cannot drift from it. Output:
  docs/design/erd/0-overview.mmd ... 5-records.mmd   (render to SVG with tools/design/render.js)
  docs/design/data-dictionary.md

Usage: python3 tools/design/erd.py
"""
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "docs" / "design" / "schema.sql"
OUT = ROOT / "docs" / "design"

GROUPS = {
    "1-identity": ("الهوية والأدوار والجهات", ["users", "user_roles", "beneficiary_profiles", "teams", "staff_leaves",
                                             "otp_codes", "providers", "provider_api_keys"]),
    "2-configuration": ("الإعدادات والقواعد", ["categories", "category_keywords", "sla_policies", "holidays"]),
    "3-complaint": ("الشكوى ومسارها", ["complaints", "sla_clocks", "requests", "request_questions", "inbox_items",
                                      "referral_responses", "evaluations", "classification_suggestions"]),
    "4-decision": ("الدراسة والقرار والتنفيذ", ["results", "committee_divisions", "committee_sessions", "agenda_items",
                                              "decisions", "decision_actions", "evidence", "escalations", "surveys"]),
    "5-records": ("المستندات والسجل والأحداث والتكامل", ["attachments", "messages", "audit_log", "domain_events",
                                                       "event_deliveries", "notifications", "integration_log",
                                                       "mock_provider_tickets"]),
}


def load():
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    con = sqlite3.connect(":memory:")
    con.executescript(sql)
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]
    info = {}
    for t in tables:
        cols = [dict(cid=r[0], name=r[1], type=r[2] or "TEXT", notnull=r[3], default=r[4], pk=r[5])
                for r in con.execute(f"PRAGMA table_info({t})")]
        fks = [dict(col=r[3], ref=r[2], ref_col=r[4]) for r in con.execute(f"PRAGMA foreign_key_list({t})")]
        uniques = set()
        for idx in con.execute(f"PRAGMA index_list({t})"):
            if idx[2]:  # unique
                icols = [r[2] for r in con.execute(f"PRAGMA index_info({idx[1]})")]
                if len(icols) == 1:
                    uniques.add(icols[0])
        info[t] = dict(cols=cols, fks=fks, uniques=uniques, comment=table_comment(sql, t),
                       col_comments=column_comments(sql, t), checks=column_checks(sql, t))
    return info


def table_block(sql, table):
    m = re.search(rf"CREATE TABLE {table} \((.*?)\n\);[^\n]*", sql, re.S)
    return m.group(0) if m else ""


def table_comment(sql, table):
    m = re.search(rf"CREATE TABLE {table} \([ \t]*--[ \t]*(.+)", sql)
    if m:
        return m.group(1).strip()
    # comment block right above the CREATE TABLE
    pre = sql[:sql.find(f"CREATE TABLE {table} (")].rstrip().splitlines()
    lines = []
    for line in reversed(pre):
        if line.startswith("-- ") and not line.startswith("-- ---"):
            lines.insert(0, line[3:].strip())
        else:
            break
    return " ".join(lines)


def column_comments(sql, table):
    out = {}
    for line in table_block(sql, table).splitlines()[1:]:
        m = re.match(r"\s+([a-z_]+)\s+[A-Z]+.*?--\s*(.+)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def column_checks(sql, table):
    out = {}
    block = table_block(sql, table)
    for m in re.finditer(r"^\s+([a-z_]+)\b[^,]*?CHECK \(\1 IN \((.*?)\)\)", block, re.S | re.M):
        out[m.group(1)] = re.findall(r"'([^']+)'", m.group(2))
    for m in re.finditer(r"^\s+([a-z_]+)\b[^,\n]*?CHECK \(\1 (BETWEEN [^)]+|[<>]=? \d+)\)", block, re.M):
        out.setdefault(m.group(1), m.group(2))
    return out


def mermaid(info, tables, with_attrs=True, title=None):
    lines = ["erDiagram"]
    shown = set(tables)
    if with_attrs:
        for t in tables:
            lines.append(f"    {t} {{")
            fk_cols = {f["col"] for f in info[t]["fks"]}
            for c in info[t]["cols"]:
                keys = []
                if c["pk"]:
                    keys.append("PK")
                if c["name"] in fk_cols:
                    keys.append("FK")
                if c["name"] in info[t]["uniques"] and not c["pk"]:
                    keys.append("UK")
                typ = re.sub(r"[^A-Za-z]", "", c["type"]) or "TEXT"
                lines.append(f"        {typ.lower()} {c['name']}{' ' + ','.join(keys) if keys else ''}")
            lines.append("    }")
    rels = []
    for t in info:
        for f in info[t]["fks"]:
            if t in shown or f["ref"] in shown:
                if not with_attrs or (t in shown or f["ref"] in shown):
                    rels.append((f["ref"], t, f["col"]))
    for ref, t, col in rels:
        lines.append(f'    {ref} ||--o{{ {t} : "{col}"')
    return "\n".join(lines) + "\n"


def dictionary(info):
    out = ["# قاموس البيانات (Data Dictionary)", "",
           "> **مولّد آلياً** من [`schema.sql`](schema.sql) بـ `python3 tools/design/erd.py`. لا يُعدّل يدوياً: عدّل المخطط ثم أعد التوليد.",
           f"> {len(info)} جدولاً. الشرح والقرارات في [06-database.md](../06-database.md).", ""]
    for gid, (label, tables) in GROUPS.items():
        out += [f"## {gid[0]}. {label}", ""]
        for t in tables:
            d = info[t]
            out += [f"### `{t}`", ""]
            if d["comment"]:
                out += [d["comment"], ""]
            out += ["| العمود | النوع | إلزامي | مفتاح | القيم أو القيد | ملاحظة |", "|---|---|---|---|---|---|"]
            fk = {f["col"]: f"→ `{f['ref']}`" for f in d["fks"]}
            for c in d["cols"]:
                key = "PK" if c["pk"] else fk.get(c["name"], "UK" if c["name"] in d["uniques"] else "")
                chk = d["checks"].get(c["name"])
                chk = ", ".join(f"`{v}`" for v in chk) if isinstance(chk, list) else (f"`{chk}`" if chk else "")
                if c["default"] is not None and not chk:
                    chk = f"افتراضي `{c['default']}`"
                note = d["col_comments"].get(c["name"], "").replace("|", "/")
                out.append(f"| `{c['name']}` | {c['type']} | {'✓' if c['notnull'] or c['pk'] else ''} | {key} | {chk} | {note} |")
            out.append("")
    return "\n".join(out)


def main():
    info = load()
    grouped = [t for _, ts in GROUPS.values() for t in ts]
    missing = set(info) - set(grouped)
    assert not missing, f"tables not assigned to a group: {missing}"
    (OUT / "erd").mkdir(parents=True, exist_ok=True)
    (OUT / "erd" / "0-overview.mmd").write_text(mermaid(info, list(info), with_attrs=False), encoding="utf-8")
    for gid, (_, tables) in GROUPS.items():
        (OUT / "erd" / f"{gid}.mmd").write_text(mermaid(info, tables), encoding="utf-8")
    (OUT / "data-dictionary.md").write_text(dictionary(info), encoding="utf-8")
    n_cols = sum(len(d["cols"]) for d in info.values())
    n_fk = sum(len(d["fks"]) for d in info.values())
    print(f"{len(info)} tables, {n_cols} columns, {n_fk} foreign keys -> docs/design/erd/*.mmd, data-dictionary.md")


if __name__ == "__main__":
    main()
