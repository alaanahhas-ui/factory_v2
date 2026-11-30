# -*- coding: utf-8 -*-
"""
Factory v3 — Purchases PDF Printing (v20.0 Full Fix for Zeros)
"""
import os
import json
from core.db import get_conn
from printing.pdf_base import (
    build_document, get_company_info, get_letterhead, fmt_num, fmt_date
)

def _get_meta(doc_type, doc_id, company_id, conn):
    cur = conn.cursor()
    if doc_type == "receipt":
        cur.execute("SELECT pr.receipt_no AS no, pr.receipt_date AS date, p.name AS partner FROM purchase_receipts pr LEFT JOIN partners p ON pr.partner_id = p.id WHERE pr.id=? AND pr.company_id=?", (doc_id, company_id))
    elif doc_type == "payment":
        cur.execute("SELECT sp.payment_no AS no, sp.payment_date AS date, p.name AS partner FROM supplier_payments sp LEFT JOIN partners p ON sp.partner_id = p.id WHERE sp.id=? AND sp.company_id=?", (doc_id, company_id))
    elif doc_type == "return":
        cur.execute("SELECT pr.return_no AS no, pr.return_date AS date, p.name AS partner FROM purchase_returns pr LEFT JOIN partners p ON pr.partner_id = p.id WHERE pr.id=? AND pr.company_id=?", (doc_id, company_id))
    elif doc_type == "invoice":
        cur.execute("SELECT pi.invoice_no AS no, pi.invoice_date AS date, p.name AS partner FROM purchase_invoices pi LEFT JOIN partners p ON pi.partner_id = p.id WHERE pi.id=? AND pi.company_id=?", (doc_id, company_id))
    else:
        return None
    return cur.fetchone()

def preview_purchase_receipt(receipt_id, company_id=1):
    conn = get_conn()
    try:
        meta = _get_meta("receipt", receipt_id, company_id, conn)
        if not meta: raise Exception("الاستلام غير موجود")
        meta = dict(meta) # تحويل لقاموس لتجنب خطأ .get()
        
        cur = conn.cursor()
        # جلب رقم أمر الشراء
        cur.execute("""
            SELECT po.order_no 
            FROM purchase_receipts pr
            LEFT JOIN purchase_orders po ON pr.reference = po.order_no
            WHERE pr.id=?
        """, (receipt_id,))
        po_row = cur.fetchone()
        po_no = po_row["order_no"] if po_row else "-"

        cur.execute("""
            SELECT prl.line_no, i.code AS item_code, i.name AS item_name,
                   prl.quantity, prl.unit_cost, prl.total_cost, prl.notes
            FROM purchase_receipt_lines prl
            JOIN items i ON prl.item_id = i.id
            WHERE prl.receipt_id=? ORDER BY prl.line_no
        """, (receipt_id,))
        lines = cur.fetchall()
        lines_data = []
        total = 0.0
        for r in lines:
            qty = float(r["quantity"] or 0)
            cost = float(r["unit_cost"] or 0)
            line_total = qty * cost
            total += line_total
            lines_data.append({
                "#": r["line_no"], "item": f"{r['item_code']} - {r['item_name']}",
                "qty": qty, "cost": cost, "total": line_total, "notes": r["notes"] or ""
            })
            
        pdf_path = build_document(
            company_info=get_company_info(company_id, conn),
            doc_title=f"استلام مشتريات - {meta['no']}",
            doc_header_fields=[
                ("رقم الاستلام", meta["no"]), 
                ("التاريخ", fmt_date(meta["date"])), 
                ("المورد", meta["partner"] or "-"),
                ("أمر الشراء", po_no)
            ],
            lines_data=lines_data,
            lines_columns=[("#", "#", 6, "CENTER"), ("item", "الصنف", 40, "RIGHT"), ("qty", "الكمية", 15, "CENTER"), ("cost", "تكلفة الوحدة", 18, "CENTER"), ("total", "الإجمالي", 18, "CENTER"), ("notes", "ملاحظات", 25, "RIGHT")],
            totals_data=[("إجمالي التكلفة", total, True)],
            signatures=["أمين المخزن", "المشتريات", "المدير المالي"],
            qr_data=f"PRC:{meta['no']}|TOTAL:{fmt_num(total)}",
            orientation="portrait", letterhead=get_letterhead(company_id, "purchase_receipt", conn)
        )
        if pdf_path: os.startfile(pdf_path)
    finally: conn.close()

