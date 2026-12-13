#!/usr/bin/env python3
"""Add an explicit production-receipt link to item_serials."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path


def _columns(conn, table):
    return {row["name"] for row in conn.execute(f'PRAGMA table_info("{table}")')}


def migrate_database(database_path, apply=False, backup_path=None):
    path = Path(database_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Database not found: {path}")

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        tables = {
            row["name"] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")
        }
        required_tables = {"item_serials", "production_finish_receipts"}
        missing_tables = required_tables - tables
        if missing_tables:
            raise RuntimeError(
                f"Required tables are missing: {sorted(missing_tables)}")
        if "production_receipt_id" in _columns(conn, "item_serials"):
            return {"changed": False, "reason": "already_applied"}
        if not apply:
            return {
                "changed": False,
                "would_add": "item_serials.production_receipt_id",
            }
        if not backup_path:
            raise ValueError("--backup is required when applying the migration")

        backup = Path(backup_path).resolve()
        if backup == path or backup.exists():
            raise ValueError("Backup path must be new and different from the database")
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup_conn = sqlite3.connect(backup)
        try:
            conn.backup(backup_conn)
        finally:
            backup_conn.close()

        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""
            ALTER TABLE item_serials
            ADD COLUMN production_receipt_id INTEGER
                REFERENCES production_finish_receipts(id) ON DELETE SET NULL
        """)
        conn.commit()
        if "production_receipt_id" not in _columns(conn, "item_serials"):
            raise RuntimeError("Migration verification failed")
        return {
            "changed": True,
            "column": "item_serials.production_receipt_id",
            "backup": str(backup),
        }
    except Exception:
        if apply:
            conn.rollback()
        raise
    finally:
        conn.close()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    default_db = Path(__file__).resolve().parents[1] / "database" / "factory.db"
    parser = argparse.ArgumentParser(
        description="Add production receipt linkage to serial records."
    )
    parser.add_argument("--database", type=Path, default=default_db)
    parser.add_argument("--apply", action="store_true",
                        help="Apply the migration; dry-run is the default.")
    parser.add_argument("--backup", type=Path,
                        help="Required new backup path when --apply is used.")
    args = parser.parse_args()
    result = migrate_database(args.database, args.apply, args.backup)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
