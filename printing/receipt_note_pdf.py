# -*- coding: utf-8 -*-
"""
Factory v3 — Receipt Note PDF (v1.1 — Odoo 17 Style)
======================================================
طباعة إذن تسليم / تصريح خروج — Odoo 17 style (`stock.picking`).

الإصدار 1.1:
- إصلاح عرض السيريالات النصية (تقسيمها لأسطر منفصلة).
- دعم قراءة السيريالات من `item_serials` أو من حقل `serial_nos` النصي.

Author: Factory v3 Team
Date: 2026-10-25
Version: 1.1
"""

from core.db import get_conn
from printing.pdf_base import (
    build_document, get_company_info, get_letterhead, fmt_num, fmt_date,
)


def _safe(val, default="-"):
    if val is None:
        return default
    s = str(val).strip()
    return s if s else default


def _split_serials_text(text):
    """يقسم نص السيريالات (مفصول بمسافة أو فاصلة أو سطر) إلى قائمة نظيفة"""
    if not text:
        return []
    for sep in [",", ";", " "]:
        text = text.replace(sep, "\n")
    return [s.strip() for s in text.split("\n") if s.strip()]


def print_receipt_note(note_id, company_id=1):
    """
    يطبع إذن تسليم/تصريح خروج (receipt_notes) بـ ID معين.
    """
    conn = get_conn()
    cur = conn.cursor()

    # 1. جلب الإذن + بيانات العميل والمندوب والمخزن
    cur.execute("""
        SELECT rn.*, p.name AS partner_name, p.phone AS partner_phone,
               p.address AS partner_address,
               u.name AS sales_rep_name,
               w.name AS warehouse_name,
               (SELECT invoice_no FROM sales_invoices WHERE receipt_id = rn.id AND is_deleted=0 LIMIT 1) AS invoice_no
        FROM receipt_notes rn
        LEFT JOIN partners p ON rn.partner_id = p.id
        LEFT JOIN partners u ON rn.sales_rep_id = u.id
        LEFT JOIN warehouses w ON rn.warehouse_id = w.id
        WHERE rn.id=? AND rn.company_id=? AND rn.is_deleted=0
    """, (note_id, company_id))
    note = cur.fetchone()
    if not note:
        conn.close()
        raise Exception(f"إذن التسليم غير موجود (ID={note_id})")
    note = dict(note)

    # 2. جلب السطور
    cur.execute("""
        SELECT rnl.*, i.name AS item_name, i.code AS item_code,
               uom.code AS uom_code
        FROM receipt_note_lines rnl
        LEFT JOIN items i ON rnl.item_id = i.id
        LEFT JOIN uoms uom ON rnl.uom_id = uom.id
        WHERE rnl.note_id=?
        ORDER BY rnl.line_no
    """, (note_id,))
    lines = [dict(r) for r in cur.fetchall()]

    # 3. جلب السيريالات من جدول item_serials (إن وجدت)
    serials_by_item = {}
    cur.execute("""
        SELECT item_id, serial_no
        FROM item_serials
        WHERE receipt_note_id=? AND is_deleted=0
        ORDER BY serial_no
    """, (note_id,))
    for r in cur.fetchall():
        iid = r["item_id"]
        serials_by_item.setdefault(iid, []).append(r["serial_no"])

    # 4. بيانات الشركة والترويسة
    company_info = get_company_info(company_id, conn)
    letterhead = get_letterhead(company_id, "receipt_note", conn)
    conn.close()

    # 5. تحضير السطور لجدول PDF
    lines_data = []
    for idx, l in enumerate(lines, 1):
        item_id = l.get("item_id")
        serial_nos = serials_by_item.get(item_id, [])
        
        # إذا لم توجد سيريالات في جدول item_serials، نقرأ من حقل serial_nos النصي
        if not serial_nos and l.get("serial_nos"):
            serial_nos = _split_serials_text(l["serial_nos"])
        
        # دمج السيريالات في نص واحد (سطر لكل سيريال)
        serial_str = "\n".join(serial_nos) if serial_nos else "-"

        lines_data.append({
            "#": idx,
            "code": _safe(l.get("item_code"), "-"),
            "name": _safe(l.get("item_name"), "-"),
            "serial": serial_str,
            "qty": l.get("quantity") or 0,
            "uom": _safe(l.get("uom_code"), "-"),
        })

    # تعريف أعمدة الجدول
    columns = [
        ("#", "#", 6, "CENTER"),
        ("code", "الكود", 18, "CENTER"),
        ("name", "الصنف", 50, "RIGHT"),
        ("serial", "السيريالات", 40, "CENTER"),
        ("qty", "الكمية", 15, "CENTER"),
        ("uom", "الوحدة", 15, "CENTER"),
    ]

    # 6. QR Code data
    qr_data = (
        f"RN:{_safe(note.get('note_no'), '')}"
        f"|DT:{_safe(note.get('note_date'), '')}"
        f"|WH:{_safe(note.get('warehouse_name'), '')}"
    )

    # 7. Header Fields
    header_fields = [
        ("رقم الإذن", _safe(note.get("note_no"))),
        ("رقم الفاتورة", _safe(note.get("invoice_no"))),
        ("التاريخ", fmt_date(note.get("note_date")) or "-"),
        ("العميل", _safe(note.get("partner_name"))),
        ("الهاتف", _safe(note.get("partner_phone"))),
        ("المخزن", _safe(note.get("warehouse_name"))),
        ("المندوب", _safe(note.get("sales_rep_name"))),
    ]

    # بيانات السيارة والسائق (Meta)
    meta_fields = [
        ("اسم السائق", _safe(note.get("driver_name"))),
        ("هاتف السائق", _safe(note.get("driver_phone"))),
        ("رقم السيارة", _safe(note.get("vehicle_no"))),
        ("اسم المستلم", _safe(note.get("receiver_name"))),
        ("تاريخ التسليم", fmt_date(note.get("delivery_date")) or "-"),
        ("عنوان التسليم", _safe(note.get("delivery_address"))[:60]),
    ]

    # 8. بناء الـ PDF
    signatures = ["أمين المخزن", "السائق", "المندوب", "المستلم"]
    notes = note.get("notes") or ""

    pdf_path = build_document(
        company_info=company_info,
        doc_title="إذن تسليم / تصريح خروج",
        doc_header_fields=header_fields,
        doc_meta_fields=meta_fields,
        lines_data=lines_data,
        lines_columns=columns,
        totals_data=None,
        signatures=signatures,
        notes=notes,
        qr_data=qr_data,
        orientation="portrait",
        filename=None,
        letterhead=letterhead,
    )

    return pdf_path


# ============================================================
# دالة معاينة (تُستخدم من الواجهة)
# ============================================================
def preview_receipt_note(note_id, company_id=1):
    try:
        pdf_path = print_receipt_note(note_id, company_id)
        from core.ui_helpers import show_preview
        show_preview(None, pdf_path, "معاينة إذن التسليم")
        return pdf_path
    except Exception as e:
        from tkinter import messagebox
        messagebox.showerror("خطأ في الطباعة", str(e))
        return None