def preview_supplier_payment(payment_id, company_id=1):
    conn = get_conn()
    try:
        meta = _get_meta("payment", payment_id, company_id, conn)
        if not meta: raise Exception("السداد غير موجود")
        cur = conn.cursor()
        cur.execute("""
            SELECT sp.amount, sp.payment_method, sp.reference_no, sp.notes, pi.invoice_no
            FROM supplier_payments sp
            LEFT JOIN purchase_invoices pi ON sp.invoice_id = pi.id
            WHERE sp.id=?
        """, (payment_id,))
        r = cur.fetchone()
        lines_data = [{"#": 1, "desc": "سداد مورد", "ref": r["reference_no"] or "-", "amount": float(r["amount"] or 0), "notes": r["notes"] or ""}]
        pdf_path = build_document(
            company_info=get_company_info(company_id, conn),
            doc_title=f"سداد مورد - {meta['no']}",
            doc_header_fields=[("رقم السداد", meta["no"]), ("التاريخ", fmt_date(meta["date"])), ("المورد", meta["partner"] or "-"), ("الفاتورة", r["invoice_no"] or "-"), ("طريقة الدفع", r["payment_method"] or "-")],
            lines_data=lines_data,
            lines_columns=[("#", "#", 6, "CENTER"), ("desc", "البيان", 40, "RIGHT"), ("ref", "المرجع", 20, "CENTER"), ("amount", "المبلغ", 20, "CENTER"), ("notes", "ملاحظات", 30, "RIGHT")],
            totals_data=[("إجمالي المبلغ", float(r["amount"] or 0), True)],
            signatures=["المحاسب", "المدير المالي", "المورد"],
            qr_data=f"SPAY:{meta['no']}|AMT:{fmt_num(r['amount'])}",
            orientation="portrait", letterhead=get_letterhead(company_id, "supplier_payment", conn)
        )
        if pdf_path: os.startfile(pdf_path)
    finally: conn.close()

def preview_purchase_return(return_id, company_id=1):
    conn = get_conn()
    try:
        meta = _get_meta("return", return_id, company_id, conn)
        if not meta: raise Exception("المرتجع غير موجود")
        meta = dict(meta)
        
        cur = conn.cursor()
        cur.execute("""
            SELECT prl.line_no, i.code AS item_code, i.name AS item_name,
                   prl.quantity, prl.unit_price, prl.discount_percent, prl.total_amount,
                   prl.total_before_tax, prl.tax_amount, prl.tax_ids_json
            FROM purchase_return_lines prl
            JOIN items i ON prl.item_id = i.id
            WHERE prl.return_id=? ORDER BY prl.line_no
        """, (return_id,))
        lines = cur.fetchall()
        
        lines_data = []
        total_untaxed = 0.0
        tax_breakdown = {}
        
        for r in lines:
            qty = float(r["quantity"] or 0)
            price = float(r["unit_price"] or 0)
            disc = float(r["discount_percent"] or 0)
            line_total = float(r["total_amount"] or 0)
            line_untaxed = float(r["total_before_tax"] or 0)
            
            if line_total == 0:
                line_total = (qty * price) * (1 - disc/100.0)
                line_untaxed = line_total
                
            total_untaxed += line_untaxed
            
            if r["tax_ids_json"]:
                try:
                    import json
                    tids = json.loads(r["tax_ids_json"])
                    for tid in tids:
                        cur.execute("SELECT name, rate FROM taxes WHERE id=?", (tid,))
                        t = cur.fetchone()
                        if t:
                            tname = f"{t['name']} ({t['rate']}%)"
                            tval = line_untaxed * t['rate'] / 100.0
                            tax_breakdown[tname] = tax_breakdown.get(tname, 0.0) + tval
                except: pass

            lines_data.append({
                "#": r["line_no"], "item": f"{r['item_code']} - {r['item_name']}",
                "qty": qty, "price": price, "disc": f"{disc:.2f}%", "total": line_total
            })
            
        totals = [("الإجمالي قبل الخصم والضريبة", total_untaxed, False)]
        for tname, tval in tax_breakdown.items():
            totals.append((tname, tval, False))
            
        total_final = sum(t[1] for t in totals)
        totals.append(("الإجمالي النهائي", total_final, True))

        pdf_path = build_document(
            company_info=get_company_info(company_id, conn),
            doc_title=f"مرتجع مشتريات - {meta['no']}",
            doc_header_fields=[("رقم المرتجع", meta["no"]), ("التاريخ", fmt_date(meta["date"])), ("المورد", meta["partner"] or "-")],
            lines_data=lines_data,
            lines_columns=[("#", "#", 6, "CENTER"), ("item", "الصنف", 40, "RIGHT"), ("qty", "الكمية", 15, "CENTER"), ("price", "السعر", 18, "CENTER"), ("disc", "الخصم", 12, "CENTER"), ("total", "الإجمالي", 18, "CENTER")],
            totals_data=totals,
            signatures=["المشتريات", "المحاسب", "المدير المالي"],
            qr_data=f"PRET:{meta['no']}|TOTAL:{fmt_num(total_final)}",
            orientation="portrait", letterhead=get_letterhead(company_id, "purchase_return", conn)
        )
        if pdf_path: os.startfile(pdf_path)
    finally: conn.close()
