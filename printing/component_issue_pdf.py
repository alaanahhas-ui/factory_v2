# -*- coding: utf-8 -*-
"""
Factory v3 — Component Issue PDF (Detailed Pick Ticket)
=======================================================
[P08] Added option to hide zero quantity items.
"""
import os
from tkinter import messagebox
from core.db import get_conn
from printing.pdf_base import build_document, get_company_info, get_letterhead, fmt_num, fmt_date

def preview_component_issue(issue_id, company_id=1):
    # [P08] Ask user if they want to hide zero quantity items
    hide_zero = messagebox.askyesno(
        "خيارات الطباعة",
        "هل تريد إخفاء الأصناف التي كميتها صفر من التقرير؟\n\n(نعم = إخفاء الأصناف الصفرية، لا = طباعة كل الأصناف)",
        parent=None
    )

    conn = get_conn()
    cur = conn.cursor()

    # 1. Header
    cur.execute("""
        SELECT pci.*, po.order_no, w.name AS floor_name
        FROM production_component_issues pci
        LEFT JOIN production_orders po ON pci.order_id = po.id
        LEFT JOIN warehouses w ON pci.warehouse_id = w.id
        WHERE pci.id=? AND pci.company_id=?
    """, (issue_id, company_id))
    header = cur.fetchone()
    if not header:
        conn.close()
        raise Exception(f"إذن الصرف غير موجود (ID={issue_id})")
    header = dict(header)

    # 2. Lines
    cur.execute("""
        SELECT cil.*, i.code AS item_code, i.name AS item_name, u.code AS uom_code
        FROM production_component_issue_lines cil
        JOIN items i ON cil.component_id = i.id
        LEFT JOIN uoms u ON cil.uom_id = u.id
        WHERE cil.issue_id=?
        ORDER BY cil.sequence
    """, (issue_id,))
    lines_raw = cur.fetchall()

    company_info = get_company_info(company_id, conn)
    letterhead = get_letterhead(company_id, "production_issue", conn)
    conn.close()

    lines_data = []
    total_cost = 0.0

    for l in lines_raw:
        qty = float(l["quantity"] or 0)
        cost = float(l["unit_cost"] or 0)
        
        # [P08] Apply zero filter
        if hide_zero and qty <= 0.01:
            continue
            
        line_total = qty * cost
        total_cost += line_total

        lines_data.append({
            "#": len(lines_data) + 1, # Re-number dynamically to avoid gaps
            "code": l["item_code"],
            "name": l["item_name"],
            "qty": qty,
            "uom": l["uom_code"] or "-",
            "cost": cost,
            "total": line_total
        })

    columns = [
        ("#", "#", 6, "CENTER"),
        ("code", "الكود", 15, "CENTER"),
        ("name", "اسم الصنف", 40, "RIGHT"),
        ("qty", "الكمية", 12, "CENTER"),
        ("uom", "الوحدة", 12, "CENTER"),
        ("cost", "التكلفة", 15, "CENTER"),
        ("total", "الإجمالي", 15, "CENTER"),
    ]

    header_fields = [
        ("رقم الإذن", header.get("issue_no")),
        ("التاريخ", fmt_date(header.get("issue_date"))),
        ("أمر الإنتاج", header.get("order_no") or "-"),
        ("صالة الإنتاج", header.get("floor_name") or "-"),
    ]

    totals_data = [
        ("إجمالي التكلفة", total_cost, True),
    ]

    pdf_path = build_document(
        company_info=company_info,
        doc_title=f"إذن صرف مكونات - {header.get('issue_no')}",
        doc_header_fields=header_fields,
        lines_data=lines_data,
        lines_columns=columns,
        totals_data=totals_data,
        signatures=["أمين المخزن", "مسؤول الإنتاج", "المستلم"],
        notes=header.get("notes") or "",
        qr_data=f"PCI:{header.get('issue_no')}",
        orientation="portrait",
        letterhead=letterhead
    )

    if pdf_path:
        from core.ui_helpers import show_preview
        show_preview(None, pdf_path, f"إذن صرف مكونات - {header.get('issue_no')}")
    return pdf_path
