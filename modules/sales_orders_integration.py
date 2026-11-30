# -*- coding: utf-8 -*-
"""
Factory v3 — Sales Orders Integration
======================================
- create_delivery_from_order: تحويل أمر بيع مؤكد → إذن تسليم
- create_invoice_from_order: تحويل أمر بيع مؤكد → فاتورة بيع
"""
import json
from datetime import datetime

from core.db import get_conn
from core.ui_helpers import generate_code_safe


def create_delivery_from_order(order_id, company_id):
    """يُنشئ إذن تسليم من أمر بيع مؤكد. يعيد receipt_id."""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM sales_orders WHERE id=? AND company_id=?", (order_id, company_id))
        order = cur.fetchone()
        if not order:
            raise Exception(f"أمر البيع غير موجود (ID={order_id})")
        if order["state"] != "sale":
            raise Exception("يجب تأكيد أمر البيع أولاً")
        if order["receipt_id"]:
            raise Exception(f"يوجد إذن تسليم بالفعل (ID={order['receipt_id']})")

        cur.execute("SELECT * FROM sales_order_lines WHERE order_id=? AND quantity > qty_delivered ORDER BY line_no", (order_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور بانتظار التسليم")

        note_no = generate_code_safe("receipt_notes", "RN-", company_id, pad=4)
        cur.execute("""
            INSERT INTO receipt_notes
            (company_id, note_no, note_date, partner_id, warehouse_id, sales_rep_id, status, notes)
            VALUES (?,?,?,?,?,?,?,?)
        """, (
            company_id, note_no, datetime.now().strftime("%Y-%m-%d"),
            order["partner_id"], order["warehouse_id"], order["sales_rep_id"],
            "draft", f"من أمر بيع {order['order_no']}",
        ))
        receipt_id = cur.lastrowid

        for idx, l in enumerate(lines, 1):
            deliver_qty = float(l["quantity"]) - float(l["qty_delivered"] or 0)
            cur.execute("""
                INSERT INTO receipt_note_lines
                (note_id, line_no, item_id, quantity, serial_nos, notes)
                VALUES (?,?,?,?,?,?)
            """, (receipt_id, idx, l["item_id"], deliver_qty, l["serial_nos"], f"Order line #{l['line_no']}"))
            
            # Update qty_delivered in SO lines
            cur.execute("UPDATE sales_order_lines SET qty_delivered = COALESCE(qty_delivered, 0) + ? WHERE order_id=? AND item_id=?", (deliver_qty, order_id, l["item_id"]))

        # Check if fully delivered
        cur.execute("SELECT SUM(quantity) as tq, SUM(qty_delivered) as td FROM sales_order_lines WHERE order_id=?", (order_id,))
        agg = cur.fetchone()
        del_status = 'done' if (agg and agg["tq"] > 0 and agg["td"] >= agg["tq"] - 0.01) else 'pending'
        
        cur.execute("UPDATE sales_orders SET receipt_id=?, delivery_status=? WHERE id=?", (receipt_id, del_status, order_id))
        conn.commit()
        return receipt_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def create_invoice_from_order(order_id, company_id):
    """يُنشئ فاتورة بيع من أمر بيع مؤكد. يعيد invoice_id."""
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM sales_orders WHERE id=? AND company_id=?", (order_id, company_id))
        order = cur.fetchone()
        if not order:
            raise Exception(f"أمر البيع غير موجود (ID={order_id})")
        if order["state"] != "sale":
            raise Exception("يجب تأكيد أمر البيع أولاً")

        cur.execute("SELECT * FROM sales_order_lines WHERE order_id=? AND quantity > qty_invoiced ORDER BY line_no", (order_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور بانتظار الفاتورة")

        invoice_no = generate_code_safe("sales_invoices", "SINV-", company_id, pad=4)
        
        # نقل كل البيانات من أمر البيع للفاتورة (بما فيها receipt_id لو موجود)
        cur.execute("""
            INSERT INTO sales_invoices
            (company_id, invoice_no, invoice_date, due_date, partner_id,
             warehouse_id, payment_type, currency, exchange_rate,
             status, notes, origin, global_discount, receipt_id, sales_rep_id, payment_term_id)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            company_id, invoice_no, datetime.now().strftime("%Y-%m-%d"), datetime.now().strftime("%Y-%m-%d"),
            order["partner_id"], order["warehouse_id"], order["payment_type"] or "credit",
            order["currency"] or "EGP", order["exchange_rate"] or 1.0,
            "draft", f"من أمر بيع {order['order_no']}", order["order_no"],
            order["global_discount"] or 0, order["receipt_id"], order["sales_rep_id"], order["payment_term_id"],
        ))
        invoice_id = cur.lastrowid

        for idx, l in enumerate(lines, 1):
            invoice_qty = float(l["quantity"]) - float(l["qty_invoiced"] or 0)
            cur.execute("""
                INSERT INTO sales_invoice_lines
                (invoice_id, line_no, item_id, description, quantity,
                 uom_id, unit_price, discount_percent, tax_id, tax_ids_json,
                 tax_amount, line_total, serial_nos, is_vat_inclusive, analytic_account_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                invoice_id, idx, l["item_id"], l["description"] or "", invoice_qty,
                l["uom_id"], l["unit_price"], l["discount_percent"] or 0, l["tax_id"],
                l["tax_ids_json"], l["tax_amount"] or 0, l["price_total"] or 0,
                l["serial_nos"], l["is_vat_inclusive"] or 0, l["analytic_account_id"],
            ))
            
            # Update qty_invoiced in SO lines
            cur.execute("UPDATE sales_order_lines SET qty_invoiced = COALESCE(qty_invoiced, 0) + ? WHERE order_id=? AND item_id=?", (invoice_qty, order_id, l["item_id"]))

        # Check if fully invoiced & delivered -> Auto Complete SO
        cur.execute("""
            SELECT SUM(quantity) as tq, SUM(qty_invoiced) as ti, SUM(qty_delivered) as td 
            FROM sales_order_lines WHERE order_id=?
        """, (order_id,))
        agg = cur.fetchone()
        
        inv_status = 'invoiced'
        so_state = order["state"]
        if agg and agg["tq"] > 0 and agg["ti"] >= agg["tq"] - 0.01 and agg["td"] >= agg["tq"] - 0.01:
            so_state = 'done'
            
        cur.execute("UPDATE sales_orders SET invoice_id=?, invoice_status=?, state=? WHERE id=?", (invoice_id, inv_status, so_state, order_id))
        conn.commit()
        return invoice_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