def preview_purchase_invoice(invoice_id, company_id=1):
    conn = get_conn()
    try:
        meta = _get_meta("invoice", invoice_id, company_id, conn)
        if not meta: raise Exception("الفاتورة غير موجودة")
        meta = dict(meta)
        
        cur = conn.cursor()
        cur.execute("""
            SELECT pil.line_no, i.code AS item_code, i.name AS item_name,
                   pil.quantity, pil.unit_price, pil.discount_percent, pil.total_amount,
                   pil.total_before_tax, pil.tax_amount, pil.tax_ids_json
            FROM purchase_invoice_lines pil
            JOIN items i ON pil.item_id = i.id
            WHERE pil.invoice_id=? ORDER BY pil.line_no
        """, (invoice_id,))
        lines = cur.fetchall()
        
        lines_data = []
        total_untaxed = 0.0
        tax_breakdown = {}
        
        for r in lines:
            qty = float(r["quantity"] or 0)
            price = float(r["unit_price"] or 0)
            disc = float(r["discount_percent"] or 0)
            line_total = float(r["total_amount"] or 0)
            line_untaxed = float(r["total_before_tax"] or 0)
            
            if line_total == 0:
                line_total = (qty * price) * (1 - disc/100.0)
                line_untaxed = line_total
                
            total_untaxed += line_untaxed
            
            if r["tax_ids_json"]:
                try:
                    import json
                    tids = json.loads(r["tax_ids_json"])
                    for tid in tids:
                        cur.execute("SELECT name, rate FROM taxes WHERE id=?", (tid,))
                        t = cur.fetchone()
                        if t:
                            tname = f"{t['name']} ({t['rate']}%)"
                            tval = line_untaxed * t['rate'] / 100.0
                            tax_breakdown[tname] = tax_breakdown.get(tname, 0.0) + tval
                except: pass

            lines_data.append({
                "#": r["line_no"], "item": f"{r['item_code']} - {r['item_name']}",
                "qty": qty, "price": price, "disc": f"{disc:.2f}%", "total": line_total
            })
            
        totals = [("الإجمالي قبل الخصم والضريبة", total_untaxed, False)]
        for tname, tval in tax_breakdown.items():
            totals.append((tname, tval, False))
            
        total_final = sum(t[1] for t in totals)
        totals.append(("الإجمالي النهائي", total_final, True))

        pdf_path = build_document(
            company_info=get_company_info(company_id, conn),
            doc_title=f"فاتورة مشتريات - {meta['no']}",
            doc_header_fields=[("رقم الفاتورة", meta["no"]), ("التاريخ", fmt_date(meta["date"])), ("المورد", meta["partner"] or "-")],
            lines_data=lines_data,
            lines_columns=[("#", "#", 6, "CENTER"), ("item", "الصنف", 40, "RIGHT"), ("qty", "الكمية", 15, "CENTER"), ("price", "السعر", 18, "CENTER"), ("disc", "الخصم", 12, "CENTER"), ("total", "الإجمالي", 18, "CENTER")],
            totals_data=totals,
            signatures=["المشتريات", "المحاسب", "المدير المالي"],
            qr_data=f"PINV:{meta['no']}|TOTAL:{fmt_num(total_final)}",
            orientation="portrait", letterhead=get_letterhead(company_id, "purchase_invoice", conn)
        )
        if pdf_path: os.startfile(pdf_path)
    finally: conn.close()

