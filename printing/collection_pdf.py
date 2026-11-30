# -*- coding: utf-8 -*-
"""
Factory v3 — Collection PDF (v1.1 — Odoo 17 Style)
====================================================
طباعة إيصال تحصيل — Odoo 17 style (`account.payment`).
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

PAYMENT_METHODS_AR = {
    "cash": "نقدي",
    "bank_transfer": "تحويل بنكي",
    "check": "شيك",
    "visa": "فيزا",
    "wallet": "محفظة إلكترونية",
    "bank_deposit": "إيداع بنكي",
}

def print_collection(collection_id, company_id=1):
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT c.*, p.name AS partner_name, p.phone AS partner_phone,
               p.address AS partner_address, p.tax_number AS partner_tax,
               si.invoice_no AS invoice_no,
               b.name AS bank_name
        FROM collections c
        LEFT JOIN partners p ON c.partner_id = p.id
        LEFT JOIN sales_invoices si ON c.invoice_id = si.id
        LEFT JOIN banks b ON c.bank_id = b.id
        WHERE c.id=? AND c.company_id=?
    """, (collection_id, company_id))
    col = cur.fetchone()
    if not col:
        conn.close()
        raise Exception(f"التحصيل غير موجود (ID={collection_id})")
    col = dict(col)

    company_info = get_company_info(company_id, conn)
    letterhead = get_letterhead(company_id, "collection", conn)
    conn.close()

    payment_type = _safe(col.get("payment_type"), "cash")
    payment_method_ar = PAYMENT_METHODS_AR.get(payment_type, payment_type)

    header_fields = [
        ("رقم الإيصال", _safe(col.get("collection_no"))),
        ("التاريخ", fmt_date(col.get("collection_date")) or "-"),
        ("العميل", _safe(col.get("partner_name"))),
        ("الهاتف", _safe(col.get("partner_phone"))),
        ("طريقة الدفع", payment_method_ar),
        ("الخزينة/البنك", _safe(col.get("bank_name"))),
        ("الفاتورة المرتبطة", _safe(col.get("invoice_no"))),
        ("المرجع", _safe(col.get("reference_no"))),
    ]

    meta_fields = [
        ("العملة", _safe(col.get("currency"), "EGP")),
        ("الرقم الضريبي للعميل", _safe(col.get("partner_tax"))),
        ("العنوان", _safe(col.get("partner_address"))[:60]),
        ("المبلغ", f"{fmt_num(col.get('amount') or 0)} {_safe(col.get('currency'), 'EGP')}"),
    ]

    lines_data = [{
        "#": 1,
        "desc": f"تحصيل دفعة ({payment_method_ar})",
        "ref": _safe(col.get("reference_no")),
        "amount": col.get("amount") or 0,
    }]

    columns = [
        ("#", "#", 8, "CENTER"),
        ("desc", "الوصف", 70, "RIGHT"),
        ("ref", "المرجع", 40, "CENTER"),
        ("amount", "المبلغ", 30, "CENTER"),
    ]

    amount = float(col.get("amount") or 0)
    totals_data = [
        ("الإجمالي", amount, True),
    ]

    qr_data = f"COLL:{_safe(col.get('collection_no'), '')}|DT:{_safe(col.get('collection_date'), '')}|A:{fmt_num(amount)}|TAX:{_safe(company_info.get('tax_number'), '')}"

    extra_sections = []
    if payment_type == "check":
        check_lines = [
            ("رقم الشيك", _safe(col.get("check_no"))),
            ("اسم البنك", _safe(col.get("check_bank"))),
            ("تاريخ الاستحقاق", fmt_date(col.get("check_date")) or "-"),
        ]
        from reportlab.platypus import Table, TableStyle, Paragraph
        from reportlab.lib import colors
        from reportlab.lib.units import mm
        from reportlab.lib.styles import ParagraphStyle
        from printing.pdf_base import ar, _REGISTERED, PRIMARY_COLOR, BORDER_COLOR

        title_style = ParagraphStyle(name="extra-title", fontName=_REGISTERED["bold"], fontSize=11, alignment=2, textColor=PRIMARY_COLOR, leading=14)
        cell_style = ParagraphStyle(name="extra-cell", fontName=_REGISTERED["regular"], fontSize=10, alignment=2, textColor=colors.HexColor("#2c3e50"), leading=14)
        
        check_table_data = []
        for lbl, val in check_lines:
            check_table_data.append([Paragraph(ar(lbl), title_style), Paragraph(ar(str(val)), cell_style)])
        
        check_table = Table(check_table_data, colWidths=[80 * mm, 100 * mm])
        check_table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.3, BORDER_COLOR),
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#ecf0f1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        extra_sections.append({"title": "بيانات الشيك", "table": check_table})

    signatures = ["المحاسب", "أمين الخزينة", "المستلم"]
    notes = col.get("notes") or ""

    pdf_path = build_document(
        company_info=company_info,
        doc_title="إيصال تحصيل",
        doc_header_fields=header_fields,
        doc_meta_fields=meta_fields,
        lines_data=lines_data,
        lines_columns=columns,
        totals_data=totals_data,
        signatures=signatures,
        notes=notes,
        qr_data=qr_data,
        orientation="portrait",
        filename=None,
        letterhead=letterhead,
        extra_sections=extra_sections,
    )
    return pdf_path

def preview_collection(collection_id, company_id=1):
    try:
        pdf_path = print_collection(collection_id, company_id)
        from core.ui_helpers import show_preview
        show_preview(None, pdf_path, "معاينة إيصال التحصيل")
        return pdf_path
    except Exception as e:
        from tkinter import messagebox
        messagebox.showerror("خطأ في الطباعة", str(e))
        return None