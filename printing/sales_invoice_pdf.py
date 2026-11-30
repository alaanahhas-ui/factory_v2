# -*- coding: utf-8 -*-
import os
import json
from core.db import get_conn
from printing.pdf_base import build_document, get_company_info, get_letterhead, fmt_num, fmt_date, ar

def _safe(val, default="-"):
    if val is None:
        return default
    s = str(val).strip()
    return s if s else default

def _split_serials_text(text):
    if not text:
        return []
    for sep in [",", ";", " "]:
        text = text.replace(sep, chr(10))
    return [s.strip() for s in text.split(chr(10)) if s.strip()]

def print_sales_invoice(invoice_id, company_id=1):
    conn = get_conn()
    cur = conn.cursor()
    
    # 1. جلب الفاتورة
    cur.execute("""
        SELECT si.*, p.name AS partner_name, p.phone AS partner_phone,
               p.address AS partner_address, p.tax_number AS partner_tax,
               u.name AS sales_rep_name
        FROM sales_invoices si
        LEFT JOIN partners p ON si.partner_id = p.id
        LEFT JOIN partners u ON si.sales_rep_id = u.id
        WHERE si.id=? AND si.company_id=?
    """, (invoice_id, company_id))
    inv = cur.fetchone()
    if not inv:
        conn.close()
        raise Exception(f"الفاتورة غير موجودة (ID={invoice_id})")
    inv = dict(inv)

    # 2. جلب السطور
    cur.execute("""
        SELECT sil.*, i.name AS item_name, i.code AS item_code
        FROM sales_invoice_lines sil
        LEFT JOIN items i ON sil.item_id = i.id
        WHERE sil.invoice_id=?
        ORDER BY sil.line_no
    """, (invoice_id,))
    lines = [dict(r) for r in cur.fetchall()]

    # 3. جلب السيريالات من الجدول
    serials_by_item = {}
    cur.execute("""
        SELECT item_id, serial_no
        FROM item_serials
        WHERE sales_invoice_id=? AND is_deleted=0
        ORDER BY serial_no
    """, (invoice_id,))
    for r in cur.fetchall():
        iid = r["item_id"]
        serials_by_item.setdefault(iid, []).append(r["serial_no"])

    company_info = get_company_info(company_id, conn)
    letterhead = get_letterhead(company_id, "sales_invoice", conn)
    
    lines_data = []
    total_untaxed = 0.0
    total_discount = 0.0
    total_vat = 0.0
    total_table = 0.0
    total_final = 0.0

    for idx, l in enumerate(lines, 1):
        item_id = l.get("item_id")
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

        total_untaxed += line_net
        total_discount += disc_val
        total_vat += vat_amt
        total_table += table_amt
        total_final += line_total

        # 🔥 جلب السيريالات من كلا المصدرين لضمان الظهور
        serials_from_items = serials_by_item.get(item_id, [])
        serials_from_lines = _split_serials_text(l.get("serial_nos", ""))
        
        # دمج السيريالات وإزالة التكرار
        all_serials = list(set(serials_from_items + serials_from_lines))
        serial_str = chr(10).join(all_serials) if all_serials else "-"

        lines_data.append({
            "#": idx,
            "code": _safe(l.get("item_code"), "-"),
            "name": _safe(l.get("item_name"), "-"),
            "serial": serial_str,
            "qty": qty,
            "price": price,
            "disc": disc_val,
            "net": line_net,
            "vat": vat_amt,
            "table": table_amt,
            "total": line_total
        })

    # 10 أعمدة: الكود - الصنف - السيريالات - الكمية - السعر - الخصم - الصافي - ض.ق.م - ض.جدول - الإجمالي
    columns = [
        ("#", "#", 4, "CENTER"),
        ("code", "الكود", 8, "CENTER"),
        ("name", "الصنف", 20, "RIGHT"),
        ("serial", "السيريالات", 22, "CENTER"), 
        ("qty", "الكمية", 6, "CENTER"),
        ("price", "السعر", 8, "CENTER"),
        ("disc", "الخصم", 8, "CENTER"),
        ("net", "الصافي", 10, "CENTER"),
        ("vat", "ض.ق.م", 8, "CENTER"),
        ("table", "ض.جدول", 8, "CENTER"),
        ("total", "الإجمالي", 10, "CENTER")
    ]

    paid = float(inv.get("paid_amount") or 0)
    due = total_final - paid

    totals_data = [
        ("المجموع الفرعي", total_untaxed + total_discount, False),
        ("إجمالي الخصم", total_discount, False),
        ("الصافي قبل الضريبة", total_untaxed, False),
        ("ضريبة القيمة المضافة", total_vat, False),
        ("ضريبة الجدول", total_table, False),
        ("الإجمالي النهائي", total_final, True),
        ("المدفوع", paid, False),
        ("المتبقي", due, True),
    ]

    header_fields = [
        ("رقم الفاتورة", _safe(inv.get("invoice_no"))),
        ("التاريخ", fmt_date(inv.get("invoice_date")) or "-"),
        ("العميل", _safe(inv.get("partner_name"))),
        ("الهاتف", _safe(inv.get("partner_phone"))),
        ("تاريخ الاستحقاق", fmt_date(inv.get("due_date")) or "-"),
        ("طريقة الدفع", "نقدي" if inv.get("payment_type") == "cash" else "آجل"),
        ("الرقم الضريبي للعميل", _safe(inv.get("partner_tax"))),
        ("العنوان", _safe(inv.get("partner_address"))[:60]),
        ("المندوب", _safe(inv.get("sales_rep_name"))),
        ("العملة", _safe(inv.get("currency"), "EGP"))
    ]

    pdf_path = build_document(
        company_info=company_info,
        doc_title=f"فاتورة مبيعات - {inv.get('invoice_no')}",
        doc_header_fields=header_fields,
        lines_data=lines_data,
        lines_columns=columns,
        totals_data=totals_data,
        signatures=["المحاسب", "المبيعات", "المستلم"],
        notes=inv.get("notes") or "",
        qr_data=f"INV:{inv.get('invoice_no')}",
        orientation="portrait",
        letterhead=letterhead
    )
    conn.close()
    return pdf_path

def preview_sales_invoice(invoice_id, company_id=1):
    try:
        pdf_path = print_sales_invoice(invoice_id, company_id)
        from core.ui_helpers import show_preview
        show_preview(None, pdf_path, "معاينة فاتورة البيع")
        return pdf_path
    except Exception as e:
        from tkinter import messagebox
        messagebox.showerror("خطأ في الطباعة", str(e))
