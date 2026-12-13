#!/usr/bin/env python3
"""Dry-run-first, backup-protected setup and opening valuation for FIFO layers."""

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path


_REQUIRED_LAYER_COLUMNS = {
    "id", "company_id", "item_id", "stock_move_id", "quantity", "unit_cost",
    "value", "remaining_qty", "remaining_value", "description", "created_at",
}


def _quoted(identifier):
    return '"' + identifier.replace('"', '""') + '"'


def _table_columns(conn, table):
    return {
        row["name"] for row in conn.execute(
            f"PRAGMA table_info({_quoted(table)})"
        )
    }


def _preflight(conn):
    tables = {
        row["name"] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    if not {"items", "warehouse_stock"}.issubset(tables):
        raise ValueError("Database must contain items and warehouse_stock tables")

    required_item_columns = {"id", "company_id", "cost"}
    required_stock_columns = {"company_id", "warehouse_id", "item_id", "quantity"}
    missing_items = required_item_columns - _table_columns(conn, "items")
    missing_stock = required_stock_columns - _table_columns(conn, "warehouse_stock")
    if missing_items or missing_stock:
        raise ValueError(
            f"Unsupported schema: items missing {sorted(missing_items)}, "
            f"warehouse_stock missing {sorted(missing_stock)}"
        )

    layer_exists = "stock_valuation_layer" in tables
    layer_columns = (
        _table_columns(conn, "stock_valuation_layer") if layer_exists else set()
    )
    missing_layer_columns = _REQUIRED_LAYER_COLUMNS - layer_columns
    if layer_exists and missing_layer_columns:
        raise ValueError(
            "Existing stock_valuation_layer table is incompatible; "
            f"missing columns: {sorted(missing_layer_columns)}"
        )

    if layer_exists:
        existing = {
            (row["company_id"], row["item_id"]): row["remaining_qty"]
            for row in conn.execute("""
                SELECT company_id, item_id, SUM(remaining_qty) AS remaining_qty
                FROM stock_valuation_layer
                GROUP BY company_id, item_id
            """)
        }
    else:
        existing = {}

    orphan_stock = [
        {
            "company_id": row["company_id"],
            "item_id": row["item_id"],
            "on_hand": float(row["on_hand"] or 0),
        }
        for row in conn.execute("""
            SELECT ws.company_id, ws.item_id, SUM(ws.quantity) AS on_hand
            FROM warehouse_stock ws
            LEFT JOIN items i ON i.id=ws.item_id AND i.company_id=ws.company_id
            WHERE i.id IS NULL
            GROUP BY ws.company_id, ws.item_id
            HAVING SUM(ws.quantity) > 0.000001
        """)
    ]
    negative_stock = [
        {
            "company_id": row["company_id"],
            "item_id": row["item_id"],
            "on_hand": float(row["on_hand"] or 0),
        }
        for row in conn.execute("""
            SELECT ws.company_id, ws.item_id, SUM(ws.quantity) AS on_hand
            FROM warehouse_stock ws
            GROUP BY ws.company_id, ws.item_id
            HAVING SUM(ws.quantity) < -0.000001
            ORDER BY ws.company_id, ws.item_id
        """)
    ]

    items = []
    for row in conn.execute("""
        SELECT ws.company_id, ws.item_id, SUM(ws.quantity) AS on_hand,
               i.cost AS unit_cost
        FROM warehouse_stock ws
        JOIN items i ON i.id=ws.item_id AND i.company_id=ws.company_id
        GROUP BY ws.company_id, ws.item_id
        HAVING SUM(ws.quantity) > 0.000001
        ORDER BY ws.company_id, ws.item_id
    """):
        on_hand = float(row["on_hand"] or 0)
        remaining = float(existing.get((row["company_id"], row["item_id"]), 0) or 0)
        gap = max(on_hand - remaining, 0.0)
        overvalued = max(remaining - on_hand, 0.0)
        if gap > 0.000001 or overvalued > 0.000001:
            items.append({
                "company_id": row["company_id"],
                "item_id": row["item_id"],
                "on_hand": on_hand,
                "layer_remaining": remaining,
                "missing_quantity": gap,
                "excess_layer_quantity": overvalued,
                "unit_cost": float(row["unit_cost"] or 0),
            })

    return {
        "layer_table_exists": layer_exists,
        "planned_opening_layers": sum(
            row["missing_quantity"] > 0.000001 for row in items
        ),
        "unpriced_items": [
            row for row in items
            if row["missing_quantity"] > 0.000001 and row["unit_cost"] <= 0
        ],
        "excess_layer_items": [
            row for row in items if row["excess_layer_quantity"] > 0.000001
        ],
        "orphan_stock_items": orphan_stock,
        "negative_stock_items": negative_stock,
        "items": items,
    }


def _backup_database(database_path):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = database_path.with_name(
        f"{database_path.name}.pre_fifo_{stamp}.bak"
    )
    source = sqlite3.connect(str(database_path))
    backup = sqlite3.connect(str(backup_path))
    try:
        source.backup(backup)
    finally:
        backup.close()
        source.close()
    return backup_path


def migrate_database(database_path, apply=False, allow_zero_cost=False):
    database_path = Path(database_path).resolve()
    if not database_path.is_file():
        raise FileNotFoundError(f"Database does not exist: {database_path}")

    def validate_report(report, applying=False):
        if report["excess_layer_items"]:
            raise ValueError(
                "Existing valuation layers exceed on-hand quantities; reconcile "
                "these items before applying the FIFO opening migration."
            )
        if report["orphan_stock_items"]:
            raise ValueError(
                "Positive warehouse stock references missing or cross-company items; "
                "resolve these records before applying the FIFO opening migration."
            )
        if applying and report["negative_stock_items"]:
            raise ValueError(
                "Negative warehouse stock balances prevent a safe FIFO opening "
                "migration; reconcile them before applying."
            )
        if report["unpriced_items"] and not allow_zero_cost:
            raise ValueError(
                "Some positive stock has no positive items.cost. Set and verify "
                "opening costs, or explicitly pass --allow-zero-cost."
            )

    if not apply:
        uri = database_path.as_uri() + "?mode=ro"
        read_conn = sqlite3.connect(uri, uri=True)
        read_conn.row_factory = sqlite3.Row
        try:
            report = _preflight(read_conn)
        finally:
            read_conn.close()
        report["database"] = str(database_path)
        report["dry_run"] = True
        report["opening_cost_source"] = "items.cost"
        report["backup"] = None
        validate_report(report, applying=False)
        return report

    conn = sqlite3.connect(str(database_path))
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("BEGIN IMMEDIATE")
        report = _preflight(conn)
        report["database"] = str(database_path)
        report["dry_run"] = False
        report["opening_cost_source"] = "items.cost"
        report["backup"] = None
        validate_report(report, applying=True)

        report["backup"] = str(_backup_database(database_path))
        conn.execute("""
            CREATE TABLE IF NOT EXISTS stock_valuation_layer (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id INTEGER NOT NULL,
                item_id INTEGER NOT NULL,
                stock_move_id INTEGER,
                quantity REAL NOT NULL,
                unit_cost REAL NOT NULL DEFAULT 0,
                value REAL NOT NULL DEFAULT 0,
                remaining_qty REAL NOT NULL DEFAULT 0,
                remaining_value REAL NOT NULL DEFAULT 0,
                description TEXT,
                source_type TEXT,
                source_id INTEGER,
                valuation_date TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        columns = _table_columns(conn, "stock_valuation_layer")
        for column, definition in (
            ("source_type", "TEXT"),
            ("source_id", "INTEGER"),
            ("valuation_date", "TEXT"),
        ):
            if column not in columns:
                conn.execute(
                    f"ALTER TABLE stock_valuation_layer "
                    f"ADD COLUMN {_quoted(column)} {definition}"
                )

        stock_move_columns = _table_columns(conn, "stock_moves")
        if {"id", "move_date"}.issubset(stock_move_columns):
            conn.execute("""
                UPDATE stock_valuation_layer
                SET valuation_date=COALESCE(
                    (SELECT sm.move_date FROM stock_moves sm
                     WHERE sm.id=stock_valuation_layer.stock_move_id),
                    CASE WHEN source_type='opening' THEN '0001-01-01'
                         ELSE substr(created_at,1,10) END
                )
                WHERE valuation_date IS NULL OR valuation_date=''
            """)
        else:
            conn.execute("""
                UPDATE stock_valuation_layer
                SET valuation_date=CASE
                    WHEN source_type='opening' THEN '0001-01-01'
                    ELSE substr(created_at,1,10)
                END
                WHERE valuation_date IS NULL OR valuation_date=''
            """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_svl_fifo_remaining
            ON stock_valuation_layer
                (company_id, item_id, remaining_qty, valuation_date, created_at, id)
        """)
        conn.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_svl_opening_layer_once
            ON stock_valuation_layer(company_id, item_id, source_type)
            WHERE source_type='opening'
        """)

        qty_backfilled = 0.0
        value_backfilled = 0.0
        layers_created = 0
        for item in report["items"]:
            qty = item["missing_quantity"]
            if qty <= 0.000001:
                continue
            unit_cost = item["unit_cost"]
            value = qty * unit_cost
            cur = conn.execute("""
                SELECT id FROM stock_valuation_layer
                WHERE company_id=? AND item_id=? AND source_type='opening'
            """, (item["company_id"], item["item_id"]))
            opening = cur.fetchone()
            if opening:
                conn.execute("""
                    UPDATE stock_valuation_layer
                    SET quantity=quantity+?, value=value+?,
                        remaining_qty=remaining_qty+?,
                        remaining_value=remaining_value+?
                    WHERE id=?
                """, (qty, value, qty, value, opening["id"]))
            else:
                conn.execute("""
                    INSERT INTO stock_valuation_layer
                    (company_id, item_id, stock_move_id, quantity, unit_cost,
                     value, remaining_qty, remaining_value, description,
                     source_type, source_id, valuation_date)
                    VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, 'opening', ?, '0001-01-01')
                """, (
                    item["company_id"], item["item_id"], qty, unit_cost,
                    value, qty, value, "FIFO opening balance from verified items.cost",
                    item["item_id"],
                ))
                layers_created += 1
            qty_backfilled += qty
            value_backfilled += value

        conn.commit()
        report.update({
            "dry_run": False,
            "layers_created": layers_created,
            "quantity_backfilled": qty_backfilled,
            "value_backfilled": value_backfilled,
        })
        return report
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Inspect FIFO opening valuation by default. Applying creates a "
            "database backup first."
        )
    )
    parser.add_argument(
        "--database", type=Path, required=True,
        help="Explicit SQLite database path; no default live database is used.",
    )
    parser.add_argument(
        "--apply", action="store_true",
        help="Create the FIFO layer table and opening layers after backup.",
    )
    parser.add_argument(
        "--allow-zero-cost", action="store_true",
        help="Explicitly allow opening stock to be seeded at zero cost.",
    )
    args = parser.parse_args()
    report = migrate_database(
        args.database, apply=args.apply, allow_zero_cost=args.allow_zero_cost
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
