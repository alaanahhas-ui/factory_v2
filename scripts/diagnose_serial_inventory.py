#!/usr/bin/env python3
"""Read-only comparison of serialized on-hand quantities with warehouse stock."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path


def diagnose_database(database_path):
    path = Path(database_path).resolve()
    conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA query_only=ON")
        stock = {}
        for row in conn.execute("""
            SELECT ws.company_id, ws.warehouse_id, ws.item_id,
                   COALESCE(ws.quantity,0) AS stock_quantity,
                   i.code AS item_code, i.name AS item_name,
                   w.name AS warehouse_name
            FROM warehouse_stock ws
            JOIN items i ON i.id=ws.item_id AND i.company_id=ws.company_id
            JOIN warehouses w ON w.id=ws.warehouse_id
                               AND w.company_id=ws.company_id
            WHERE COALESCE(i.has_serial,0)=1
        """):
            key = (row["company_id"], row["warehouse_id"], row["item_id"])
            stock[key] = {
                "company_id": row["company_id"],
                "warehouse_id": row["warehouse_id"],
                "warehouse_name": row["warehouse_name"],
                "item_id": row["item_id"],
                "item_code": row["item_code"],
                "item_name": row["item_name"],
                "stock_quantity": float(row["stock_quantity"] or 0),
                "serial_count": 0,
            }

        for row in conn.execute("""
            SELECT s.company_id, s.warehouse_id, s.item_id, COUNT(*) AS serial_count,
                   i.code AS item_code, i.name AS item_name,
                   w.name AS warehouse_name
            FROM item_serials s
            JOIN items i ON i.id=s.item_id AND i.company_id=s.company_id
            LEFT JOIN warehouses w ON w.id=s.warehouse_id
                                  AND w.company_id=s.company_id
            WHERE COALESCE(i.has_serial,0)=1
              AND s.status='in_stock' AND COALESCE(s.is_deleted,0)=0
            GROUP BY s.company_id, s.warehouse_id, s.item_id
        """):
            key = (row["company_id"], row["warehouse_id"], row["item_id"])
            entry = stock.setdefault(key, {
                "company_id": row["company_id"],
                "warehouse_id": row["warehouse_id"],
                "warehouse_name": row["warehouse_name"],
                "item_id": row["item_id"],
                "item_code": row["item_code"],
                "item_name": row["item_name"],
                "stock_quantity": 0.0,
                "serial_count": 0,
            })
            entry["serial_count"] = int(row["serial_count"])

        mismatches = []
        for entry in stock.values():
            difference = entry["stock_quantity"] - entry["serial_count"]
            if abs(difference) > 0.01:
                entry["difference"] = difference
                mismatches.append(entry)
        return mismatches
    finally:
        conn.close()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    default_db = Path(__file__).resolve().parents[1] / "database" / "factory.db"
    parser = argparse.ArgumentParser(
        description="Compare serialized on-hand units with warehouse quantities (read-only)."
    )
    parser.add_argument(
        "--database", type=Path, default=default_db,
        help="Database file to inspect (opened read-only).",
    )
    args = parser.parse_args()
    mismatches = diagnose_database(args.database)
    print(json.dumps({
        "database": str(args.database.resolve()),
        "read_only": True,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }, ensure_ascii=False, indent=2))
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
