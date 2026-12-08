# -*- coding: utf-8 -*-
from core.db import get_conn
from core.ui_helpers import generate_code_safe
from datetime import datetime
import json

def create_receipt_from_po(po_id, company_id):
    conn = get_conn(); cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM purchase_orders WHERE id=?", (po_id,))
        po = cur.fetchone()
        if "receipt_id" in po.keys() and po["receipt_id"]: raise Exception("يوجد استلام مرتبط مسبقاً")

        cur.execute("SELECT * FROM purchase_order_lines WHERE order_id=? AND quantity > qty_received", (po_id,))
        lines = cur.fetchall()
        if not lines: raise Exception("لا توجد كميات متبقية للاستلام")

        code = generate_code_safe("purchase_receipts", "PRC-", company_id, 4)
        cur.execute("INSERT INTO purchase_receipts (company_id, receipt_no, receipt_date, partner_id, warehouse_id, status, reference) VALUES (?,?,?,?,?,'draft',?)",
                    (company_id, code, datetime.now().strftime("%Y-%m-%d"), po["partner_id"], po["warehouse_id"], po["order_no"]))
        rid = cur.lastrowid

        for idx, l in enumerate(lines, 1):
            qty = float(l["quantity"]) - float(l["qty_received"] or 0)
            cur.execute("INSERT INTO purchase_receipt_lines (receipt_id, line_no, item_id, quantity, unit_cost) VALUES (?,?,?,?,?)",
                        (rid, idx, l["item_id"], qty, l["unit_price"]))

        cur.execute("UPDATE purchase_orders SET receipt_id=?, receipt_status='pending' WHERE id=?", (rid, po_id))
        conn.commit(); return rid
    except Exception as e:
        conn.rollback(); raise e
    finally: conn.close()

def create_invoice_from_po(po_id, company_id):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM purchase_orders WHERE id=? AND company_id=?", (po_id, company_id))
        order = cur.fetchone()
        if not order:
            raise Exception(f"أمر الشراء غير موجود (ID={po_id})")
        if order["state"] not in ("sale", "purchase"):
            raise Exception("يجب تأكيد أمر الشراء أولاً")

        # Safely check if qty_invoiced exists
        cur.execute("PRAGMA table_info(purchase_order_lines)")
        po_cols = [r["name"] for r in cur.fetchall()]
        qty_inv_col = "COALESCE(pol.qty_invoiced, 0)" if "qty_invoiced" in po_cols else "0"

        cur.execute(f"""
            SELECT pol.*, i.uom_id AS item_uom_id, i.cost AS item_cost
            FROM purchase_order_lines pol
            JOIN items i ON pol.item_id = i.id
            WHERE pol.order_id=? AND pol.quantity > {qty_inv_col} ORDER BY pol.line_no
        """, (po_id,))
        lines = cur.fetchall()
        if not lines:
            raise Exception("لا توجد سطور بانتظار الفاتورة")

        invoice_no = generate_code_safe("purchase_invoices", "PINV-", company_id, pad=4)
        
        cur.execute("""
            INSERT INTO purchase_invoices
            (company_id, invoice_no, invoice_date, due_date, partner_id,
             warehouse_id, payment_type, currency, exchange_rate,
             status, notes, origin, global_discount, receipt_id)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            company_id, invoice_no, datetime.now().strftime("%Y-%m-%d"), datetime.now().strftime("%Y-%m-%d"),
            order["partner_id"], order["warehouse_id"], (order["payment_type"] if "payment_type" in order.keys() else "credit"),
            order["currency"] or "EGP", order["exchange_rate"] or 1.0,
            "draft", f"من أمر شراء {order['order_no']}", order["order_no"],
            (order["global_discount"] if "global_discount" in order.keys() else 0), 
            (order["receipt_id"] if "receipt_id" in order.keys() else None)
        ))
        invoice_id = cur.lastrowid

        from core.accounting_engine import _calculate_line_taxes, _load_taxes
        import json

        total_untaxed = 0.0
        total_tax = 0.0
        total_gross = 0.0

        for idx, l in enumerate(lines, 1):
            _qty_inv = l["qty_invoiced"] if "qty_invoiced" in l.keys() else 0
            invoice_qty = float(l["quantity"]) - float(_qty_inv or 0)
            
            tax_ids = []
            _tjson = l["tax_ids_json"] if "tax_ids_json" in l.keys() else None
            if _tjson:
                try: tax_ids = json.loads(_tjson)
                except Exception: pass

            _is_vat = l["is_vat_inclusive"] if "is_vat_inclusive" in l.keys() else 0
            _disc = l["discount_percent"] if "discount_percent" in l.keys() else 0
            _desc = l["description"] if "description" in l.keys() else ""
            _tax_id = l["tax_id"] if "tax_id" in l.keys() else None
            _analytic = l["analytic_account_id"] if "analytic_account_id" in l.keys() else None

            line_dict = {
                "quantity": invoice_qty,
                "unit_price": float(l["unit_price"] or 0),
                "discount_percent": float(_disc or 0),
                "is_vat_inclusive": _is_vat or 0
            }
            
            taxes = _load_taxes(cur, tax_ids)
            calc = _calculate_line_taxes(line_dict, taxes)

            total_untaxed += calc["base_amount"]
            total_tax += calc["total_tax"]
            total_gross += calc["gross_amount"]

            cur.execute("""
                INSERT INTO purchase_invoice_lines
                (invoice_id, line_no, item_id, description, quantity,
                 uom_id, unit_price, discount_percent, tax_id, tax_ids_json,
                 tax_amount, total_before_tax, total_amount, is_vat_inclusive, analytic_account_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                invoice_id, idx, l["item_id"], _desc or "", invoice_qty,
                l["item_uom_id"], l["unit_price"], _disc or 0, _tax_id,
                _tjson, calc["total_tax"], calc["base_amount"], calc["gross_amount"],
                _is_vat or 0, _analytic
            ))

        cur.execute("""
            UPDATE purchase_invoices 
            SET untaxed_amount=?, tax_amount=?, total_amount=?, residual_amount=?
            WHERE id=?
        """, (total_untaxed, total_tax, total_gross, total_gross, invoice_id))

        cur.execute("UPDATE purchase_orders SET invoice_id=?, invoice_status='invoiced' WHERE id=?", (invoice_id, po_id))
        conn.commit()
        return invoice_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
