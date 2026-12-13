import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import accounting_engine
from core import production_posting
from core import stock_engine
from core.production_posting import (
    _validate_production_serials,
    _validate_quality_quantities,
    post_component_issue,
)
from scripts.diagnose_foreign_keys import diagnose_database
from scripts.diagnose_serial_inventory import diagnose_database as diagnose_serials
from scripts.migrate_fifo_valuation import migrate_database
from scripts.migrate_serial_receipt_link import (
    migrate_database as migrate_serial_receipt_link,
)


class PostingRegressionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.db_path = Path(temp.name)
        temp.close()
        self.addCleanup(lambda: self.db_path.unlink(missing_ok=True))

    def connect(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def test_asset_depreciation_respects_method_salvage_and_months(self):
        linear = {
            "purchase_value": 12000, "salvage_value": 1200,
            "useful_life_months": 60, "total_depreciated": 0,
            "depreciation_method": "linear", "declining_factor": 2,
        }
        declining = {
            "purchase_value": 10000, "salvage_value": 1000,
            "useful_life_months": 60, "total_depreciated": 0,
            "depreciation_method": "declining", "declining_factor": 2,
        }
        almost_fully_depreciated = dict(declining, total_depreciated=8999)

        self.assertAlmostEqual(
            accounting_engine._asset_depreciation_amount(linear, 3), 540)
        self.assertAlmostEqual(
            accounting_engine._asset_depreciation_amount(declining, 1), 300)
        capped_amount = accounting_engine._asset_depreciation_amount(
            almost_fully_depreciated, 60)
        self.assertGreater(capped_amount, 0)
        self.assertLessEqual(capped_amount, 1)

    def test_reverse_entry_failure_keeps_original_entry_posted(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE journal_entries (
                id INTEGER PRIMARY KEY, company_id INTEGER, entry_no TEXT,
                status TEXT, source_type TEXT, source_id INTEGER
            );
            CREATE TABLE journal_lines (
                entry_id INTEGER, account_id INTEGER, partner_id INTEGER,
                debit REAL, credit REAL, description TEXT
            );
            INSERT INTO journal_entries VALUES (1, 7, 'JE-1', 'posted', 'manual', NULL);
            INSERT INTO journal_lines VALUES (1, 10, NULL, 25, 0, 'test');
        """)
        conn.commit()
        conn.close()

        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "post_entry",
                             side_effect=RuntimeError("reversal failed")):
            with self.assertRaisesRegex(RuntimeError, "reversal failed"):
                accounting_engine.reverse_entry(1, company_id=7)

        conn = self.connect()
        self.assertEqual(conn.execute(
            "SELECT status FROM journal_entries WHERE id=1"
        ).fetchone()[0], "posted")
        conn.close()

    def test_legacy_production_receipt_rejects_unbalanced_quality_before_stock(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE production_finish_receipts (
                id INTEGER PRIMARY KEY, order_id INTEGER, company_id INTEGER,
                is_deleted INTEGER, status TEXT, quantity REAL, product_id INTEGER,
                total_cost REAL, warehouse_id INTEGER, receipt_no TEXT,
                receipt_date TEXT
            );
            CREATE TABLE production_orders (
                id INTEGER PRIMARY KEY, order_no TEXT, order_date TEXT,
                quantity REAL, warehouse_id INTEGER
            );
            CREATE TABLE production_quality_checks (
                receipt_id INTEGER, company_id INTEGER, is_deleted INTEGER,
                qty_passed REAL, qty_failed REAL
            );
            INSERT INTO production_finish_receipts VALUES
                (1, 5, 7, 0, 'draft', 5, 10, 50, 3, 'FR-1', '2026-01-01');
            INSERT INTO production_orders VALUES (5, 'PO-1', '2026-01-01', 5, 3);
            INSERT INTO production_quality_checks VALUES (1, 7, 0, 3, 1);
        """)
        conn.commit()
        conn.close()

        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch("core.stock_engine.apply_stock_move") as apply_move:
            with self.assertRaisesRegex(ValueError, "must equal"):
                accounting_engine.post_production_finish_receipt(1, company_id=7)

        apply_move.assert_not_called()
        conn = self.connect()
        self.assertEqual(conn.execute(
            "SELECT status FROM production_finish_receipts WHERE id=1"
        ).fetchone()[0], "draft")
        conn.close()

    def create_stock_engine_schema(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE stock_moves (
                id INTEGER PRIMARY KEY AUTOINCREMENT, company_id INTEGER,
                item_id INTEGER, warehouse_id INTEGER, move_type TEXT,
                reference_type TEXT, reference_id INTEGER, reference_no TEXT,
                quantity REAL, unit_cost REAL, total_cost REAL, move_date TEXT,
                state TEXT, notes TEXT, journal_entry_id INTEGER
            );
            CREATE TABLE warehouse_stock (
                id INTEGER PRIMARY KEY AUTOINCREMENT, company_id INTEGER,
                warehouse_id INTEGER, item_id INTEGER, quantity REAL,
                reserved_qty REAL DEFAULT 0, available_qty REAL,
                updated_at TEXT, UNIQUE(warehouse_id, item_id)
            );
            CREATE TABLE items (id INTEGER, company_id INTEGER, stock REAL);
            CREATE TABLE stock_valuation_layer (
                id INTEGER PRIMARY KEY AUTOINCREMENT, company_id INTEGER,
                item_id INTEGER, stock_move_id INTEGER, quantity REAL,
                unit_cost REAL, value REAL, remaining_qty REAL,
                remaining_value REAL, description TEXT, source_type TEXT,
                source_id INTEGER, valuation_date TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO items VALUES (10, 7, 0);
            INSERT INTO items VALUES (11, 7, 0);
        """)
        conn.commit()
        conn.close()

    def test_fifo_outflow_persists_actual_cost_and_consumes_oldest_layers(self):
        self.create_stock_engine_schema()
        je_lines = []
        with patch.object(stock_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "get_mapping",
                             side_effect=lambda key, company: {
                                 "inventory_account": 11,
                                 "cogs_account": 12,
                             }.get(key)), \
                patch.object(accounting_engine, "post_entry",
                             side_effect=lambda company, desc, lines, *args, **kwargs:
                             je_lines.extend(lines) or 77):
            stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=None,
                dest_warehouse_id=3, quantity=3, unit_cost=20,
                move_type="in", reference_type="purchase_receipt",
                reference_id=2, reference_no="RCPT-2", move_date="2026-01-02",
                create_je=False,
            )
            stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=None,
                dest_warehouse_id=3, quantity=2, unit_cost=10,
                move_type="in", reference_type="purchase_receipt",
                reference_id=1, reference_no="RCPT-1", move_date="2026-01-01",
                create_je=False,
            )
            total_cost = stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=3,
                dest_warehouse_id=None, quantity=4, unit_cost=999,
                move_type="out", reference_type="sales_invoice",
                reference_id=3, reference_no="INV-1", move_date="2026-01-03",
            )

        self.assertAlmostEqual(total_cost, 60)
        self.assertEqual(
            [(line["debit"], line["credit"]) for line in je_lines],
            [(60, 0), (0, 60)],
        )
        conn = self.connect()
        out_move = conn.execute(
            "SELECT unit_cost, total_cost FROM stock_moves "
            "WHERE reference_id=3"
        ).fetchone()
        self.assertAlmostEqual(out_move["unit_cost"], 15)
        self.assertAlmostEqual(out_move["total_cost"], 60)
        layers = conn.execute("""
            SELECT quantity, value, remaining_qty, remaining_value
            FROM stock_valuation_layer
            WHERE source_type='movement' AND source_id=3
        """).fetchall()
        self.assertEqual(len(layers), 1)
        self.assertAlmostEqual(layers[0]["quantity"], -4)
        self.assertAlmostEqual(layers[0]["value"], -60)
        remaining = conn.execute("""
            SELECT remaining_qty, remaining_value
            FROM stock_valuation_layer WHERE quantity > 0
            ORDER BY valuation_date, id
        """).fetchall()
        self.assertEqual(
            [(row["remaining_qty"], row["remaining_value"]) for row in remaining],
            [(0, 0), (1, 20)],
        )
        conn.close()

    def test_fifo_shortfall_rolls_back_stock_move_instead_of_skipping_valuation(self):
        self.create_stock_engine_schema()
        conn = self.connect()
        conn.execute("""
            INSERT INTO warehouse_stock
                (company_id, warehouse_id, item_id, quantity, available_qty)
            VALUES (7, 3, 10, 3, 3)
        """)
        conn.commit()
        conn.close()

        with patch.object(stock_engine, "get_conn", self.connect):
            with self.assertRaisesRegex(ValueError, "طبقات FIFO غير كافية"):
                stock_engine.apply_stock_move(
                    company_id=7, item_id=10, source_warehouse_id=3,
                    dest_warehouse_id=None, quantity=2, unit_cost=8,
                    move_type="out", reference_type="sales_invoice",
                    reference_id=1, reference_no="INV-1",
                    move_date="2026-01-03", create_je=False,
                )

        conn = self.connect()
        self.assertAlmostEqual(conn.execute(
            "SELECT quantity FROM warehouse_stock WHERE item_id=10"
        ).fetchone()[0], 3)
        self.assertEqual(conn.execute(
            "SELECT COUNT(*) FROM stock_moves"
        ).fetchone()[0], 0)
        conn.close()

    def test_fifo_rejects_backdated_outflow_without_available_historical_layers(self):
        self.create_stock_engine_schema()
        with patch.object(stock_engine, "get_conn", self.connect):
            stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=None,
                dest_warehouse_id=3, quantity=2, unit_cost=10,
                move_type="in", reference_type="purchase_receipt",
                reference_id=1, reference_no="RCPT-1", move_date="2026-01-01",
                create_je=False,
            )
            stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=None,
                dest_warehouse_id=3, quantity=2, unit_cost=20,
                move_type="in", reference_type="purchase_receipt",
                reference_id=2, reference_no="RCPT-2", move_date="2026-01-03",
                create_je=False,
            )
            with self.assertRaisesRegex(ValueError, "طبقات FIFO غير كافية"):
                stock_engine.apply_stock_move(
                    company_id=7, item_id=10, source_warehouse_id=3,
                    dest_warehouse_id=None, quantity=3, unit_cost=0,
                    move_type="out", reference_type="sales_invoice",
                    reference_id=3, reference_no="INV-1",
                    move_date="2026-01-02", create_je=False,
                )

        conn = self.connect()
        self.assertAlmostEqual(conn.execute(
            "SELECT quantity FROM warehouse_stock WHERE item_id=10"
        ).fetchone()[0], 4)
        self.assertEqual(conn.execute(
            "SELECT COUNT(*) FROM stock_moves WHERE reference_id=3"
        ).fetchone()[0], 0)
        conn.close()

    def test_fifo_rejects_late_receipt_that_would_revalue_posted_outflow(self):
        self.create_stock_engine_schema()
        with patch.object(stock_engine, "get_conn", self.connect):
            stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=None,
                dest_warehouse_id=3, quantity=4, unit_cost=20,
                move_type="in", reference_type="purchase_receipt",
                reference_id=1, reference_no="RCPT-1", move_date="2026-01-02",
                create_je=False,
            )
            stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=3,
                dest_warehouse_id=None, quantity=2, unit_cost=0,
                move_type="out", reference_type="sales_invoice",
                reference_id=2, reference_no="INV-1", move_date="2026-01-03",
                create_je=False,
            )
            with self.assertRaisesRegex(ValueError, "حركات صرف أحدث"):
                stock_engine.apply_stock_move(
                    company_id=7, item_id=10, source_warehouse_id=None,
                    dest_warehouse_id=3, quantity=1, unit_cost=10,
                    move_type="in", reference_type="purchase_receipt",
                    reference_id=3, reference_no="RCPT-LATE",
                    move_date="2026-01-01", create_je=False,
                )

        conn = self.connect()
        self.assertAlmostEqual(conn.execute(
            "SELECT quantity FROM warehouse_stock WHERE item_id=10"
        ).fetchone()[0], 2)
        self.assertEqual(conn.execute(
            "SELECT COUNT(*) FROM stock_moves WHERE reference_id=3"
        ).fetchone()[0], 0)
        conn.close()

    def test_fifo_migration_is_dry_run_by_default_and_idempotent(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE items (
                id INTEGER PRIMARY KEY, company_id INTEGER, cost REAL
            );
            CREATE TABLE warehouse_stock (
                id INTEGER PRIMARY KEY, company_id INTEGER,
                warehouse_id INTEGER, item_id INTEGER, quantity REAL
            );
            INSERT INTO items VALUES (10, 7, 4.5);
            INSERT INTO items VALUES (11, 7, 2);
            INSERT INTO warehouse_stock VALUES (1, 7, 3, 10, 4);
            INSERT INTO warehouse_stock VALUES (2, 7, 3, 11, 2);
        """)
        conn.commit()
        conn.close()

        dry_run = migrate_database(self.db_path)
        self.assertTrue(dry_run["dry_run"])
        self.assertEqual(dry_run["planned_opening_layers"], 2)
        conn = self.connect()
        self.assertIsNone(conn.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name='stock_valuation_layer'
        """).fetchone())
        conn.close()

        applied = migrate_database(self.db_path, apply=True)
        backup_path = Path(applied["backup"])
        self.addCleanup(backup_path.unlink, missing_ok=True)
        self.assertTrue(backup_path.is_file())
        self.assertEqual(applied["layers_created"], 2)
        self.assertAlmostEqual(applied["quantity_backfilled"], 6)
        self.assertAlmostEqual(applied["value_backfilled"], 22)

        repeated = migrate_database(self.db_path, apply=True)
        second_backup = Path(repeated["backup"])
        self.addCleanup(second_backup.unlink, missing_ok=True)
        self.assertEqual(repeated["layers_created"], 0)
        conn = self.connect()
        self.assertEqual(conn.execute(
            "SELECT COUNT(*) FROM stock_valuation_layer WHERE source_type='opening'"
        ).fetchone()[0], 2)
        conn.close()

    def test_fifo_migration_rejects_negative_stock_balances(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE items (
                id INTEGER PRIMARY KEY, company_id INTEGER, cost REAL
            );
            CREATE TABLE warehouse_stock (
                id INTEGER PRIMARY KEY, company_id INTEGER,
                warehouse_id INTEGER, item_id INTEGER, quantity REAL
            );
            INSERT INTO items VALUES (10, 7, 4.5);
            INSERT INTO warehouse_stock VALUES (1, 7, 3, 10, -2);
        """)
        conn.commit()
        conn.close()

        report = migrate_database(self.db_path)
        self.assertEqual(len(report["negative_stock_items"]), 1)
        with self.assertRaisesRegex(ValueError, "Negative warehouse stock"):
            migrate_database(self.db_path, apply=True)

    def test_fifo_migration_refuses_unpriced_opening_stock_without_consent(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE items (
                id INTEGER PRIMARY KEY, company_id INTEGER, cost REAL
            );
            CREATE TABLE warehouse_stock (
                id INTEGER PRIMARY KEY, company_id INTEGER,
                warehouse_id INTEGER, item_id INTEGER, quantity REAL
            );
            INSERT INTO items VALUES (10, 7, 0);
            INSERT INTO warehouse_stock VALUES (1, 7, 3, 10, 4);
        """)
        conn.commit()
        conn.close()

        with self.assertRaisesRegex(ValueError, "no positive items.cost"):
            migrate_database(self.db_path, apply=True)
        self.assertEqual(
            list(self.db_path.parent.glob(self.db_path.name + ".pre_fifo_*.bak")),
            [],
        )

    def test_internal_transfer_preserves_fifo_layers_and_uses_fifo_value(self):
        self.create_stock_engine_schema()
        with patch.object(stock_engine, "get_conn", self.connect):
            stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=None,
                dest_warehouse_id=3, quantity=2, unit_cost=10,
                move_type="in", reference_type="purchase_receipt",
                reference_id=1, reference_no="RCPT-1", move_date="2026-01-01",
                create_je=False,
            )
            transfer_value = stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=3,
                dest_warehouse_id=4, quantity=1, unit_cost=999,
                move_type="transfer", reference_type="stock_picking",
                reference_id=2, reference_no="INT-1", move_date="2026-01-02",
                create_je=False,
            )

        self.assertAlmostEqual(transfer_value, 10)
        conn = self.connect()
        layers = conn.execute("""
            SELECT quantity, remaining_qty, remaining_value
            FROM stock_valuation_layer
        """).fetchall()
        self.assertEqual(len(layers), 1)
        self.assertAlmostEqual(layers[0]["remaining_qty"], 2)
        self.assertAlmostEqual(layers[0]["remaining_value"], 20)
        self.assertEqual(
            [row[0] for row in conn.execute(
                "SELECT quantity FROM warehouse_stock ORDER BY warehouse_id"
            ).fetchall()],
            [1, 1],
        )
        conn.close()

    def test_production_issue_uses_fifo_cost_for_wip_and_issue_line(self):
        self.create_stock_engine_schema()
        conn = self.connect()
        conn.execute("ALTER TABLE items ADD COLUMN name TEXT")
        conn.executescript("""
            CREATE TABLE warehouses (
                id INTEGER, company_id INTEGER, warehouse_type TEXT,
                name TEXT
            );
            CREATE TABLE production_orders (
                id INTEGER PRIMARY KEY, company_id INTEGER, order_no TEXT,
                status TEXT, production_floor_id INTEGER,
                actual_start_date TEXT
            );
            CREATE TABLE production_component_issues (
                id INTEGER PRIMARY KEY, company_id INTEGER, is_deleted INTEGER,
                status TEXT, order_id INTEGER, warehouse_id INTEGER,
                issue_no TEXT, issue_date TEXT, total_cost REAL
            );
            CREATE TABLE production_component_issue_lines (
                id INTEGER PRIMARY KEY, issue_id INTEGER, component_id INTEGER,
                quantity REAL, unit_cost REAL, total_cost REAL
            );
            CREATE TABLE production_order_lines (
                id INTEGER PRIMARY KEY, order_id INTEGER, component_id INTEGER,
                quantity_required REAL, quantity_issued REAL,
                quantity_consumed REAL
            );
            INSERT INTO warehouses VALUES (3, 7, 'main', 'Main');
            INSERT INTO warehouses VALUES (4, 7, 'production_floor', 'Floor');
            INSERT INTO production_orders
                VALUES (5, 7, 'PO-5', 'confirmed', 4, NULL);
            INSERT INTO production_component_issues VALUES
                (6, 7, 0, 'draft', 5, 4, 'ISS-6', '2026-01-03', 0);
            INSERT INTO production_component_issue_lines
                VALUES (7, 6, 10, 4, 999, 0);
            INSERT INTO production_order_lines
                VALUES (8, 5, 10, 4, 0, 0);
        """)
        conn.commit()
        conn.close()

        with patch.object(stock_engine, "get_conn", self.connect):
            stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=None,
                dest_warehouse_id=3, quantity=2, unit_cost=10,
                move_type="in", reference_type="purchase_receipt",
                reference_id=1, reference_no="RCPT-1", move_date="2026-01-01",
                create_je=False,
            )
            stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=None,
                dest_warehouse_id=3, quantity=3, unit_cost=20,
                move_type="in", reference_type="purchase_receipt",
                reference_id=2, reference_no="RCPT-2", move_date="2026-01-02",
                create_je=False,
            )

        posted_lines = []

        def capture_entry(*args, **kwargs):
            posted_lines.extend(kwargs["lines"])
            return 78

        with patch.object(production_posting, "get_conn", self.connect), \
                patch.object(accounting_engine, "get_mapping",
                             side_effect=lambda key, company: {
                                 "wip_account": 30,
                                 "inventory_account": 11,
                             }.get(key)), \
                patch.object(accounting_engine, "post_entry",
                             side_effect=capture_entry):
            post_component_issue(6, company_id=7)

        self.assertEqual(
            [(line["account_id"], line["debit"], line["credit"])
             for line in posted_lines],
            [(30, 60, 0), (11, 0, 60)],
        )
        conn = self.connect()
        issue_line = conn.execute(
            "SELECT unit_cost, total_cost FROM production_component_issue_lines "
            "WHERE id=7"
        ).fetchone()
        self.assertAlmostEqual(issue_line["unit_cost"], 15)
        self.assertAlmostEqual(issue_line["total_cost"], 60)
        self.assertAlmostEqual(conn.execute(
            "SELECT total_cost FROM production_component_issues WHERE id=6"
        ).fetchone()[0], 60)
        self.assertEqual(
            [row[0] for row in conn.execute(
                "SELECT quantity FROM warehouse_stock WHERE item_id=10 "
                "ORDER BY warehouse_id"
            ).fetchall()],
            [1, 4],
        )
        conn.close()

    def create_adjustment_schema(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE inventory_transactions (
                id INTEGER PRIMARY KEY, company_id INTEGER, trans_type TEXT,
                is_deleted INTEGER, status TEXT, warehouse_id INTEGER,
                trans_no TEXT, trans_date TEXT, journal_entry_id INTEGER
            );
            CREATE TABLE inventory_transaction_lines (
                id INTEGER PRIMARY KEY, transaction_id INTEGER, item_id INTEGER,
                quantity REAL, unit_cost REAL
            );
            CREATE TABLE stock_moves (
                item_id INTEGER, move_type TEXT, quantity REAL,
                reference_type TEXT, reference_id INTEGER
            );
            INSERT INTO inventory_transactions
                VALUES (1, 7, 'adjust', 0, 'draft', 3, 'ADJ-1', '2026-01-01', NULL);
            INSERT INTO inventory_transaction_lines VALUES (1, 1, 10, 4, 2.5);
            INSERT INTO inventory_transaction_lines VALUES (2, 1, 11, -2, 3);
        """)
        conn.commit()
        conn.close()

    def test_inventory_adjustment_moves_stock_with_one_manual_entry(self):
        self.create_adjustment_schema()
        move_calls = []

        def apply_move(**kwargs):
            move_calls.append(kwargs)
            kwargs["conn"].execute(
                "INSERT INTO stock_moves VALUES (?, ?, ?, ?, ?)",
                (kwargs["item_id"], kwargs["move_type"], kwargs["quantity"],
                 kwargs["reference_type"], kwargs["reference_id"]),
            )

        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "_resolve_wh_inv_account", return_value=100), \
                patch.object(accounting_engine, "get_mapping",
                             side_effect=lambda key, company: {
                                 "inventory_gain_account": 200,
                                 "inventory_loss_account": 300,
                             }.get(key)), \
                patch("core.stock_engine.apply_stock_move", side_effect=apply_move), \
                patch.object(accounting_engine, "post_entry", return_value=88) as post_entry:
            entry_id = accounting_engine.post_inventory_adjustment(1, company_id=7)

        self.assertEqual(entry_id, 88)
        self.assertEqual([(c["move_type"], c["quantity"]) for c in move_calls],
                         [("in", 4), ("out", 2)])
        self.assertTrue(all(c["create_je"] is False for c in move_calls))
        self.assertEqual(post_entry.call_count, 1)
        conn = self.connect()
        self.assertEqual(tuple(conn.execute(
            "SELECT status, journal_entry_id FROM inventory_transactions WHERE id=1"
        ).fetchone()), ("posted", 88))
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_moves").fetchone()[0], 2)
        conn.close()

    def test_inventory_adjustment_rolls_back_stock_when_entry_fails(self):
        self.create_adjustment_schema()

        def apply_move(**kwargs):
            kwargs["conn"].execute(
                "INSERT INTO stock_moves VALUES (?, ?, ?, ?, ?)",
                (kwargs["item_id"], kwargs["move_type"], kwargs["quantity"],
                 kwargs["reference_type"], kwargs["reference_id"]),
            )

        def fail_entry(**kwargs):
            raise RuntimeError("journal failure")

        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "_resolve_wh_inv_account", return_value=100), \
                patch.object(accounting_engine, "get_mapping",
                             side_effect=lambda key, company: {
                                 "inventory_gain_account": 200,
                                 "inventory_loss_account": 300,
                             }.get(key)), \
                patch("core.stock_engine.apply_stock_move", side_effect=apply_move), \
                patch.object(accounting_engine, "post_entry", side_effect=fail_entry):
            with self.assertRaisesRegex(RuntimeError, "journal failure"):
                accounting_engine.post_inventory_adjustment(1, company_id=7)

        conn = self.connect()
        self.assertEqual(conn.execute(
            "SELECT status FROM inventory_transactions WHERE id=1"
        ).fetchone()[0], "draft")
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_moves").fetchone()[0], 0)
        conn.close()

    def test_purchase_order_quantities_distribute_once_and_reject_overbilling(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE purchase_orders (
                id INTEGER PRIMARY KEY, company_id INTEGER, state TEXT,
                is_deleted INTEGER DEFAULT 0
            );
            CREATE TABLE purchase_order_lines (
                id INTEGER PRIMARY KEY, order_id INTEGER, line_no INTEGER,
                item_id INTEGER, quantity REAL, qty_received REAL DEFAULT 0,
                qty_invoiced REAL DEFAULT 0
            );
            INSERT INTO purchase_orders VALUES (1, 7, 'confirmed', 0);
            INSERT INTO purchase_orders VALUES (2, 8, 'confirmed', 0);
            INSERT INTO purchase_order_lines VALUES (1, 1, 1, 10, 3, 0, 0);
            INSERT INTO purchase_order_lines VALUES (2, 1, 2, 10, 4, 0, 0);
            INSERT INTO purchase_order_lines VALUES (3, 1, 3, 11, 2, 0, 0);
        """)
        accounting_engine._update_purchase_order_quantities(
            conn.cursor(), 7, 1,
            [{"item_id": 10, "quantity": 2}, {"item_id": 10, "quantity": 1.5}],
            "qty_received",
        )
        self.assertEqual([tuple(row) for row in conn.execute(
            "SELECT qty_received FROM purchase_order_lines WHERE id IN (1,2) ORDER BY id"
        ).fetchall()], [(3.0,), (0.5,)])

        conn.execute("UPDATE purchase_order_lines SET qty_received=1 WHERE id=1")
        conn.execute("UPDATE purchase_order_lines SET qty_received=2 WHERE id=2")
        conn.commit()
        with self.assertRaisesRegex(Exception, "تتجاوز"):
            accounting_engine._update_purchase_order_quantities(
                conn.cursor(), 7, 1,
                [{"item_id": 10, "quantity": 3.5}],
                "qty_invoiced", require_received=True,
            )
        conn.rollback()
        self.assertEqual(conn.execute(
            "SELECT SUM(qty_invoiced) FROM purchase_order_lines WHERE order_id=1"
        ).fetchone()[0], 0)
        with self.assertRaisesRegex(Exception, "company"):
            accounting_engine._update_purchase_order_quantities(
                conn.cursor(), 7, 2, [{"item_id": 10, "quantity": 1}],
                "qty_received",
            )
        conn.close()

    def test_purchase_invoice_uses_one_entry_and_correct_grni(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE purchase_invoices (
                id INTEGER PRIMARY KEY, company_id INTEGER, status TEXT,
                invoice_no TEXT, invoice_date TEXT, partner_id INTEGER,
                payment_type TEXT, exchange_rate REAL, currency TEXT,
                receipt_id INTEGER, warehouse_id INTEGER, extra_expenses REAL,
                paid_amount REAL, total_amount REAL, payment_state TEXT,
                residual_amount REAL, journal_entry_id INTEGER,
                untaxed_amount REAL, tax_amount REAL, posted_at TEXT,
                origin TEXT, expense_bearer TEXT, expenses_payment_type TEXT,
                distribution_method TEXT
            );
            CREATE TABLE purchase_invoice_lines (
                id INTEGER PRIMARY KEY, invoice_id INTEGER, line_no INTEGER,
                item_id INTEGER, quantity REAL, unit_price REAL,
                tax_ids_json TEXT, analytic_account_id INTEGER
            );
            CREATE TABLE purchase_receipts (
                id INTEGER PRIMARY KEY, company_id INTEGER, status TEXT,
                is_deleted INTEGER, purchase_order_id INTEGER, reference TEXT
            );
            CREATE TABLE partners (id INTEGER PRIMARY KEY, account_id INTEGER, balance REAL);
            INSERT INTO partners VALUES (5, 30, 0);
            INSERT INTO purchase_receipts VALUES (9, 7, 'posted', 0, NULL, NULL);
            INSERT INTO purchase_invoices VALUES
                (1, 7, 'draft', 'PI-1', '2026-01-01', 5, 'credit', 1, 'EGP',
                 NULL, 3, 0, 0, 0, NULL, 0, NULL, 0, 0, NULL, NULL,
                 'company', 'cash', 'by_value');
            INSERT INTO purchase_invoice_lines VALUES (1, 1, 1, 10, 2, 10, '[]', NULL);
            INSERT INTO purchase_invoices VALUES
                (2, 7, 'draft', 'PI-2', '2026-01-02', 5, 'credit', 1, 'EGP',
                 9, 3, 0, 0, 0, NULL, 0, NULL, 0, 0, NULL, NULL,
                 'company', 'cash', 'by_value');
            INSERT INTO purchase_invoice_lines VALUES (2, 2, 1, 10, 3, 10, '[]', NULL);
        """)
        conn.commit()
        conn.close()

        apply_calls = []
        entry_lines = []

        def capture_entry(**kwargs):
            entry_lines.append(kwargs["lines"])
            return 100 + len(entry_lines)

        def calculate(line, taxes):
            amount = line["quantity"] * line["unit_price"]
            return {"base_amount": amount, "gross_amount": amount, "breakdown": []}

        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "_get_account_or_fallback",
                             return_value=(10, "inventory_account")), \
                patch.object(accounting_engine, "_get_line_tax_ids", return_value=[]), \
                patch.object(accounting_engine, "_load_taxes", return_value=[]), \
                patch.object(accounting_engine, "_calculate_line_taxes", side_effect=calculate), \
                patch.object(accounting_engine, "_resolve_inv_acc_for_line", return_value=10), \
                patch.object(accounting_engine, "get_mapping",
                             side_effect=lambda key, company: {
                                 "inventory_account": 10, "grni_account": 20,
                                 "stock_input_account": 21, "cash_account": 30,
                                 "ap_account": 40,
                             }.get(key)), \
                patch.object(accounting_engine, "post_entry", side_effect=capture_entry), \
                patch("core.stock_engine.apply_stock_move",
                      side_effect=lambda **kwargs: apply_calls.append(kwargs)):
            accounting_engine.post_purchase_invoice(1, company_id=7)
            accounting_engine.post_purchase_invoice(2, company_id=7)
            with self.assertRaisesRegex(Exception, "مرحّلة"):
                accounting_engine.post_purchase_invoice(1, company_id=7)

        self.assertEqual(len(entry_lines), 2)
        self.assertEqual(entry_lines[0][0]["account_id"], 10)
        self.assertEqual(entry_lines[1][0]["account_id"], 20)
        self.assertEqual(len(apply_calls), 1)
        self.assertIs(apply_calls[0]["create_je"], False)

    def test_direct_purchase_invoice_landed_cost_is_in_fifo_receipt_layer(self):
        self.create_stock_engine_schema()
        conn = self.connect()
        conn.execute("ALTER TABLE items ADD COLUMN cost REAL DEFAULT 0")
        conn.execute("UPDATE items SET cost=5 WHERE id=10")
        conn.executescript("""
            CREATE TABLE purchase_invoices (
                id INTEGER PRIMARY KEY, company_id INTEGER, status TEXT,
                invoice_no TEXT, invoice_date TEXT, partner_id INTEGER,
                payment_type TEXT, exchange_rate REAL, currency TEXT,
                receipt_id INTEGER, warehouse_id INTEGER, extra_expenses REAL,
                paid_amount REAL, total_amount REAL, payment_state TEXT,
                residual_amount REAL, journal_entry_id INTEGER,
                untaxed_amount REAL, tax_amount REAL, posted_at TEXT,
                origin TEXT, expense_bearer TEXT, expenses_payment_type TEXT,
                distribution_method TEXT
            );
            CREATE TABLE purchase_invoice_lines (
                id INTEGER PRIMARY KEY, invoice_id INTEGER, line_no INTEGER,
                item_id INTEGER, quantity REAL, unit_price REAL,
                tax_ids_json TEXT, analytic_account_id INTEGER
            );
            CREATE TABLE partners (id INTEGER PRIMARY KEY, account_id INTEGER, balance REAL);
            INSERT INTO partners VALUES (5, 40, 0);
            INSERT INTO purchase_invoices VALUES
                (1, 7, 'draft', 'PI-1', '2026-01-01', 5, 'credit', 1, 'EGP',
                 NULL, 3, 6, 0, 0, NULL, 0, NULL, 0, 0, NULL, NULL,
                 'company', 'cash', 'by_value');
            INSERT INTO purchase_invoice_lines
                VALUES (1, 1, 1, 10, 2, 10, '[]', NULL);
        """)
        conn.commit()
        conn.close()

        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "_get_account_or_fallback",
                             return_value=(10, "inventory_account")), \
                patch.object(accounting_engine, "_get_line_tax_ids", return_value=[]), \
                patch.object(accounting_engine, "_load_taxes", return_value=[]), \
                patch.object(accounting_engine, "_calculate_line_taxes",
                             side_effect=lambda line, taxes: {
                                 "base_amount": line["quantity"] * line["unit_price"],
                                 "gross_amount": line["quantity"] * line["unit_price"],
                                 "breakdown": [],
                             }), \
                patch.object(accounting_engine, "_resolve_inv_acc_for_line",
                             return_value=10), \
                patch.object(accounting_engine, "get_mapping",
                             side_effect=lambda key, company: {
                                 "inventory_account": 10, "cash_account": 30,
                                 "ap_account": 40,
                             }.get(key)), \
                patch.object(accounting_engine, "post_entry", return_value=88), \
                patch.object(stock_engine, "get_conn", self.connect):
            accounting_engine.post_purchase_invoice(1, company_id=7)

        conn = self.connect()
        move = conn.execute(
            "SELECT unit_cost, total_cost FROM stock_moves"
        ).fetchone()
        self.assertAlmostEqual(move["unit_cost"], 13)
        self.assertAlmostEqual(move["total_cost"], 26)
        layer = conn.execute("""
            SELECT unit_cost, value, remaining_value
            FROM stock_valuation_layer WHERE quantity > 0
        """).fetchone()
        self.assertAlmostEqual(layer["unit_cost"], 13)
        self.assertAlmostEqual(layer["value"], 26)
        self.assertAlmostEqual(layer["remaining_value"], 26)
        self.assertAlmostEqual(conn.execute(
            "SELECT cost FROM items WHERE id=10"
        ).fetchone()[0], 8)
        conn.close()

    def test_purchase_receipt_creates_one_grni_entry_and_rolls_back_if_unmapped(self):
        self.create_stock_engine_schema()
        entry_lines = []

        def capture_entry(*args, **kwargs):
            entry_lines.append(args[2])
            return 77

        with patch.object(stock_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "get_mapping",
                             side_effect=lambda key, company: {
                                 "inventory_account": 11, "cogs_account": 12,
                                 "wip_account": 13, "grni_account": 14,
                             }.get(key)), \
                patch.object(accounting_engine, "post_entry", side_effect=capture_entry):
            stock_engine.apply_stock_move(
                company_id=7, item_id=10, source_warehouse_id=None,
                dest_warehouse_id=3, quantity=2, unit_cost=4,
                move_type="in", reference_type="purchase_receipt",
                reference_id=1, reference_no="RCPT-1", move_date="2026-01-01",
            )

        self.assertEqual(len(entry_lines), 1)
        self.assertEqual(
            [(line["account_id"], line["debit"], line["credit"])
             for line in entry_lines[0]],
            [(11, 8, 0), (14, 0, 8)],
        )
        conn = self.connect()
        conn.execute("DELETE FROM stock_moves")
        conn.execute("DELETE FROM warehouse_stock")
        conn.execute("UPDATE items SET stock=0")
        conn.commit()
        conn.close()

        with patch.object(stock_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "get_mapping",
                             side_effect=lambda key, company: {
                                 "inventory_account": 11,
                             }.get(key)), \
                patch.object(accounting_engine, "post_entry") as post_entry:
            with self.assertRaisesRegex(Exception, "Missing inventory journal mapping"):
                stock_engine.apply_stock_move(
                    company_id=7, item_id=10, source_warehouse_id=None,
                    dest_warehouse_id=3, quantity=2, unit_cost=4,
                    move_type="in", reference_type="purchase_receipt",
                    reference_id=2, reference_no="RCPT-2", move_date="2026-01-02",
                )
        post_entry.assert_not_called()
        conn = self.connect()
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_moves").fetchone()[0], 0)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM warehouse_stock").fetchone()[0], 0)
        self.assertEqual(conn.execute("SELECT stock FROM items WHERE id=10").fetchone()[0], 0)
        conn.close()

    def test_purchase_receipt_links_one_entry_and_uses_item_valuation_accounts(self):
        self.create_stock_engine_schema()
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE warehouses (id INTEGER, company_id INTEGER);
            CREATE TABLE purchase_receipts (
                id INTEGER PRIMARY KEY, company_id INTEGER, status TEXT,
                is_deleted INTEGER, warehouse_id INTEGER, receipt_no TEXT,
                receipt_date TEXT, purchase_order_id INTEGER, reference TEXT,
                journal_entry_id INTEGER
            );
            CREATE TABLE purchase_receipt_lines (
                id INTEGER PRIMARY KEY, receipt_id INTEGER, line_no INTEGER,
                item_id INTEGER, quantity REAL, unit_cost REAL,
                analytic_account_id INTEGER
            );
            INSERT INTO warehouses VALUES (3, 7);
            INSERT INTO purchase_receipts VALUES
                (1, 7, 'draft', 0, 3, 'RCPT-1', '2026-01-01', NULL, NULL, NULL);
            INSERT INTO purchase_receipt_lines VALUES (1, 1, 1, 10, 2, 4, NULL);
            INSERT INTO purchase_receipt_lines VALUES (2, 1, 2, 11, 1, 3, NULL);
        """)
        conn.commit()
        conn.close()

        captured_entries = []
        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "_resolve_wh_inv_account",
                             side_effect=lambda cur, company, warehouse, item:
                             {10: 11, 11: 13}[item]), \
                patch.object(accounting_engine, "_resolve_wh_grni_account",
                             return_value=20), \
                patch.object(accounting_engine, "_get_account_or_fallback",
                             return_value=(11, "inventory_account")), \
                patch.object(accounting_engine, "post_entry",
                             side_effect=lambda **kwargs:
                             captured_entries.append(kwargs) or 77):
            entry_id = accounting_engine.post_purchase_receipt(1, company_id=7)

        self.assertEqual(entry_id, 77)
        self.assertEqual(len(captured_entries), 1)
        self.assertEqual(captured_entries[0]["source_type"], "purchase_receipt")
        self.assertEqual(
            [(line["account_id"], line["debit"], line["credit"])
             for line in captured_entries[0]["lines"]],
            [(11, 8, 0), (13, 3, 0), (20, 0, 11)],
        )
        conn = self.connect()
        self.assertEqual(tuple(conn.execute(
            "SELECT status, journal_entry_id FROM purchase_receipts WHERE id=1"
        ).fetchone()), ("posted", 77))
        self.assertEqual(conn.execute(
            "SELECT COUNT(*) FROM stock_moves WHERE journal_entry_id=77"
        ).fetchone()[0], 2)
        conn.close()

    def test_returns_do_not_duplicate_their_manual_journal_entries(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE partners (id INTEGER PRIMARY KEY, account_id INTEGER, balance REAL);
            CREATE TABLE purchase_returns (
                id INTEGER PRIMARY KEY, company_id INTEGER, status TEXT,
                return_no TEXT, return_date TEXT, partner_id INTEGER,
                warehouse_id INTEGER, invoice_id INTEGER, journal_entry_id INTEGER,
                untaxed_amount REAL, tax_amount REAL, net_amount REAL
            );
            CREATE TABLE purchase_return_lines (
                id INTEGER PRIMARY KEY, return_id INTEGER, line_no INTEGER,
                item_id INTEGER, quantity REAL, unit_price REAL, tax_ids_json TEXT
            );
            CREATE TABLE sales_returns (
                id INTEGER PRIMARY KEY, company_id INTEGER, status TEXT,
                return_no TEXT, return_date TEXT, partner_id INTEGER,
                warehouse_id INTEGER, invoice_id INTEGER, journal_entry_id INTEGER,
                total_before_tax REAL, total_tax REAL, total_amount REAL
            );
            CREATE TABLE sales_return_lines (
                id INTEGER PRIMARY KEY, return_id INTEGER, line_no INTEGER,
                item_id INTEGER, quantity REAL, unit_price REAL, cost_price REAL,
                tax_ids_json TEXT, analytic_account_id INTEGER
            );
            INSERT INTO partners VALUES (5, 30, 0);
            INSERT INTO purchase_returns VALUES
                (1, 7, 'draft', 'PR-1', '2026-01-01', 5, 3, NULL, NULL, 0, 0, 0);
            INSERT INTO purchase_return_lines VALUES (1, 1, 1, 10, 2, 10, '[]');
            INSERT INTO purchase_returns VALUES
                (2, 7, 'draft', 'PR-2', '2026-01-02', 5, 3, NULL, NULL, 0, 0, 0);
            INSERT INTO purchase_return_lines VALUES (2, 2, 1, 10, 2, 11, '[]');
            INSERT INTO sales_returns VALUES
                (1, 7, 'draft', 'SR-1', '2026-01-01', 5, 3, NULL, NULL, 0, 0, 0);
            INSERT INTO sales_return_lines VALUES (1, 1, 1, 10, 2, 10, 4, '[]', NULL);
        """)
        conn.commit()
        conn.close()

        apply_calls = []
        entry_calls = []

        def calculate(line, taxes):
            amount = line["quantity"] * line["unit_price"]
            return {"base_amount": amount, "gross_amount": amount, "breakdown": []}

        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "_get_account_or_fallback",
                             return_value=(10, "inventory_account")), \
                patch.object(accounting_engine, "_get_line_tax_ids", return_value=[]), \
                patch.object(accounting_engine, "_load_taxes", return_value=[]), \
                patch.object(accounting_engine, "_calculate_line_taxes", side_effect=calculate), \
                patch.object(accounting_engine, "_resolve_inv_acc_for_line", return_value=10), \
                patch.object(accounting_engine, "get_mapping",
                             side_effect=lambda key, company: {
                                 "inventory_account": 10, "cogs_account": 11,
                                 "sales_revenue_account": 12, "ar_account": 30,
                                 "ap_account": 30,
                             }.get(key)), \
                patch.object(accounting_engine, "post_entry",
                             side_effect=lambda *args, **kwargs: entry_calls.append(1) or len(entry_calls)), \
                patch("core.stock_engine.apply_stock_move",
                      side_effect=lambda **kwargs:
                      apply_calls.append(kwargs)
                      or (20 if kwargs["reference_type"] == "purchase_return"
                          else 8)):
            accounting_engine.post_purchase_return(1, company_id=7)
            accounting_engine.post_sales_return(1, company_id=7)
            with self.assertRaisesRegex(Exception, "لا تطابق تكلفة FIFO"):
                accounting_engine.post_purchase_return(2, company_id=7)

        self.assertEqual(len(apply_calls), 3)
        self.assertTrue(all(call["create_je"] is False for call in apply_calls))
        self.assertEqual(len(entry_calls), 3)
        conn = self.connect()
        self.assertEqual(conn.execute(
            "SELECT status FROM purchase_returns WHERE id=2"
        ).fetchone()[0], "draft")
        conn.close()

    def test_incoming_picking_receipt_je_uses_in_moves(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE stock_pickings (
                id INTEGER PRIMARY KEY, company_id INTEGER, name TEXT,
                warehouse_id INTEGER, date_done TEXT, scheduled_date TEXT,
                journal_entry_id INTEGER
            );
            CREATE TABLE warehouses (
                id INTEGER, company_id INTEGER, name TEXT
            );
            CREATE TABLE stock_moves (
                id INTEGER PRIMARY KEY, picking_id INTEGER, company_id INTEGER,
                item_id INTEGER, move_type TEXT, total_cost REAL,
                is_deleted INTEGER DEFAULT 0, journal_entry_id INTEGER
            );
            INSERT INTO stock_pickings VALUES
                (1, 7, 'PICK-IN-1', 3, '2026-01-02', '2026-01-01', NULL);
            INSERT INTO warehouses VALUES (3, 7, 'Main');
            INSERT INTO stock_moves VALUES
                (1, 1, 7, 10, 'in', 50, 0, NULL);
        """)
        conn.commit()
        conn.close()

        captured = {}
        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "_resolve_wh_inv_account",
                             return_value=11), \
                patch.object(accounting_engine, "_resolve_wh_grni_account",
                             return_value=12), \
                patch.object(accounting_engine, "post_entry",
                             side_effect=lambda **kwargs:
                             captured.update(kwargs) or 77):
            entry_id = accounting_engine._post_receipt_je(1, company_id=7)

        self.assertEqual(entry_id, 77)
        self.assertEqual(
            [(line["account_id"], line["debit"], line["credit"])
             for line in captured["lines"]],
            [(11, 50, 0), (12, 0, 50)],
        )

    def test_stock_picking_rolls_back_stock_and_state_when_entry_fails(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE stock_pickings (
                id INTEGER PRIMARY KEY, company_id INTEGER, state TEXT,
                picking_type_id INTEGER, warehouse_id INTEGER, name TEXT,
                date_done TEXT, scheduled_date TEXT, origin TEXT,
                dest_location_id INTEGER, journal_entry_id INTEGER
            );
            CREATE TABLE stock_picking_types (id INTEGER, code_type TEXT, code TEXT);
            CREATE TABLE warehouses (id INTEGER, name TEXT, company_id INTEGER);
            CREATE TABLE stock_locations (id INTEGER, warehouse_id INTEGER);
            CREATE TABLE stock_move_lines (
                id INTEGER, picking_id INTEGER, company_id INTEGER,
                item_id INTEGER, quantity REAL
            );
            CREATE TABLE items (
                id INTEGER, name TEXT, code TEXT, cost REAL, company_id INTEGER
            );
            CREATE TABLE stock_moves (
                id INTEGER PRIMARY KEY, company_id INTEGER, item_id INTEGER,
                warehouse_id INTEGER, move_type TEXT, reference_type TEXT,
                reference_id INTEGER, reference_no TEXT, quantity REAL,
                unit_cost REAL, total_cost REAL, move_date TEXT, state TEXT,
                notes TEXT, picking_id INTEGER, is_deleted INTEGER DEFAULT 0,
                journal_entry_id INTEGER
            );
            INSERT INTO stock_pickings VALUES
                (1, 7, 'assigned', 1, 3, 'PICK-1', NULL, '2026-01-01',
                 NULL, NULL, NULL);
            INSERT INTO stock_picking_types VALUES (1, 'incoming', 'IN');
            INSERT INTO warehouses VALUES (3, 'Main', 7);
            INSERT INTO items VALUES (10, 'Item', 'I-10', 2, 7);
            INSERT INTO stock_move_lines VALUES (1, 1, 7, 10, 2);
        """)
        conn.commit()
        conn.close()

        def write_move(**kwargs):
            kwargs["conn"].execute("""
                INSERT INTO stock_moves
                (company_id,item_id,warehouse_id,move_type,reference_type,
                 reference_id,reference_no,quantity,unit_cost,total_cost,
                 move_date,state,notes)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,'done',?)
            """, (
                kwargs["company_id"], kwargs["item_id"], kwargs["dest_warehouse_id"],
                kwargs["move_type"], kwargs["reference_type"], kwargs["reference_id"],
                kwargs["reference_no"], kwargs["quantity"], kwargs["unit_cost"],
                kwargs["quantity"] * kwargs["unit_cost"], kwargs["move_date"],
                kwargs["notes"],
            ))

        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch("core.stock_engine.apply_stock_move", side_effect=write_move), \
                patch.object(accounting_engine, "_post_receipt_je",
                             side_effect=RuntimeError("missing GRNI")):
            with self.assertRaisesRegex(RuntimeError, "missing GRNI"):
                accounting_engine.post_stock_picking(1, company_id=7)

        conn = self.connect()
        self.assertEqual(conn.execute(
            "SELECT state FROM stock_pickings WHERE id=1"
        ).fetchone()[0], "assigned")
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_moves").fetchone()[0], 0)
        conn.close()

    def test_internal_picking_rejects_missing_or_foreign_destination_before_stock_change(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE stock_pickings (
                id INTEGER PRIMARY KEY, company_id INTEGER, state TEXT,
                picking_type_id INTEGER, warehouse_id INTEGER, name TEXT,
                date_done TEXT, scheduled_date TEXT, origin TEXT,
                dest_location_id INTEGER, journal_entry_id INTEGER
            );
            CREATE TABLE stock_picking_types (id INTEGER, code_type TEXT, code TEXT);
            CREATE TABLE warehouses (id INTEGER, name TEXT, company_id INTEGER);
            CREATE TABLE stock_locations (id INTEGER, warehouse_id INTEGER);
            CREATE TABLE stock_move_lines (
                id INTEGER, picking_id INTEGER, company_id INTEGER,
                item_id INTEGER, quantity REAL
            );
            CREATE TABLE items (
                id INTEGER, name TEXT, code TEXT, cost REAL, company_id INTEGER
            );
            CREATE TABLE stock_moves (
                id INTEGER PRIMARY KEY, company_id INTEGER, item_id INTEGER,
                warehouse_id INTEGER, move_type TEXT, reference_type TEXT,
                reference_id INTEGER, reference_no TEXT, quantity REAL,
                unit_cost REAL, total_cost REAL, move_date TEXT, state TEXT,
                notes TEXT, picking_id INTEGER, is_deleted INTEGER DEFAULT 0,
                journal_entry_id INTEGER
            );
            INSERT INTO stock_pickings VALUES
                (1, 7, 'assigned', 1, 3, 'MOVE-1', NULL, '2026-01-01',
                 NULL, 44, NULL);
            INSERT INTO stock_picking_types VALUES (1, 'internal', 'INT');
            INSERT INTO warehouses VALUES (3, 'Source', 7);
            INSERT INTO warehouses VALUES (4, 'Foreign', 8);
            INSERT INTO stock_locations VALUES (44, 4);
            INSERT INTO items VALUES (10, 'Item', 'I-10', 2, 7);
            INSERT INTO stock_move_lines VALUES (1, 1, 7, 10, 2);
        """)
        conn.commit()
        conn.close()

        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch("core.stock_engine.apply_stock_move") as apply_move:
            with self.assertRaisesRegex(Exception, "another company"):
                accounting_engine.post_stock_picking(1, company_id=7)
        apply_move.assert_not_called()
        conn = self.connect()
        self.assertEqual(conn.execute(
            "SELECT state FROM stock_pickings WHERE id=1"
        ).fetchone()[0], "assigned")
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM stock_moves").fetchone()[0], 0)
        conn.close()

    def test_internal_picking_posts_transfer_value_once_and_links_moves(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE stock_pickings (
                id INTEGER PRIMARY KEY, company_id INTEGER, state TEXT,
                picking_type_id INTEGER, warehouse_id INTEGER, name TEXT,
                date_done TEXT, scheduled_date TEXT, origin TEXT,
                dest_location_id INTEGER, journal_entry_id INTEGER
            );
            CREATE TABLE warehouses (id INTEGER, name TEXT, company_id INTEGER);
            CREATE TABLE stock_locations (id INTEGER, warehouse_id INTEGER);
            CREATE TABLE stock_moves (
                id INTEGER PRIMARY KEY, company_id INTEGER, item_id INTEGER,
                move_type TEXT, total_cost REAL, picking_id INTEGER,
                is_deleted INTEGER DEFAULT 0, journal_entry_id INTEGER
            );
            INSERT INTO stock_pickings VALUES
                (1, 7, 'done', 1, 3, 'MOVE-1', '2026-01-01',
                 '2026-01-01', NULL, 44, NULL);
            INSERT INTO warehouses VALUES (3, 'Source', 7);
            INSERT INTO warehouses VALUES (4, 'Destination', 7);
            INSERT INTO stock_locations VALUES (44, 4);
            INSERT INTO stock_moves VALUES (1, 7, 10, 'out', 20, 1, 0, NULL);
            INSERT INTO stock_moves VALUES (2, 7, 10, 'in', 20, 1, 0, NULL);
        """)
        conn.commit()
        conn.close()

        captured = []
        with patch.object(accounting_engine, "get_conn", self.connect), \
                patch.object(accounting_engine, "_resolve_wh_inv_account",
                             side_effect=lambda cur, company, warehouse, item:
                             {3: 30, 4: 40}[warehouse]), \
                patch.object(accounting_engine, "post_entry",
                             side_effect=lambda **kwargs:
                             captured.append(kwargs) or 99):
            entry_id = accounting_engine._post_internal_je(1, 7)

        self.assertEqual(entry_id, 99)
        self.assertEqual(len(captured), 1)
        self.assertEqual(
            [(line["account_id"], line["debit"], line["credit"])
             for line in captured[0]["lines"]],
            [(40, 20, 0), (30, 0, 20)],
        )
        conn = self.connect()
        self.assertEqual([tuple(row) for row in conn.execute(
            "SELECT journal_entry_id FROM stock_moves ORDER BY id"
        ).fetchall()], [(99,), (99,)])
        conn.close()

    def test_quality_split_must_match_receipt_quantity(self):
        _validate_quality_quantities(5, 3, 2)
        with self.assertRaisesRegex(ValueError, "must equal"):
            _validate_quality_quantities(5, 3, 1)
        with self.assertRaisesRegex(ValueError, "negative"):
            _validate_quality_quantities(5, 6, -1)

    def test_production_receipt_requires_reserved_serials_for_passed_units(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE items (
                id INTEGER, company_id INTEGER, has_serial INTEGER
            );
            CREATE TABLE item_serials (
                id INTEGER PRIMARY KEY, company_id INTEGER, item_id INTEGER,
                production_receipt_id INTEGER, serial_no TEXT, warehouse_id INTEGER,
                status TEXT, is_deleted INTEGER DEFAULT 0
            );
            INSERT INTO items VALUES (10, 7, 1);
            INSERT INTO item_serials VALUES
                (1, 7, 10, 20, 'UNIT-001', 3, 'reserved', 0);
        """)
        try:
            serials = _validate_production_serials(
                conn.cursor(), 7, 20, 10, 3, 1)
            self.assertEqual([row["serial_no"] for row in serials], ["UNIT-001"])
            with self.assertRaisesRegex(ValueError, "requires 2 reserved serials"):
                _validate_production_serials(
                    conn.cursor(), 7, 20, 10, 3, 2)
            with self.assertRaisesRegex(ValueError, "warehouse"):
                _validate_production_serials(
                    conn.cursor(), 7, 20, 10, 4, 1)
            with self.assertRaisesRegex(ValueError, "whole number"):
                _validate_production_serials(
                    conn.cursor(), 7, 20, 10, 3, 0.5)
        finally:
            conn.close()

    def test_delivery_serial_must_match_item_warehouse_and_in_stock_state(self):
        conn = self.connect()
        conn.execute("""
            CREATE TABLE item_serials (
                id INTEGER PRIMARY KEY, company_id INTEGER, item_id INTEGER,
                serial_no TEXT, warehouse_id INTEGER, status TEXT,
                is_deleted INTEGER DEFAULT 0
            )
        """)
        conn.executemany("""
            INSERT INTO item_serials
            (id, company_id, item_id, serial_no, warehouse_id, status)
            VALUES (?, 7, ?, ?, ?, ?)
        """, [
            (1, 10, "UNIT-001", 3, "in_stock"),
            (2, 11, "UNIT-002", 3, "in_stock"),
            (3, 10, "UNIT-003", 4, "in_stock"),
            (4, 10, "UNIT-004", 3, "sold"),
        ])
        try:
            serial_id = accounting_engine._validate_delivery_serial(
                conn.cursor(), 7, 10, 3, "UNIT-001")
            self.assertEqual(serial_id, 1)
            with self.assertRaises(ValueError):
                accounting_engine._validate_delivery_serial(
                    conn.cursor(), 7, 10, 3, "UNIT-002")
            with self.assertRaises(ValueError):
                accounting_engine._validate_delivery_serial(
                    conn.cursor(), 7, 10, 3, "UNIT-003")
            with self.assertRaises(ValueError):
                accounting_engine._validate_delivery_serial(
                    conn.cursor(), 7, 10, 3, "UNIT-004")
        finally:
            conn.close()

    def test_serial_inventory_diagnostic_reports_quantity_mismatch_read_only(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE items (
                id INTEGER, company_id INTEGER, code TEXT, name TEXT,
                has_serial INTEGER
            );
            CREATE TABLE warehouses (
                id INTEGER, company_id INTEGER, name TEXT
            );
            CREATE TABLE warehouse_stock (
                company_id INTEGER, warehouse_id INTEGER, item_id INTEGER,
                quantity REAL
            );
            CREATE TABLE item_serials (
                company_id INTEGER, item_id INTEGER, serial_no TEXT,
                warehouse_id INTEGER, status TEXT, is_deleted INTEGER
            );
            INSERT INTO items VALUES (10, 7, 'A', 'Device A', 1);
            INSERT INTO items VALUES (11, 7, 'B', 'Device B', 1);
            INSERT INTO warehouses VALUES (3, 7, 'Finished goods');
            INSERT INTO warehouse_stock VALUES (7, 3, 10, 1);
            INSERT INTO warehouse_stock VALUES (7, 3, 11, 2);
            INSERT INTO item_serials VALUES
                (7, 10, 'A-001', 3, 'in_stock', 0);
            INSERT INTO item_serials VALUES
                (7, 11, 'B-001', 3, 'in_stock', 0);
        """)
        conn.commit()
        conn.close()

        mismatches = diagnose_serials(self.db_path)
        self.assertEqual(len(mismatches), 1)
        self.assertEqual(mismatches[0]["item_id"], 11)
        self.assertEqual(mismatches[0]["stock_quantity"], 2)
        self.assertEqual(mismatches[0]["serial_count"], 1)
        conn = self.connect()
        self.assertEqual(conn.execute(
            "SELECT quantity FROM warehouse_stock WHERE item_id=11"
        ).fetchone()[0], 2)
        conn.close()

    def test_serial_receipt_link_migration_requires_backup_and_is_idempotent(self):
        conn = self.connect()
        conn.executescript("""
            CREATE TABLE production_finish_receipts (
                id INTEGER PRIMARY KEY
            );
            CREATE TABLE item_serials (
                id INTEGER PRIMARY KEY, receipt_note_id INTEGER
            );
        """)
        conn.commit()
        conn.close()

        self.assertIn("would_add", migrate_serial_receipt_link(self.db_path))
        with self.assertRaisesRegex(ValueError, "--backup is required"):
            migrate_serial_receipt_link(self.db_path, apply=True)
        backup_path = self.db_path.with_suffix(".before-migration.db")
        self.addCleanup(lambda: backup_path.unlink(missing_ok=True))
        result = migrate_serial_receipt_link(
            self.db_path, apply=True, backup_path=backup_path)
        self.assertTrue(result["changed"])
        self.assertTrue(backup_path.exists())
        self.assertEqual(
            migrate_serial_receipt_link(self.db_path)["reason"],
            "already_applied",
        )
        conn = self.connect()
        self.assertIn(
            "production_receipt_id",
            {row["name"] for row in conn.execute(
                "PRAGMA table_info(item_serials)")},
        )
        conn.close()

    def test_foreign_key_diagnostic_is_read_only_and_returns_offending_row(self):
        conn = self.connect()
        conn.executescript("""
            PRAGMA foreign_keys=OFF;
            CREATE TABLE parents (id INTEGER PRIMARY KEY);
            CREATE TABLE bom (
                id INTEGER PRIMARY KEY,
                product_id INTEGER REFERENCES parents(id)
            );
            INSERT INTO bom VALUES (17, 404);
        """)
        conn.commit()
        conn.close()

        violations = diagnose_database(self.db_path)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["table"], "bom")
        self.assertEqual(violations[0]["rowid"], 17)
        self.assertEqual(violations[0]["record"]["product_id"], 404)
        conn = self.connect()
        self.assertEqual(conn.execute("SELECT product_id FROM bom").fetchone()[0], 404)
        conn.close()


if __name__ == "__main__":
    unittest.main()
