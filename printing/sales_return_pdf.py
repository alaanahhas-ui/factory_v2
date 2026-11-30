# -*- coding: utf-8 -*-
import os
import json
import re
from core.db import get_conn
from printing.pdf_base import build_document, get_company_info, get_letterhead, fmt_num, fmt_date, ar
from reportlab.platypus import Table, TableStyle, Paragraph
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm

def print_sales_return(return_id, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        SELECT sr.*, p.name AS partner_name, p.phone AS partner_phone, p.address AS partner_address, p.tax_number AS partner_tax, si.invoice_no AS invoice_no
        FROM sales_returns sr LEFT JOIN partners p ON sr.partner_id = p.id LEFT JOIN sales_invoices si ON sr.invoice_id = si.id
        WHERE sr.id=? AND sr.company_id=?
    """, (return_id, company_id))
    ret = cur.fetchone()
    if not ret:
        conn.close()
        raise Exception(f"المرتجع غير موجود (ID={return_id})")
    ret = dict(ret)

    cur.execute("""
        SELECT srl.*, i.name AS item_name, i.code AS item_code
        FROM sales_return_lines srl LEFT JOIN items i ON srl.item_id = i.id
        WHERE srl.return_id=? ORDER BY srl.line_no
    """, (return_id,))
    lines = [dict(r) for r in cur.fetchall()]
    
    serials_by_item = {}
    try:
        cur.execute("SELECT item_id, serial_no FROM item_serials WHERE sales_return_id=? AND is_deleted=0", (return_id,))
        for r in cur.fetchall():
            serials_by_item.setdefault(r["item_id"], []).append(r["serial_no"])
    except: pass

    company_info = get_company_info(company_id, conn)
    letterhead = get_letterhead(company_id, "sales_return", conn)
    
    lines_data = []
    total_subtotal = 0.0
    total_discount = 0.0
    total_untaxed = 0.0
    total_vat = 0.0
    total_table = 0.0
    total_final = 0.0
    serials_list = []

    for idx, l in enumerate(lines, 1):
        item_id = l["item_id"]
        qty = float(l.get("quantity") or 0)
        price = float(l.get("unit_price") or 0)
        disc_pct = float(l.get("discount_percent") or 0)
        disc_val = float(l.get("discount_value") or 0)
        
        if disc_val == 0 and disc_pct > 0:
            disc_val = (qty * price) * (disc_pct / 100.0)
            
        line_net = float(l.get("line_total") or 0)
        line_total = float(l.get("total_amount") or 0)
        
        vat_rate = 0.0
        table_rate = 0.0
        if l.get("tax_ids_json"):
            tids = json.loads(l["tax_ids_json"])
            for tid in tids:
                cur.execute("SELECT rate, tax_type FROM taxes WHERE id=?", (tid,))
                t = cur.fetchone()
                if t:
                    if t["tax_type"] == "vat": vat_rate += float(t["rate"])
                    elif t["tax_type"] == "table": table_rate += float(t["rate"])

        vat_amt = line_net * (vat_rate / 100.0)
        table_amt = (line_net + vat_amt) * (table_rate / 100.0)

        total_subtotal += (qty * price)
        total_discount += disc_val
        total_untaxed += line_net
        total_vat += vat_amt
        total_table += table_amt
        total_final += line_total

        item_serials = serials_by_item.get(item_id, [])
        if not item_serials and l.get("serial_nos"):
            item_serials = [s.strip() for s in re.split(r'[,\s]+', str(l["serial_nos"])) if s.strip()]
            
        if item_serials:
            serials_list.append(f"{l.get('item_name')} ({len(item_serials)} قطعة):")
            for s in item_serials:
                serials_list.append(f"   - {s}")

        lines_data.append({
            "#": idx, "code": l.get("item_code", ""), "name": l.get("item_name", ""),
            "qty": qty, "price": price, "disc": disc_val, "net": line_net,
            "vat": vat_amt, "table": table_amt, "total": line_total
        })

    columns = [
        ("#", "#", 5, "CENTER"), ("code", "الكود", 10, "CENTER"), ("name", "الصنف", 25, "RIGHT"),
        ("qty", "الكمية", 8, "CENTER"), ("price", "السعر", 10, "CENTER"), ("disc", "الخصم", 10, "CENTER"),
        ("net", "الصافي", 12, "CENTER"), ("vat", "ض.ق.م", 10, "CENTER"), ("table", "ض.جدول", 10, "CENTER"),
        ("total", "الإجمالي", 10, "CENTER")
    ]

    totals_data = [
        ("المجموع الفرعي", total_subtotal, False),
        ("إجمالي الخصم", total_discount, False),
        ("الصافي قبل الضريبة", total_untaxed, False),
        ("ضريبة القيمة المضافة", total_vat, False),
        ("ضريبة الجدول", total_table, False),
        ("الإجمالي النهائي", total_final, True),
    ]

    header_fields = [
        ("رقم المرتجع", ret.get("return_no")), ("التاريخ", ret.get("return_date")),
        ("العميل", ret.get("partner_name") or "-"), ("الهاتف", ret.get("partner_phone") or "-"),
        ("الفاتورة الأصلية", ret.get("invoice_no") or "-"), ("سبب الإرجاع", ret.get("return_reason") or "-"),
        ("العملة", ret.get("currency") or "EGP")
    ]

    extra_sections = []
    if serials_list:
        serial_data = []
        for s in serials_list:
            serial_data.append([Paragraph(ar(s), ParagraphStyle('s', fontName='ArabicFont', fontSize=10))])
        
        serial_table = Table(serial_data, colWidths=[185 * mm])
        serial_table.setStyle(TableStyle([
            ('GRID', (0,0), (-1,-1), 0.5, colors.grey),
            ('ALIGN', (0,0), (-1,-1), 'RIGHT'),
            ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#f9f9f9")),
        ]))
        extra_sections.append({"title": "قائمة السيريالات", "table": serial_table})

    pdf_path = build_document(
        company_info=company_info, doc_title=f"مرتجع مبيعات - {ret.get('return_no')}",
        doc_header_fields=header_fields, lines_data=lines_data, lines_columns=columns,
        totals_data=totals_data, signatures=["المحاسب", "المبيعات", "المستلم"], 
        notes=ret.get("notes") or "",
        extra_sections=extra_sections,
        qr_data=f"RET:{ret.get('return_no')}", orientation="portrait", letterhead=letterhead
    )
    conn.close()
    return pdf_path

def preview_sales_return(return_id, company_id=1):
    try:
        pdf_path = print_sales_return(return_id, company_id)
        from core.ui_helpers import show_preview
        show_preview(None, pdf_path, "معاينة مرتجع البيع")
        return pdf_path
    except Exception as e:
        from tkinter import messagebox
        messagebox.showerror("خطأ في الطباعة", str(e))
