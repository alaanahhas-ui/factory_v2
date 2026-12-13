#!/usr/bin/env python3
"""Read-only SQLite foreign-key diagnostic; never modifies or repairs data."""

import argparse
import json
import sqlite3
from pathlib import Path


def _quoted(identifier):
    return '"' + identifier.replace('"', '""') + '"'


def diagnose_database(database_path):
    path = Path(database_path).resolve()
    uri = path.as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA query_only=ON")
        violations = []
        for table, rowid, parent, foreign_key_id in conn.execute(
            "PRAGMA foreign_key_check"
        ):
            table_sql = _quoted(table)
            foreign_keys = conn.execute(
                f"PRAGMA foreign_key_list({table_sql})"
            ).fetchall()
            foreign_key = next(
                (row for row in foreign_keys if row["id"] == foreign_key_id),
                None,
            )
            row = None
            if rowid is not None:
                row = conn.execute(
                    f"SELECT * FROM {table_sql} WHERE rowid=?",
                    (rowid,),
                ).fetchone()
            violations.append({
                "table": table,
                "rowid": rowid,
                "parent_table": parent,
                "foreign_key_id": foreign_key_id,
                "child_column": foreign_key["from"] if foreign_key else None,
                "parent_column": foreign_key["to"] if foreign_key else None,
                "record": dict(row) if row else None,
                "recommendation": (
                    "Review the referenced key and restore/link the intended parent "
                    "record; do not delete or rewrite this row automatically."
                ),
            })
        return violations
    finally:
        conn.close()


def main():
    default_db = Path(__file__).resolve().parents[1] / "database" / "factory.db"
    parser = argparse.ArgumentParser(
        description="Report SQLite foreign-key violations without changing the database."
    )
    parser.add_argument(
        "--database", type=Path, default=default_db,
        help="Database file to inspect (opened read-only).",
    )
    args = parser.parse_args()
    violations = diagnose_database(args.database)
    print(json.dumps({
        "database": str(args.database.resolve()),
        "read_only": True,
        "violation_count": len(violations),
        "violations": violations,
    }, ensure_ascii=False, indent=2))
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
