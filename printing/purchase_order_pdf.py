# -*- coding: utf-8 -*-
"""
Factory v3 — Purchase Order PDF (Odoo 17 RFQ Style)
=====================================================
طباعة أمر شراء (PO/RFQ) مع الكمية وسعر الوحدة والضرائب.
"""
import os
import json
from core.db import get_conn
from printing.pdf_base import (
    build_document, get_company_info, get_letterhead, fmt_num, fmt_date,
)


def _safe(val, default="-"):
    if val is None:
        return default
    s = str(val).strip()
    return s if s else default


def print_purchase_order(order_id, company_id=1):
    """يطبع أمر شراء كامل مع التفاصيل."""
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT po.*, p.name AS partner_name, p.phone AS partner_phone,
               p.address AS partner_address, p.tax_number AS partner_tax,
               w.name AS wh_name
        FROM purchase_orders po
        LEFT JOIN partners p ON po.partner_id = p.id
        LEFT JOIN warehouses w ON po.warehouse_id = w.id
        WHERE po.id=? AND po.company_id=?
    """, (order_id, company_id))
    po = cur.fetchone()
    if not po:
        conn.close()
        raise Exception(f"أمر الشراء غير موجود (ID={order_id})")
    po = dict(po)

    # سطور الأمر
    cur.execute("""
        SELECT pol.*, i.code AS item_code, i.name AS item_name,
               u.code AS uom_code
        FROM purchase_order_lines pol
        JOIN items i ON pol.item_id = i.id
        LEFT JOIN uoms u ON pol.uom_id = u.id
        WHERE pol.order_id=?
        ORDER BY pol.line_no
    """, (order_id,))
    lines_raw = cur.fetchall()

    # تفصيل الضرائب
    tax_breakdown = {}
    lines_data = []
    total_untaxed = 0.0
    total_tax = 0.0

    for idx, l in enumerate(lines_raw, 1):
        qty = float(l["quantity"] or 0)
        price = float(l["unit_price"] or 0)
        subtotal = qty * price
        total_untaxed += subtotal

        # ضرائب السطر
        tax_labels = []
        line_tax = 0.0
        if l["tax_ids_json"]:
            try:
                tids = json.loads(l["tax_ids_json"])
                for tid in tids:
                    cur.execute("SELECT name, code, rate FROM taxes WHERE id=?", (tid,))
                    t = cur.fetchone()
                    if t:
                        tax_labels.append(f"{t['code']} ({t['rate']}%)")
                        tv = subtotal * (float(t["rate"]) / 100.0)
                        line_tax += tv
                        key = t["code"]
                        tax_breakdown[key] = tax_breakdown.get(key, 0.0) + tv
            except Exception:
                pass

        total_tax += line_tax
        lines_data.append({
            "#": idx,
            "code": _safe(l["item_code"]),
            "name": _safe(l["item_name"]),
            "qty": qty,
            "uom": _safe(l["uom_code"], "-"),
            "price": price,
            "tax": ", ".join(tax_labels) if tax_labels else "-",
            "subtotal": subtotal,
        })

    total_gross = total_untaxed + total_tax
    company_info = get_company_info(company_id, conn)
    letterhead = get_letterhead(company_id, "purchase_order", conn)
    conn.close()

    # الأعمدة
    columns = [
        ("#", "#", 5, "CENTER"),
        ("code", "الكود", 12, "CENTER"),
        ("name", "الصنف", 32, "RIGHT"),
        ("qty", "الكمية", 10, "CENTER"),
        ("uom", "الوحدة", 10, "CENTER"),
        ("price", "سعر الوحدة", 14, "CENTER"),
        ("tax", "الضرائب", 12, "CENTER"),
        ("subtotal", "الإجمالي", 14, "CENTER"),
    ]

    # الإجماليات
    totals_data = [
        ("المجموع قبل الضريبة", total_untaxed, False),
    ]
    for tax_name, tax_val in tax_breakdown.items():
        totals_data.append((f"ضريبة {tax_name}", tax_val, False))
    totals_data.append(("الإجمالي النهائي", total_gross, True))

    state_map = {
        "draft": "طلب عرض سعر", "sent": "مُرسل",
        "purchase": "أمر شراء مؤكد", "done": "مكتمل", "cancel": "ملغى",
    }
    state_label = state_map.get(po.get("state"), po.get("state", "-"))

    header_fields = [
        ("رقم الأمر", _safe(po.get("order_no"))),
        ("التاريخ", fmt_date(po.get("order_date"))),
        ("الحالة", state_label),
        ("المورد", _safe(po.get("partner_name"))),
        ("الهاتف", _safe(po.get("partner_phone"))),
        ("الرقم الضريبي", _safe(po.get("partner_tax"))),
        ("المخزن المستلم", _safe(po.get("wh_name"))),
        ("مرجع المورد", _safe(po.get("origin"))),
    ]

    pdf_path = build_document(
        company_info=company_info,
        doc_title=f"أمر شراء - {po.get('order_no')}",
        doc_header_fields=header_fields,
        lines_data=lines_data,
        lines_columns=columns,
        totals_data=totals_data,
        signatures=["المشتريات", "المدير المالي", "المدير العام", "المورد"],
        notes=po.get("notes") or "",
        qr_data=f"PO:{po.get('order_no')}|TOTAL:{fmt_num(total_gross)}",
        orientation="portrait",
        letterhead=letterhead,
    )
    return pdf_path


def preview_purchase_order(order_id, company_id=1):
    try:
        pdf_path = print_purchase_order(order_id, company_id)
        from core.ui_helpers import show_preview
        show_preview(None, pdf_path, "معاينة أمر الشراء")
        return pdf_path
    except Exception as e:
        from tkinter import messagebox
        messagebox.showerror("خطأ في الطباعة", str(e))
        return None