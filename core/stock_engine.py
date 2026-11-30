# core/stock_engine.py — استبدل الملف بالكامل بهذا (نفس الدالة + دوال مساعدة)
# -*- coding: utf-8 -*-
"""
Factory v3 — Stock Engine (Odoo 17 Style) v2.0
================================================
محرك موحد لكل حركات المخزون.

القاعدة (Odoo 17):
- لا يتم تعديل items.stock مباشرة أبداً
- كل العمليات تمر عبر apply_stock_move
- items.stock = SUM(warehouse_stock.quantity) دائماً
"""

from core.db import get_conn
from datetime import datetime


def _d(v):
    try:
        return float(v or 0)
    except Exception:
        return 0.0


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def apply_stock_move(
    company_id, item_id,
    source_warehouse_id, dest_warehouse_id,
    quantity, unit_cost,
    move_type, reference_type, reference_id, reference_no,
    move_date, notes="", conn=None, create_je=True, allow_overstock=False,
):
    """
    تطبيق حركة مخزون واحدة (Odoo 17 style).

    Args:
        source_warehouse_id: المخزن المصدر (None إذا كانت الحركة دخول من الخارج)
        dest_warehouse_id: المخزن المستلم (None إذا كانت الحركة خروج للخارج)
        move_type: 'in' / 'out' / 'transfer' / 'adjustment'
        reference_type: 'purchase_receipt' / 'sales_invoice' / 'receipt_note' /
                        'component_issue' / 'production_finish' / 'purchase_return' /
                        'sales_return' / 'maintenance' / 'adjustment'
    """
    if quantity <= 0:
        raise Exception(f"الكمية يجب أن تكون > 0 (got {quantity})")

    own_conn = conn is None
    if own_conn:
        conn = get_conn()
    cur = conn.cursor()

    try:
        # 1. تسجيل الحركة في stock_moves (History)
        cur.execute("""
            INSERT INTO stock_moves
            (company_id, item_id, warehouse_id, move_type, reference_type,
             reference_id, reference_no, quantity, unit_cost, total_cost,
             move_date, state, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'done', ?)
        """, (
            company_id, item_id,
            dest_warehouse_id or source_warehouse_id,
            move_type, reference_type, reference_id, reference_no,
            quantity, unit_cost, quantity * unit_cost,
            move_date, notes,
        ))

        # 2. خصم من المصدر (لو موجود)
        if source_warehouse_id:
            cur.execute("""
                SELECT quantity FROM warehouse_stock
                WHERE company_id=? AND warehouse_id=? AND item_id=?
            """, (company_id, source_warehouse_id, item_id))
            row = cur.fetchone()
            available = _d(row["quantity"]) if row else 0.0
            if not allow_overstock and available < quantity - 0.01:
                raise Exception(
                    f"الرصيد غير كافٍ في المخزن المصدر "
                    f"(المتاح={available:.2f}, المطلوب={quantity:.2f}, "
                    f"item={item_id}, wh={source_warehouse_id})"
                )

            cur.execute("""
                UPDATE warehouse_stock
                SET quantity = quantity - ?,
                    available_qty = quantity - reserved_qty - ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE company_id=? AND warehouse_id=? AND item_id=?
            """, (quantity, quantity, company_id, source_warehouse_id, item_id))

        # 3. إضافة للمستلم (لو موجود)
        if dest_warehouse_id:
            cur.execute("""
                INSERT INTO warehouse_stock
                (company_id, warehouse_id, item_id, quantity, available_qty, updated_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(warehouse_id, item_id) DO UPDATE SET
                    quantity = quantity + excluded.quantity,
                    available_qty = available_qty + excluded.available_qty,
                    updated_at = CURRENT_TIMESTAMP
            """, (company_id, dest_warehouse_id, item_id, quantity, quantity))

        # 4. إعادة حساب items.stock (cache) = SUM(warehouse_stock)
        cur.execute("""
            UPDATE items SET stock = COALESCE((
                SELECT SUM(quantity) FROM warehouse_stock
                WHERE item_id = ? AND company_id = ?
            ), 0)
            WHERE id = ? AND company_id = ?
        """, (item_id, company_id, item_id, company_id))

        # [VALUATION_LAYER_v1] تسجيل حركة في Valuation Layer
        try:
            total_value = quantity * unit_cost
            # الحصول على id آخر stock_move المُدرج
            cur.execute("SELECT MAX(id) AS m FROM stock_moves WHERE company_id=? AND item_id=?", (company_id, item_id))
            _sm_row = cur.fetchone()
            _sm_id = _sm_row["m"] if _sm_row else None

            if move_type == "in":
                cur.execute("""
                    INSERT INTO stock_valuation_layer 
                    (company_id, item_id, stock_move_id, quantity, unit_cost, value, 
                     remaining_qty, remaining_value, description)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (company_id, item_id, _sm_id, quantity, unit_cost, total_value,
                      quantity, total_value, notes or reference_no))
            elif move_type == "out":
                remaining_to_consume = quantity
                cur.execute("""
                    SELECT id, remaining_qty, remaining_value 
                    FROM stock_valuation_layer 
                    WHERE company_id=? AND item_id=? AND remaining_qty > 0
                    ORDER BY created_at ASC
                """, (company_id, item_id))
                for layer in cur.fetchall():
                    if remaining_to_consume <= 0:
                        break
                    consume = min(layer["remaining_qty"], remaining_to_consume)
                    ratio = consume / layer["remaining_qty"] if layer["remaining_qty"] > 0 else 0
                    new_remaining_val = layer["remaining_value"] * (1 - ratio)
                    cur.execute("""
                        UPDATE stock_valuation_layer 
                        SET remaining_qty = remaining_qty - ?, 
                            remaining_value = ? 
                        WHERE id=?
                    """, (consume, new_remaining_val, layer["id"]))
                    remaining_to_consume -= consume
        except Exception as _svl_err:
            # لا نكسر apply_stock_move بسبب Valuation Layer
            print(f"[VALUATION WARN] {_svl_err}")

        # === PERPETUAL INVENTORY (AUTO JE) - Odoo 17 Correct Logic ===
        if create_je:
            try:
                from core.accounting_engine import post_entry, get_mapping
                inv_acc = get_mapping("inventory_account", company_id)
                cogs_acc = get_mapping("cogs_account", company_id)
                wip_acc = get_mapping("wip_account", company_id)
                grni_acc = get_mapping("grni_account", company_id) or get_mapping("stock_input_account", company_id)
                
                if move_type == 'in':
                    dr_acc = inv_acc
                    if reference_type == 'production_finish':
                        cr_acc = wip_acc
                    elif reference_type == 'sales_return':
                        cr_acc = cogs_acc
                    else:
                        cr_acc = grni_acc
                    
                    if dr_acc and cr_acc and dr_acc != cr_acc:
                        je_lines = [
                            {"account_id": dr_acc, "debit": quantity * unit_cost, "credit": 0, "description": notes or reference_no},
                            {"account_id": cr_acc, "debit": 0, "credit": quantity * unit_cost, "description": notes or reference_no}
                        ]
                        post_entry(company_id, f"مخزون - {reference_no}", je_lines, "stock_move", reference_id, move_date, conn=conn)
                
                elif move_type == 'out':
                    if reference_type in ('sales_invoice', 'receipt_note'):
                        dr_acc = cogs_acc
                    elif reference_type == 'production_issue':
                        dr_acc = wip_acc
                    elif reference_type == 'purchase_return':
                        dr_acc = grni_acc
                    else:
                        dr_acc = cogs_acc
                        
                    cr_acc = inv_acc
                    
                    if dr_acc and cr_acc and dr_acc != cr_acc:
                        je_lines = [
                            {"account_id": dr_acc, "debit": quantity * unit_cost, "credit": 0, "description": notes or reference_no},
                            {"account_id": cr_acc, "debit": 0, "credit": quantity * unit_cost, "description": notes or reference_no}
                        ]
                        post_entry(company_id, f"مخزون - {reference_no}", je_lines, "stock_move", reference_id, move_date, conn=conn)

            except Exception as e:
                print(f"[STOCK JE ERROR] Failed to create JE for {reference_no}: {e}")

        if own_conn:
            conn.commit()
        return True

    except Exception:
        if own_conn:
            conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()


def get_stock_on_hand(company_id, item_id, warehouse_id=None):
    """رصيد صنف (إجمالي أو في مخزن معين)"""
    conn = get_conn()
    cur = conn.cursor()
    try:
        if warehouse_id:
            cur.execute("""
                SELECT quantity FROM warehouse_stock
                WHERE company_id=? AND warehouse_id=? AND item_id=?
            """, (company_id, warehouse_id, item_id))
            row = cur.fetchone()
            return _d(row["quantity"]) if row else 0.0
        cur.execute("""
            SELECT COALESCE(SUM(quantity), 0) AS q
            FROM warehouse_stock
            WHERE company_id=? AND item_id=?
        """, (company_id, item_id))
        return _d(cur.fetchone()["q"])
    finally:
        conn.close()


def recalc_item_stock(company_id, item_id, conn=None):
    """إعادة حساب items.stock من warehouse_stock (للإصلاح)"""
    own_conn = conn is None
    if own_conn:
        conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("""
            UPDATE items SET stock = COALESCE((
                SELECT SUM(quantity) FROM warehouse_stock
                WHERE item_id = ? AND company_id = ?
            ), 0)
            WHERE id = ? AND company_id = ?
        """, (item_id, company_id, item_id, company_id))
        if own_conn:
            conn.commit()
    finally:
        if own_conn:
            conn.close()